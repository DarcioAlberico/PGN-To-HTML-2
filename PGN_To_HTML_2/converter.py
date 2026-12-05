# -*- coding: utf-8 -*-
"""
API de conversão PGN: entrada preferida para código novo.

Lê o PGN (pgn_parsing.parse_book), desenha cada partida (game_html) e monta o
ConversionResult usado pelos exportadores. Também reúne as utilidades de PGN
da interface: leitura de arquivo, sumário, filtros, validação e a FEN sob o
cursor do editor de HTML. O módulo da interface (PGN_para_Livro_PERFEITO8)
só reexporta estes nomes.
"""
import io
import os
import re
import tempfile
from dataclasses import dataclass
from html import unescape as html_unescape
from typing import Callable

import chess
import chess.pgn

try:
    from . import chess_diagrams
    from .figurines import strip_figurine_tags
    from .domain import InvalidGame
    from .engine_analysis import AnalysisCancelled, analyze_game
    from .game_html import (
        INLINE_COMMENT_MAX,
        GameRenderer,
        _build_header_html,
        _clean_header_value,
        _escape_html,
        _generate_analysis_links,
        _render_notice,
        compatibility_elements,
        invalid_game_elements,
        section_html,
    )
    from .models import ConversionResult, ExportCancelled, GameSummary  # noqa: F401 (ExportCancelled: API)
    from .pgn_parsing import parse_book
    from .pgn_validation import format_validation_report, validate_pgn  # noqa: F401 (API publica)
except ImportError:
    import chess_diagrams
    from figurines import strip_figurine_tags
    from domain import InvalidGame
    from engine_analysis import AnalysisCancelled, analyze_game
    from game_html import (
        INLINE_COMMENT_MAX,
        GameRenderer,
        _build_header_html,
        _clean_header_value,
        _escape_html,
        _generate_analysis_links,
        _render_notice,
        compatibility_elements,
        invalid_game_elements,
        section_html,
    )
    from models import ConversionResult, ExportCancelled, GameSummary  # noqa: F401 (ExportCancelled: API)
    from pgn_parsing import parse_book
    from pgn_validation import format_validation_report, validate_pgn  # noqa: F401 (API publica)


def _strip_html_for_move_text(html_text):
    html_text = strip_figurine_tags(html_text)  # "<span class=fig>N</span>f3" volta a ser "Nf3"
    html_text = re.sub(
        r'<span\b[^>]*class=["\'][^"\']*\bengine-eval\b[^"\']*["\'][^>]*>.*?</span>',
        "",
        html_text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    text = re.sub(r"<[^>]+>", " ", html_text)
    text = html_unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _extract_mainline_text_before_cursor(section_html):
    pieces = []
    start_pattern = re.compile(r'<p\b[^>]*class=["\'][^"\']*\bmainline\b[^"\']*["\'][^>]*>', re.IGNORECASE)
    for match in start_pattern.finditer(section_html):
        content_start = match.end()
        close_match = re.search(r"</p>", section_html[content_start:], re.IGNORECASE)
        content_end = content_start + close_match.start() if close_match else len(section_html)
        pieces.append(section_html[content_start:content_end])
    return _strip_html_for_move_text(" ".join(pieces))


def _count_rendered_mainline_moves(game, rendered_text):
    if not rendered_text:
        return 0

    board = game.board()
    cursor = 0
    count = 0
    for move in game.mainline_moves():
        san = board.san(move)
        pattern = re.compile(
            rf"(?<![A-Za-z0-9+#=]){re.escape(san)}(?![A-Za-z0-9+#=])"
        )
        match = pattern.search(rendered_text, cursor)
        if not match:
            break
        cursor = match.end()
        count += 1
        board.push(move)
    return count


def infer_fen_from_html_cursor(pgn_text, html_text, cursor_offset):
    cursor_offset = max(0, min(int(cursor_offset or 0), len(html_text or "")))
    before_cursor = (html_text or "")[:cursor_offset]
    section_matches = list(
        re.finditer(r'<section\b[^>]*\bid=["\']game-(\d+)["\'][^>]*>', before_cursor, re.IGNORECASE)
    )
    if not section_matches:
        raise ValueError("Posicione o cursor dentro de uma partida no HTML.")

    section_match = section_matches[-1]
    game_index = int(section_match.group(1))
    games = list(enumerate(iter_pgn_games(pgn_text or ""), start=1))
    game = next((game for idx, game in games if idx == game_index), None)
    if game is None:
        raise ValueError(f"Partida {game_index} não encontrada no PGN atual.")

    section_html = before_cursor[section_match.start():]
    mainline_text = _extract_mainline_text_before_cursor(section_html)
    move_count = _count_rendered_mainline_moves(game, mainline_text)

    board = game.board()
    for move in list(game.mainline_moves())[:move_count]:
        board.push(move)
    return board.fen()


def build_game_summary(game, idx):
    headers = game.headers
    return GameSummary(
        index=idx,
        white=_clean_header_value(headers.get("White", "")),
        black=_clean_header_value(headers.get("Black", "")),
        event=_clean_header_value(headers.get("Event", "")),
        site=_clean_header_value(headers.get("Site", "")),
        date=_clean_header_value(headers.get("Date", "")),
        eco=_clean_header_value(headers.get("ECO", "")),
        result=_clean_header_value(headers.get("Result", "")),
        anchor=f"game-{idx}",
    )


def _is_parse_failure(exc):
    parse_error_types = (
        ValueError,
        AssertionError,
        chess.IllegalMoveError,
        chess.InvalidMoveError,
        chess.AmbiguousMoveError,
    )
    return isinstance(exc, parse_error_types)


def fallback_parse_game(
    pgn_text,
    idx,
    output_dir=".",
    compatibility_note=None,
    diagram_style=chess_diagrams.CLASSIC_DIAGRAM_STYLE,
):
    """
    Parser simplificado baseado em regex para partidas inválidas/ilegais.
    Não valida lances, apenas formata o texto.
    """
    # 1. Extrair tags
    tags = dict(re.findall(r'\[(\w+)\s+"([^"]*)"\]', pgn_text))
    white = tags.get("White", "?")
    black = tags.get("Black", "?")
    event = tags.get("Event", "?")
    site = tags.get("Site", "?")
    date = tags.get("Date", "????")
    eco = tags.get("ECO", "")
    fen = tags.get("FEN", "")
    setup = tags.get("SetUp", "0")

    header_html = _build_header_html(
        idx,
        white=white,
        black=black,
        event=event,
        site=site,
        date=date,
        eco=eco,
    )

    if compatibility_note:
        header_html += _render_notice(compatibility_note, tone="warning")

    # 2. Diagrama (se houver FEN)
    diag_html = ""
    if fen and setup == "1":
        diagram_folder = os.path.join(output_dir, "Diagrams")
        try:
            diagram_result = chess_diagrams.render_diagram_html(
                fen,
                output_dir=diagram_folder,
                base_name=f"diagram_partida_{idx}_fallback",
                idx=1,
                style=diagram_style,
                web_root=output_dir,
            )
            diag_html = diagram_result["html"]
            # Links analise
            diag_html += _generate_analysis_links(fen)
        except Exception:
            pass # Se falhar diagrama no fallback, ignora

    # 3. Processar Corpo (Movimentos)
    body = re.sub(r'\[.*?\]\s*', '', pgn_text, flags=re.S) # Remove headers
    body = re.sub(r'\{.*?\}', lambda m: f' <span class="cmt">{_escape_html(m.group(0)[1:-1])}</span> ', body, flags=re.S) # Comentários
    body = re.sub(r'\((.*?)\)', lambda m: f' <p class="variant">({_escape_html(m.group(1))})</p> ', body, flags=re.S) # Variantes (simples)
    
    # Formatação básica de mainline
    lines = []
    for line in body.split('\n'):
        line = line.strip()
        if not line: continue
        lines.append(f'<p class="mainline">{line}</p>')
    
    return header_html + diag_html + "\n".join(lines)


def _is_empty_default_game(game):
    if game is None:
        return True
    if game.comment:
        return False
    if list(game.mainline_moves()):
        return False

    default_headers = {
        "Event": "?",
        "Site": "?",
        "Date": "????.??.??",
        "Round": "?",
        "White": "?",
        "Black": "?",
        "Result": "*",
    }
    return all(game.headers.get(key) == value for key, value in default_headers.items())


def iter_pgn_games(pgn_text):
    """
    Itera partidas usando o parser do python-chess.

    Isso evita depender de uma tag [Event] no inicio de cada partida e aceita
    PGNs com tags em ordem incomum.
    """
    for game, _source in iter_pgn_entries(pgn_text):
        yield game


def iter_pgn_entries(pgn_text):
    """Como iter_pgn_games, mas devolve (partida, texto original da partida)."""
    text = (pgn_text or "").lstrip("\ufeff")
    pgn_io = io.StringIO(text)
    while True:
        start = pgn_io.tell()
        game = chess.pgn.read_game(pgn_io)
        if game is None:
            break
        if _is_empty_default_game(game):
            continue
        yield game, text[start:pgn_io.tell()].strip()


def _cp1252_chars(first, last):
    """Caracteres que os bytes first..last viram quando lidos como Windows-1252."""
    return "".join(bytes([value]).decode("cp1252", errors="ignore") for value in range(first, last + 1))


# Dupla codificação: UTF-8 lido como Windows-1252 e gravado de novo. "á" (C3 A1)
# vira "Ã¡". O padrão casa exatamente um byte inicial de UTF-8 seguido do número
# de bytes de continuação que ele exige (1, 2 ou 3), escritos como Windows-1252.
_CONT = re.escape(_cp1252_chars(0x80, 0xBF))
_DOUBLE_ENCODED = re.compile(
    f"[{re.escape(_cp1252_chars(0xC2, 0xDF))}][{_CONT}]"
    f"|[{re.escape(_cp1252_chars(0xE0, 0xEF))}][{_CONT}]{{2}}"
    f"|[{re.escape(_cp1252_chars(0xF0, 0xF4))}][{_CONT}]{{3}}"
)


def _undo_double_encoding(match):
    try:
        return match.group(0).encode("cp1252").decode("utf-8")
    except UnicodeError:
        return match.group(0)  # não forma UTF-8 válido: é texto de verdade


def _decode_lines(data):
    """UTF-8 linha a linha; só as linhas que não forem UTF-8 passam por Windows-1252.

    Coleções de PGN montadas de várias fontes misturam as duas codificações. Ler o
    arquivo inteiro como Windows-1252 por causa de uma linha estragava todas as
    outras ("Prefácio" virava "PrefÃ¡cio"). Retorna (texto, linhas em Windows-1252).
    """
    lines, legacy = [], 0
    for raw in data.split(b"\n"):
        try:
            lines.append(raw.decode("utf-8"))
        except UnicodeDecodeError:
            lines.append(raw.decode("cp1252", errors="replace"))
            legacy += 1
    return "\n".join(lines).removeprefix("﻿"), legacy


def _count(number, singular, plural):
    return f"{number} {singular if number == 1 else plural}"


def read_pgn_file(path):
    """Lê um arquivo PGN sem descartar nem estragar acentos.

    UTF-8 (com ou sem BOM). Linhas que não forem UTF-8 são lidas como
    Windows-1252, a codificação de exportações antigas (ChessBase, Fritz); o resto
    do arquivo continua em UTF-8. Acentos com dupla codificação ("Ã§" por "ç")
    são desfeitos. Cada correção vira aviso. Quebras de linha CRLF/CR viram "\\n",
    como em modo texto: o texto original de uma partida inválida é preservado sem
    linhas em branco duplicadas. Retorna (texto, aviso|None).
    """
    with open(path, "rb") as file_obj:
        text, legacy_lines = _decode_lines(file_obj.read())
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    repaired = _DOUBLE_ENCODED.sub(_undo_double_encoding, text)
    changed_words = sum(1 for before, after in zip(text.split(), repaired.split()) if before != after)
    notes = []
    if legacy_lines:
        notes.append(f"{_count(legacy_lines, 'linha não estava', 'linhas não estavam')} em UTF-8 e "
                     f"{'foi lida' if legacy_lines == 1 else 'foram lidas'} como Windows-1252.")
    if changed_words:
        notes.append(f"{_count(changed_words, 'palavra', 'palavras')} com acentos em dupla codificação "
                     f"({'corrigida' if changed_words == 1 else 'corrigidas'}).")
    warning = f"{os.path.basename(path)}: " + " ".join(notes) + " Confira os acentos." if notes else None
    return repaired, warning


def scan_pgn_headers(pgn_text):
    summaries = []
    for idx, game in enumerate(iter_pgn_games(pgn_text), start=1):
        summaries.append(build_game_summary(game, idx))
    return summaries


def _normalized_filter(value):
    return (value or "").strip().lower()


def _summary_matches(summary, player, eco, result):
    """Filtros vazios aceitam tudo: jogador é trecho do nome, ECO é trecho, resultado é exato."""
    return (
        (not player or player in f"{summary.white} {summary.black}".lower())
        and (not eco or eco in (summary.eco or "").lower())
        and (not result or result == (summary.result or "").lower())
    )


def filter_game_summaries(summaries, player="", eco="", result=""):
    player, eco, result = (_normalized_filter(value) for value in (player, eco, result))
    return [summary for summary in summaries if _summary_matches(summary, player, eco, result)]


EXERCISE_MODES = {"book", "exercises", "both"}


@dataclass(frozen=True)
class _ConvertOptions:
    output_dir: str
    diagram_style: str
    exercise_mode: str
    engine_path: object
    engine_depth: int
    include_engine_analysis: bool
    engine_factory: object
    cancel_event: object
    progress_callback: object
    inline_comment_max: int
    diagram_side: str


def convert_pgn(
    pgn_text,
    output_dir,  # obrigatoria: os diagramas sao gravados em <output_dir>/Diagrams
    progress_callback: Callable[[str], None] | None = None,
    diagram_style=chess_diagrams.CLASSIC_DIAGRAM_STYLE,
    selected_game_indexes=None,
    exercise_mode="book",
    engine_path=None,
    engine_depth=12,
    include_engine_analysis=False,
    engine_factory=None,
    cancel_event=None,
    inline_comment_max=INLINE_COMMENT_MAX,
    diagram_side=chess_diagrams.DIAGRAM_SIDE_WHITE,
):
    """
    Converte um texto PGN em HTML e ativos associados.

    diagram_side: "white" (brancas sempre embaixo) ou "side_to_move" (pretas embaixo quando
    as pretas jogam). [%diag flip] inverte um diagrama em qualquer das duas.

    Lê o texto uma vez (parse_book) e desenha cada partida a partir do modelo
    de domínio (GameRenderer).
    """
    options = _ConvertOptions(
        output_dir=output_dir,
        diagram_style=chess_diagrams.normalize_diagram_style(diagram_style),
        exercise_mode=_normalize_exercise_mode(exercise_mode),
        engine_path=engine_path,
        engine_depth=engine_depth,
        include_engine_analysis=include_engine_analysis,
        engine_factory=engine_factory,
        cancel_event=cancel_event,
        progress_callback=progress_callback,
        inline_comment_max=inline_comment_max,
        diagram_side=_normalize_diagram_side(diagram_side),
    )
    result = ConversionResult(diagram_style=options.diagram_style, diagram_side=options.diagram_side)
    book = parse_book(pgn_text)
    result.game_lines = {entry.index: entry.line for entry in book.entries}
    entries = _select_entries(book.entries, selected_game_indexes)
    if not entries:
        return _convert_without_games(result, pgn_text, selected_game_indexes is not None, options)

    result.warnings.extend(_stray_text_warnings(book.stray_texts))
    for processed, entry in enumerate(entries, start=1):
        if cancel_event is not None and cancel_event.is_set():
            result.warnings.append("Processamento cancelado pelo usuário.")
            return result
        if progress_callback:
            progress_callback(f"Processando partida {processed}/{len(entries)}...")
        if not _convert_entry(result, entry, options):
            return result
    return result


def _normalize_diagram_side(side):
    side = (side or chess_diagrams.DIAGRAM_SIDE_WHITE).strip().lower()
    if side not in chess_diagrams.DIAGRAM_SIDES:
        raise ValueError(f"Orientação de diagrama desconhecida: {side}")
    return side


def _normalize_exercise_mode(exercise_mode):
    mode = (exercise_mode or "book").strip().lower()
    if mode not in EXERCISE_MODES:
        raise ValueError(f"Modo de exercicio desconhecido: {exercise_mode}")
    return mode


def _select_entries(entries, selected_game_indexes):
    if selected_game_indexes is None:
        return list(entries)
    selected = {int(index) for index in selected_game_indexes}
    return [entry for entry in entries if entry.index in selected]


def _stray_text_warnings(stray_texts):
    return [f'Texto fora de partida ignorado: "{" ".join(text.split())[:80]}"' for text in stray_texts]


def _convert_without_games(result, pgn_text, had_selection, options):
    if had_selection:
        result.warnings.append("Nenhuma partida foi selecionada para conversão.")
        return result
    if pgn_text and pgn_text.strip():
        result.warnings.append("Nenhuma partida PGN válida foi encontrada; tentando modo de compatibilidade.")
        note = "O texto não foi reconhecido como PGN válido e foi processado em modo de compatibilidade."
        result.blocks.append(
            fallback_parse_game(
                pgn_text,
                1,
                output_dir=options.output_dir,
                compatibility_note=note,
                diagram_style=options.diagram_style,
            )
        )
        result.block_elements.append(compatibility_elements(note, pgn_text.strip()))
    return result


def _convert_entry(result, entry, options):
    """Acrescenta uma partida ao resultado. Devolve False se a análise foi cancelada."""
    try:
        if isinstance(entry.game, InvalidGame):
            _add_invalid_game(result, entry)
            return True
        analyses = _analyse_entry(result, entry, options)
        if analyses is None:
            result.warnings.append("Análise Stockfish cancelada pelo usuário.")
            return False
        rendered = GameRenderer(diagram_style=options.diagram_style, move_analyses=analyses,
                                inline_comment_max=options.inline_comment_max,
                                diagram_side=options.diagram_side).render(
            entry.game, entry.index, output_dir=options.output_dir
        )
        _add_rendered_game(result, entry, rendered, options.exercise_mode)
    except Exception as exc:
        _add_compatibility_fallback(result, entry, exc, options)
    return True


def _add_invalid_game(result, entry):
    # Renderizar só o trecho que o parser aceitou perderia o resto da partida
    # sem que o leitor percebesse.
    result.warnings.extend(f"Partida {entry.index}: erro de PGN: {error}" for error in entry.game.errors)
    result.invalid_games += 1
    result.summaries.append(build_game_summary(entry.game, entry.index))
    elements = invalid_game_elements(entry.game, entry.index, entry.source)
    result.blocks.append(section_html(entry.index, elements))
    result.block_elements.append(elements)


def _analyse_entry(result, entry, options):
    """Análise de engine da linha principal. [] sem engine; None se cancelada."""
    if not (options.include_engine_analysis and options.engine_path):
        return []
    cancel = options.cancel_event.is_set if options.cancel_event is not None else None
    try:
        analyses = analyze_game(
            chess.pgn.read_game(io.StringIO(entry.source)),
            options.engine_path,
            depth=options.engine_depth,
            game_index=entry.index,
            engine_factory=options.engine_factory,
            progress_callback=options.progress_callback,
            cancel_callback=cancel,
        )
    except AnalysisCancelled:
        return None
    except Exception as engine_exc:
        result.warnings.append(f"Partida {entry.index}: análise Stockfish ignorada ({engine_exc}).")
        return []
    result.analyses.extend(analyses)
    return analyses


def _add_rendered_game(result, entry, rendered, exercise_mode):
    result.summaries.append(build_game_summary(entry.game, entry.index))
    result.exercise_blocks.extend(rendered.exercise_parts)
    result.exercises.extend(rendered.exercises)
    if exercise_mode != "exercises":
        result.blocks.append(rendered.html)
        result.block_elements.append(rendered.elements)
    if exercise_mode != "book":
        result.blocks.extend(rendered.exercise_parts)
        result.block_elements.extend([exercise] for exercise in rendered.exercise_elements)
    result.diagram_assets.extend(rendered.diagram_assets)
    result.warnings.extend(rendered.warnings)


def _add_compatibility_fallback(result, entry, exc, options):
    if _is_parse_failure(exc):
        note = "Esta partida contém lances ilegais ou não padrão e foi processada em modo de compatibilidade."
    else:
        note = (
            "Esta partida foi processada em modo de compatibilidade por "
            "causa de um erro interno durante o processamento estrito."
        )
        result.warnings.append(f"Partida {entry.index}: erro interno no modo estrito ({exc}).")
    try:
        result.blocks.append(
            fallback_parse_game(
                entry.source,
                entry.index,
                output_dir=options.output_dir,
                compatibility_note=note,
                diagram_style=options.diagram_style,
            )
        )
        result.block_elements.append(compatibility_elements(note, entry.source, entry.index, entry.game.headers))
    except Exception as fallback_exc:
        raise RuntimeError(f"Falha ao processar a partida {entry.index}: {fallback_exc}") from fallback_exc


def export_book(pgn_text, path, writer, progress_callback=None, cancel_event=None, **convert_options):
    """Converte em pasta temporaria e grava `path` com writer(path, result).

    Os diagramas so existem durante a escrita: o arquivo final embute o que
    precisa e a pasta do usuario recebe apenas `path`. Cancelada durante a
    conversao (Interface Grafica 3.7), levanta ExportCancelled sem gravar nada.
    """
    with tempfile.TemporaryDirectory(prefix="pgn_export_") as temp_dir:
        result = convert_pgn(pgn_text, output_dir=temp_dir, progress_callback=progress_callback,
                             cancel_event=cancel_event, **convert_options)
        if cancel_event is not None and cancel_event.is_set():
            raise ExportCancelled()
        writer(path, result)
    return result


__all__ = [
    "GameRenderer",
    "analyze_game",
    "build_game_summary",
    "convert_pgn",
    "ExportCancelled",
    "export_book",
    "fallback_parse_game",
    "filter_game_summaries",
    "format_validation_report",
    "infer_fen_from_html_cursor",
    "iter_pgn_entries",
    "iter_pgn_games",
    "parse_book",
    "read_pgn_file",
    "scan_pgn_headers",
    "validate_pgn",
]
