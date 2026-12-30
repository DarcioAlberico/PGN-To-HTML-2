# -*- coding: utf-8 -*-
"""Partida do modelo de domínio (domain.py) em elementos de página (page.py).

GameRenderer decide a estrutura uma vez: cabeçalho, diagramas, parágrafos de
lances, comentários, variantes, resultado e exercícios. O HTML sai de
page.section_html e o DOCX de docx_export.py, ambos a partir dos mesmos
elementos.
"""
import os
import re
from dataclasses import dataclass, field

try:
    from . import chess_diagrams
    from .figurines import capitalize_paragraph
    from .engine_analysis import analyses_by_ply
    from .exercise_solutions import NOT_GIVEN
    from .models import DiagramAsset, ExerciseItem
    from .nags import get_nag_symbol
    from .page import (  # noqa: F401 (auxiliares reexportados)
        AnalysisLinks,
        Comment,
        Exercise,
        Figure,
        Heading,
        Moves,
        MoveToken,
        Notice,
        Result,
        Source,
        VarComment,
        Variation,
        VarMove,
        VarNested,
        InlineComment,
        _escape_html,
        _generate_analysis_links,
        _heading_html,
        _render_move_analysis_badge,
        _render_notice,
        section_html,
        to_html,
    )
except ImportError:
    import chess_diagrams
    from figurines import capitalize_paragraph
    from engine_analysis import analyses_by_ply
    from exercise_solutions import NOT_GIVEN
    from models import DiagramAsset, ExerciseItem
    from nags import get_nag_symbol
    from page import (  # noqa: F401 (auxiliares reexportados)
        AnalysisLinks,
        Comment,
        Exercise,
        Figure,
        Heading,
        Moves,
        MoveToken,
        Notice,
        Result,
        Source,
        VarComment,
        Variation,
        VarMove,
        VarNested,
        InlineComment,
        _escape_html,
        _generate_analysis_links,
        _heading_html,
        _render_move_analysis_badge,
        _render_notice,
        section_html,
        to_html,
    )


def _clean_header_value(value):
    cleaned = (value or "").strip()
    if not cleaned:
        return ""
    if cleaned.lower() in {"unknown", "n/a", "na", "none", "null"}:
        return ""
    if re.fullmatch(r"[\?\.\-/:* ]+", cleaned):
        return ""
    return re.sub(r'\\(["\\])', r"\1", cleaned)  # o PGN escreve \" dentro da tag


_PGN_DATE = re.compile(r"(\d{4}|\?{4})\.(\d{2}|\?\?)\.(\d{2}|\?\?)")


def format_pgn_date(raw):
    """Data PGN para o leitor: 23/03/2026, 03/1999, 1858; desconhecida some."""
    cleaned = _clean_header_value(raw)
    match = _PGN_DATE.fullmatch(cleaned)
    if not match:
        return cleaned
    year, month, day = (None if "?" in part else part for part in match.groups())
    if not year:
        return ""
    if not month:
        return year
    return f"{day}/{month}/{year}" if day else f"{month}/{year}"


def _player(name, elo):
    name = _clean_header_value(name)
    elo = _clean_header_value(elo)
    if not name:
        return ""
    return f"{name} ({elo})" if elo and elo != "0" else name


def heading_for(idx, white, black, event, site, date, eco="", round_="", white_elo="", black_elo="",
                opening="", annotator=""):
    players = [p for p in (_player(white, white_elo), _player(black, black_elo)) if p]
    # Sem jogadores, o mesmo nome do sumario e do capitulo do EPUB.
    title = f"({idx}) " + " – ".join(players) if players else f"Partida {idx}"
    clean_eco = _clean_header_value(eco)
    if clean_eco:
        title += f" [{clean_eco}]"
    clean_round = _clean_header_value(round_)
    info_parts = (
        _clean_header_value(event),
        _clean_header_value(site),
        f"Rodada {clean_round}" if clean_round else "",
        format_pgn_date(date),
    )
    clean_annotator = _clean_header_value(annotator)
    extra_parts = (_clean_header_value(opening), f"Anotador: {clean_annotator}" if clean_annotator else "")
    return Heading(
        title=title,
        info=" • ".join(part for part in info_parts if part),
        extra=" • ".join(part for part in extra_parts if part),
    )


def _heading_from_headers(idx, headers, default="?"):
    return heading_for(
        idx,
        white=headers.get("White", default),
        black=headers.get("Black", default),
        event=headers.get("Event", default),
        site=headers.get("Site", default),
        date=headers.get("Date", "????" if default else ""),
        eco=headers.get("ECO", ""),
        round_=headers.get("Round", ""),
        white_elo=headers.get("WhiteElo", ""),
        black_elo=headers.get("BlackElo", ""),
        opening=headers.get("Opening", ""),
        annotator=headers.get("Annotator", ""),
    )


# Comentarios ate este tamanho ficam no paragrafo de lances (decisao de F6).
INLINE_COMMENT_MAX = 120

INVALID_GAME_NOTICE = "Esta partida tem erro de PGN. O texto original foi preservado abaixo."


def invalid_game_elements(game, idx, source):
    """Partida com erro de PGN: cabeçalho, aviso e o texto original intacto."""
    return [
        _heading_from_headers(idx, game.headers, default=""),
        Notice(INVALID_GAME_NOTICE, tone="error"),
        Source(source),
    ]


def compatibility_elements(note, source, idx=None, headers=None):
    """Partida em modo de compatibilidade (HTML por regex): no DOCX, aviso e texto original."""
    heading = [_heading_from_headers(idx, headers, default="")] if headers is not None else []
    return heading + [Notice(note), Source(source)]


def render_invalid_game(game, idx, source):
    return section_html(idx, invalid_game_elements(game, idx, source))


@dataclass
class RenderedGame:
    html: str
    elements: list = field(default_factory=list)
    exercise_parts: list = field(default_factory=list)
    exercise_elements: list = field(default_factory=list)
    exercises: list = field(default_factory=list)
    diagram_assets: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


def variation_items(line):
    """Variante na ordem do PGN: lance, NAGs, comentário, alternativas a esse lance.

    Pretas recebem "N..." no início da linha e depois de comentário ou variante.
    """
    items = []
    needs_number = True
    for move in line:
        # Comentario antes do lance: inicio de variante ou, quando o python-chess
        # o guarda assim, texto de uma variante so com comentario (B14).
        if move.starting_comment:
            items.append(_var_comment(items, move.starting_comment))
            needs_number = True
        items.append(VarMove(_move_token(move, needs_number) + _nag_symbols(move)))
        needs_number = bool(move.comment)
        if move.comment:
            items.append(_var_comment(items, move.comment))
        for alternative in move.variations:
            items.append(VarNested(tuple(variation_items(alternative))))
            needs_number = True
    return items


def _var_comment(items, text):
    """Comentario que abre a variante comeca com maiuscula, como um paragrafo."""
    return VarComment(text if items else capitalize_paragraph(text))


def side_to_move_caption(fen):
    """Legenda do diagrama: quem joga, xeque, xeque-mate ou afogamento."""
    return chess_diagrams.position_caption(fen)


def _move_token(move, needs_number):
    if move.white:
        return f"{move.move_number}. {move.san}"
    if needs_number:
        return f"{move.move_number}... {move.san}"
    return move.san


def _nag_symbols(move):
    return "".join(get_nag_symbol(nag) for nag in move.nags)


class GameRenderer:
    """Desenha uma ParsedGame em elementos de página e em HTML (um <section>).

    Os diagramas são gravados em output_dir/Diagrams; ativos, exercícios e
    avisos voltam em RenderedGame.
    """

    def __init__(self, diagram_style=chess_diagrams.CLASSIC_DIAGRAM_STYLE, move_analyses=None,
                 inline_comment_max=INLINE_COMMENT_MAX, diagram_side=chess_diagrams.DIAGRAM_SIDE_WHITE):
        self.diagram_style = chess_diagrams.normalize_diagram_style(diagram_style)
        self.diagram_side = diagram_side
        self.move_analyses = analyses_by_ply(move_analyses)
        self.inline_comment_max = inline_comment_max

    def render(self, game, idx, output_dir="Diagrams"):
        self._out = RenderedGame(html="")
        self._elements = self._out.elements
        self._idx = idx
        self._output_dir = output_dir

        headers = game.headers
        self._elements.append(_heading_from_headers(idx, headers))
        fen = headers.get("FEN", "")
        if fen:  # FEN invalida ja virou InvalidGame; SetUp nao e exigido (B11)
            self._append_diagram(fen, f"diagram_partida_{idx}", "o diagrama inicial",
                                 flip_marker=game.initial_diagram_flipped)
        if game.intro_comment:
            self._elements.append(Comment(capitalize_paragraph(game.intro_comment)))
        self._render_initial_markers(game, already_drawn=bool(fen))
        if game.ignored_markers:
            self._out.warnings.append(
                f"Partida {idx}: diagrama ou exercício pedido dentro de variante não aparece no livro "
                f"({game.ignored_markers}); ponha o pedido num lance da linha principal.")

        self._render_mainline(game.moves)

        result = headers.get("Result", "*")
        if result != "*":
            self._elements.append(Result(result))
        self._out.html = section_html(idx, self._elements)
        return self._out

    def _render_initial_markers(self, game, already_drawn):
        """Diagrama e exercicio pedidos antes do primeiro lance: valem para a posicao inicial."""
        if game.wants_initial_diagram and not already_drawn:
            self._append_diagram(game.initial_fen, f"diagram_partida_{self._idx}", "o diagrama inicial",
                                 flip_marker=game.initial_diagram_flipped)
        if game.initial_exercise_question is not None:
            self._append_exercise(game.initial_fen, game.initial_exercise_question,
                                  game.moves[0].san if game.moves else "")

    # ------------------------------------------------------------ linha principal

    def _render_mainline(self, moves):
        buffer = []
        needs_number = True  # pretas recebem "N..." no inicio e depois de comentario, diagrama ou variante
        for position, move in enumerate(moves):
            if move.starting_comment:  # B14: comentario guardado antes do lance
                needs_number = self._add_comment(buffer, move.starting_comment)
            buffer.append(self._mainline_token(move, needs_number=needs_number))
            needs_number = False
            if move.comment:
                needs_number = self._add_comment(buffer, move.comment)
            next_move = moves[position + 1] if position + 1 < len(moves) else None
            if self._break_paragraph(buffer, move, next_move):
                needs_number = True
        self._flush(buffer)

    def _break_paragraph(self, buffer, move, next_move):
        """Diagrama, exercicio e variantes saem do paragrafo de lances. Devolve True se sairam."""
        broke = False
        if move.wants_diagram or move.exercise_question is not None:
            self._flush(buffer)
            self._render_position_blocks(move, next_move)
            broke = True
        if move.variations:
            self._flush(buffer)
            self._elements.extend(Variation(tuple(variation_items(line))) for line in move.variations)
            broke = True
        return broke

    def _add_comment(self, buffer, text):
        """Comentario curto fica no paragrafo de lances; o longo ganha paragrafo proprio."""
        if len(text) <= self.inline_comment_max:
            # No inicio do paragrafo de lances, o comentario abre o paragrafo: maiuscula.
            buffer.append(InlineComment(text if buffer else capitalize_paragraph(text)))
        else:
            self._flush(buffer)
            self._elements.append(Comment(capitalize_paragraph(text)))
        return True

    def _mainline_token(self, move, needs_number):
        return MoveToken(_move_token(move, needs_number) + _nag_symbols(move), self.move_analyses.get(move.ply))

    def _flush(self, buffer):
        if buffer:
            self._elements.append(Moves(tuple(buffer)))
            buffer.clear()

    def _render_position_blocks(self, move, next_move):
        if move.wants_diagram:
            self._append_diagram(
                move.fen_after, f"diagram_partida_{self._idx}", f"o diagrama após o lance {move.move_number}",
                move=_move_token(move, True), flip_marker=move.diagram_flipped,
            )
        if move.exercise_question is not None:
            self._append_exercise(move.fen_after, move.exercise_question, next_move.san if next_move else "",
                                  move=_move_token(move, True))

    # ------------------------------------------------------------ diagramas e exercícios

    def _figure(self, fen, base_name, warning_label, move=None, flip_marker=False):
        flipped = chess_diagrams.diagram_flipped(fen, self.diagram_side, flip_marker)
        try:
            result = chess_diagrams.render_diagram_html(
                fen,
                output_dir=os.path.join(self._output_dir, "Diagrams"),
                base_name=base_name,
                size=360,
                style=self.diagram_style,
                web_root=self._output_dir,
                caption=side_to_move_caption(fen),
                move=move,
                flipped=flipped,
            )
        except Exception as exc:
            self._out.warnings.append(f"Partida {self._idx}: não foi possível gerar {warning_label} ({exc}).")
            return Notice(f"Não foi possível gerar {warning_label} desta partida."), False
        asset = result.get("asset")
        if asset:
            self._out.diagram_assets.append(
                DiagramAsset(fen=fen, svg_path=asset["svg_path"], png_path=asset["png_path"], web_path=asset["web_path"])
            )
            return Figure(fen=fen, html=result["html"], png_path=asset["png_path"], caption=side_to_move_caption(fen),
                          move=move, flipped=flipped), True
        text = chess_diagrams.build_font_diagram_text(fen, self.diagram_style, flipped)
        return Figure(fen=fen, html=result["html"], text=text, caption=side_to_move_caption(fen), move=move,
                      flipped=flipped), True

    def _append_diagram(self, fen, base_name, warning_label, move=None, flip_marker=False):
        figure, ok = self._figure(fen, base_name, warning_label, move, flip_marker)
        self._elements.append(figure)
        if ok:
            self._elements.append(AnalysisLinks(fen))

    def _append_exercise(self, fen, question, solution, move=None):
        number = len(self._out.exercises) + 1
        figure, _ok = self._figure(fen, f"exercise_partida_{self._idx}", f"o diagrama do exercicio {number}", move)
        exercise = Exercise(
            game_index=self._idx,
            number=number,
            figure=figure,
            question=capitalize_paragraph(question) or "Encontre o melhor lance.",
            solution=solution or NOT_GIVEN,
        )
        html_block = to_html(exercise)
        self._out.exercise_parts.append(html_block)
        self._out.exercise_elements.append(exercise)
        self._out.exercises.append(
            ExerciseItem(
                game_index=self._idx,
                exercise_index=number,
                fen=fen,
                question=exercise.question,
                solution=exercise.solution,
                html=html_block,
            )
        )
