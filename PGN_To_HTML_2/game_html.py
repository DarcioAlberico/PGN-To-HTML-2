# -*- coding: utf-8 -*-
"""HTML de cada partida a partir do modelo de domínio (domain.py).

GameRenderer substitui o antigo GameHtmlBuilder, que percorria a árvore do
python-chess. Aqui só se lê o modelo: SAN, numeração e comentários já vêm
prontos do parser. Os auxiliares de apresentação (cabeçalho, avisos, links de
análise, selo da engine) moram aqui e o módulo principal os reexporta.
"""
import html
import os
import re
from dataclasses import dataclass, field

try:
    from . import chess_diagrams
    from .engine_analysis import analyses_by_ply
    from .models import DiagramAsset, ExerciseItem
    from .nags import get_nag_symbol
except ImportError:
    import chess_diagrams
    from engine_analysis import analyses_by_ply
    from models import DiagramAsset, ExerciseItem
    from nags import get_nag_symbol


def _escape_html(s):
    """Escapa texto vindo do PGN ou da engine, inclusive aspas (usado em atributos)."""
    return html.escape(s or "")


def _generate_analysis_links(fen):
    """Gera HTML dos botões de análise para uma FEN."""
    if not fen: return ""
    
    # Encode fen for URL (spaces to %20)
    import urllib.parse
    encoded_fen = urllib.parse.quote(fen)
    
    lichess_url = f"https://lichess.org/analysis/standard/{fen.replace(' ', '_')}"
    chesscom_url = f"https://www.chess.com/analysis?fen={encoded_fen}"
    
    return f'''
    <div class="analysis-links">
        <a href="{lichess_url}" target="_blank" class="lichess-btn">Lichess</a>
        <a href="{chesscom_url}" target="_blank" class="chesscom-btn">Chess.com</a>
    </div>
    '''


def _render_move_analysis_badge(analysis):
    if not analysis:
        return ""
    score = analysis.display_score
    if not score and not analysis.best_move:
        return ""
    title_parts = []
    if score:
        title_parts.append(f"Avaliacao: {score}")
    if analysis.best_move:
        title_parts.append(f"Melhor lance: {analysis.best_move}")
    title = _escape_html(" | ".join(title_parts))
    label = _escape_html(score or analysis.best_move)
    best_attr = f' data-best="{_escape_html(analysis.best_move)}"' if analysis.best_move else ""
    return f' <span class="engine-eval" title="{title}"{best_attr}>{label}</span>'


def _render_notice(message, tone="warning"):
    color_map = {
        "warning": ("#8a6d3b", "#fcf8e3", "#d6b656"),
        "error": ("#a94442", "#f2dede", "#d9534f"),
        "info": ("#31708f", "#d9edf7", "#5bc0de"),
    }
    text_color, background, border = color_map.get(tone, color_map["warning"])
    return (
        '<div class="notice" style="margin:14px 0 22px; padding:10px 14px; '
        f'background:{background}; color:{text_color}; border-left:4px solid {border};'
        ' font-size:0.92em;">'
        f'{_escape_html(message)}</div>'
    )


def _clean_header_value(value):
    cleaned = (value or "").strip()
    if not cleaned:
        return ""
    if cleaned.lower() in {"unknown", "n/a", "na", "none", "null"}:
        return ""
    if re.fullmatch(r"[\?\.\-/:* ]+", cleaned):
        return ""
    return cleaned


def _build_header_html(idx, white, black, event, site, date, eco=""):
    clean_white = _clean_header_value(white)
    clean_black = _clean_header_value(black)
    clean_event = _clean_header_value(event)
    clean_site = _clean_header_value(site)
    clean_date = _clean_header_value(date)
    clean_eco = _clean_header_value(eco)

    if clean_white and clean_black:
        title_text = f"({idx}) {clean_white} – {clean_black}"
    elif clean_white:
        title_text = f"({idx}) {clean_white}"
    elif clean_black:
        title_text = f"({idx}) {clean_black}"
    else:
        title_text = f"({idx})"

    if clean_eco:
        title_text += f" [{clean_eco}]"

    info_parts = [part for part in (clean_event, clean_site, clean_date) if part]
    info_html = (
        f'<div class="info">{" • ".join(_escape_html(part) for part in info_parts)}</div>'
        if info_parts
        else ""
    )

    return f'<div class="headers"><div>{_escape_html(title_text)}</div>{info_html}</div>'


def render_invalid_game(game, idx, source):
    """Partida com erro de PGN: cabe\u00e7alho, aviso e o texto original intacto."""
    headers = game.headers
    header_html = _build_header_html(
        idx,
        white=headers.get("White", ""),
        black=headers.get("Black", ""),
        event=headers.get("Event", ""),
        site=headers.get("Site", ""),
        date=headers.get("Date", ""),
        eco=headers.get("ECO", ""),
    )
    notice = _render_notice(
        "Esta partida tem erro de PGN. O texto original foi preservado abaixo.",
        tone="error",
    )
    return (
        f'<section id="game-{idx}" class="game">\n{header_html}\n{notice}\n'
        f'<pre class="pgn-source">{_escape_html(source)}</pre>\n</section>'
    )


def _comment_tokens(text):
    """Comentário (já limpo pelo parser) como token de variante; [] se vazio."""
    return [f'<span class="cmt">{_escape_html(text)}</span>'] if text else []


@dataclass
class RenderedGame:
    html: str
    exercise_parts: list = field(default_factory=list)
    exercises: list = field(default_factory=list)
    diagram_assets: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


def variation_text(line):
    """Variante na ordem do PGN: lance, NAGs, comentário, alternativas a esse lance.

    Pretas recebem "N..." no início da linha e depois de comentário ou variante.
    """
    tokens = []
    needs_number = True
    for move in line:
        # Comentario antes do lance: inicio de variante ou, quando o python-chess
        # o guarda assim, texto de uma variante so com comentario (B14).
        starting = _comment_tokens(move.starting_comment)
        tokens.extend(starting)
        needs_number = needs_number or bool(starting)
        tokens.append(_move_token(move, needs_number) + "".join(get_nag_symbol(nag) for nag in move.nags))
        comment = _comment_tokens(move.comment)
        tokens.extend(comment)
        needs_number = bool(comment)
        for alternative in move.variations:
            tokens.append(f"({variation_text(alternative)})")
            needs_number = True
    return " ".join(tokens)


def _move_token(move, needs_number):
    if move.white:
        return f"{move.move_number}. {move.san}"
    if needs_number:
        return f"{move.move_number}... {move.san}"
    return move.san


class GameRenderer:
    """Desenha uma ParsedGame em HTML (um <section> por partida).

    Os diagramas são gravados em output_dir/Diagrams; ativos, exercícios e
    avisos voltam em RenderedGame.
    """

    def __init__(self, diagram_style=chess_diagrams.CLASSIC_DIAGRAM_STYLE, move_analyses=None):
        self.diagram_style = chess_diagrams.normalize_diagram_style(diagram_style)
        self.move_analyses = analyses_by_ply(move_analyses)

    def render(self, game, idx, output_dir="Diagrams"):
        self._out = RenderedGame(html="")
        self._parts = []
        self._idx = idx
        self._output_dir = output_dir

        headers = game.headers
        self._parts.append(
            _build_header_html(
                idx,
                white=headers.get("White", "?"),
                black=headers.get("Black", "?"),
                event=headers.get("Event", "?"),
                site=headers.get("Site", "?"),
                date=headers.get("Date", "????"),
                eco=headers.get("ECO", ""),
            )
        )
        fen = headers.get("FEN", "")
        if fen and headers.get("SetUp", "0") == "1":
            self._append_diagram(fen, f"diagram_partida_{idx}", "o diagrama inicial")
        if game.intro_comment:
            self._parts.append(f'<p class="comment">{_escape_html(game.intro_comment)}</p>')

        self._render_mainline(game.moves)

        result = headers.get("Result", "*")
        if result != "*":
            self._parts.append(
                f'<p class="mainline" style="font-weight:bold; text-align:right">{_escape_html(result)}</p>'
            )
        self._out.html = f'<section id="game-{idx}" class="game">\n' + "\n".join(self._parts) + "\n</section>"
        return self._out

    # ------------------------------------------------------------ linha principal

    def _render_mainline(self, moves):
        buffer = []
        for position, move in enumerate(moves):
            if move.starting_comment:  # B14: comentario guardado antes do lance
                self._flush(buffer)
                self._parts.append(f'<p class="comment">{_escape_html(move.starting_comment)}</p>')
            buffer.append(self._mainline_token(move, needs_number=not buffer))
            if move.raw_comment:
                self._flush(buffer)
                self._render_comment_block(move, moves[position + 1] if position + 1 < len(moves) else None)
            if move.variations:
                self._flush(buffer)
                for line in move.variations:
                    self._parts.append(f'<p class="variant">({variation_text(line)})</p>')
        self._flush(buffer)

    def _mainline_token(self, move, needs_number):
        token = _move_token(move, needs_number) + "".join(get_nag_symbol(nag) for nag in move.nags)
        analysis = self.move_analyses.get(move.ply)
        return token + (_render_move_analysis_badge(analysis) if analysis else "")

    def _flush(self, buffer):
        if buffer:
            self._parts.append(f'<p class="mainline">{" ".join(buffer)}</p>')
            buffer.clear()

    def _render_comment_block(self, move, next_move):
        if move.comment:
            self._parts.append(f'<p class="comment">{_escape_html(move.comment)}</p>')
        if move.wants_diagram:
            self._append_diagram(
                move.fen_after, f"diagram_partida_{self._idx}", f"o diagrama apos o lance {move.move_number}"
            )
        if move.exercise_question is not None:
            self._append_exercise(move.fen_after, move.exercise_question, next_move.san if next_move else "")

    # ------------------------------------------------------------ diagramas e exercícios

    def _diagram_block(self, fen, base_name, warning_label):
        try:
            result = chess_diagrams.render_diagram_html(
                fen,
                output_dir=os.path.join(self._output_dir, "Diagrams"),
                base_name=base_name,
                size=360,
                style=self.diagram_style,
                web_root=self._output_dir,
            )
        except Exception as exc:
            self._out.warnings.append(f"Partida {self._idx}: nao foi possivel gerar {warning_label} ({exc}).")
            return _render_notice(f"Nao foi possivel gerar {warning_label} desta partida.", tone="warning"), False
        asset = result.get("asset")
        if asset:
            self._out.diagram_assets.append(
                DiagramAsset(fen=fen, svg_path=asset["svg_path"], png_path=asset["png_path"], web_path=asset["web_path"])
            )
        return result["html"], True

    def _append_diagram(self, fen, base_name, warning_label):
        html_block, ok = self._diagram_block(fen, base_name, warning_label)
        self._parts.append(html_block)
        if ok:
            self._parts.append(_generate_analysis_links(fen))

    def _append_exercise(self, fen, question, solution):
        number = len(self._out.exercises) + 1
        diagram_html, _ok = self._diagram_block(
            fen, f"exercise_partida_{self._idx}", f"o diagrama do exercicio {number}"
        )
        question_text = question or "Encontre o melhor lance."
        solution_text = solution or "Solucao nao informada."
        html_block = (
            f'<section class="exercise" id="exercise-{self._idx}-{number}">'
            f'<h2>Exercicio {number}</h2>'
            f'{diagram_html}'
            f'<p class="exercise-question">{_escape_html(question_text)}</p>'
            '<details class="exercise-solution">'
            '<summary>Solucao</summary>'
            f'<p>{_escape_html(solution_text)}</p>'
            '</details>'
            '</section>'
        )
        self._out.exercise_parts.append(html_block)
        self._out.exercises.append(
            ExerciseItem(
                game_index=self._idx,
                exercise_index=number,
                fen=fen,
                question=question_text,
                solution=solution_text,
                html=html_block,
            )
        )
