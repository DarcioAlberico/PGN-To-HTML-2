# -*- coding: utf-8 -*-
"""Elementos de página do livro e sua forma HTML.

O GameRenderer decide a estrutura da partida uma vez, em elementos
(cabeçalho, diagrama, comentário, parágrafo de lances, variante, aviso...).
Cada formato de saída só traduz elementos: to_html aqui, e o DOCX em
docx_export.py. Antes, o DOCX relia o HTML com um HTMLParser que dependia
dos nomes de classes CSS.
"""
import html
import re
import urllib.parse
from dataclasses import dataclass
from typing import Optional

try:
    from .figurines import figurine_html
except ImportError:
    from figurines import figurine_html


# ---------------------------------------------------------------- elementos

@dataclass(frozen=True)
class Heading:
    title: str
    info: str = ""  # evento, local, rodada e data, já unidos por " • "
    extra: str = ""  # abertura e anotador


@dataclass(frozen=True)
class ChapterPage:
    """Abertura de capitulo (chapters.py)."""

    title: str
    subtitle: str = ""
    paragraphs: tuple = ()


@dataclass(frozen=True)
class Figure:
    """Diagrama: HTML pronto e o que o DOCX precisa (PNG ou texto em fonte)."""

    fen: str
    html: str
    png_path: Optional[str] = None
    text: Optional[str] = None
    caption: Optional[str] = None  # quem joga; ja incluida no html
    move: Optional[str] = None  # lance que levou a posicao ("17. Rd8#"), para o texto alternativo
    flipped: bool = False  # pretas embaixo; o texto alternativo avisa


@dataclass(frozen=True)
class AnalysisLinks:
    fen: str


@dataclass(frozen=True)
class Notice:
    text: str
    tone: str = "warning"


@dataclass(frozen=True)
class Comment:
    text: str


@dataclass(frozen=True)
class MoveToken:
    text: str
    analysis: object = None  # MoveAnalysis | None


@dataclass(frozen=True)
class InlineComment:
    """Comentário curto dentro do parágrafo de lances."""

    text: str


@dataclass(frozen=True)
class Moves:
    tokens: tuple  # MoveToken | InlineComment


@dataclass(frozen=True)
class VarMove:
    text: str


@dataclass(frozen=True)
class VarComment:
    text: str


@dataclass(frozen=True)
class VarNested:
    items: tuple


@dataclass(frozen=True)
class Variation:
    items: tuple  # VarMove | VarComment | VarNested


@dataclass(frozen=True)
class Result:
    text: str


@dataclass(frozen=True)
class Source:
    """Texto original de uma partida que não pôde ser lida."""

    text: str


@dataclass(frozen=True)
class Exercise:
    game_index: int
    number: int
    figure: object  # Figure | Notice
    question: str
    solution: str


# ---------------------------------------------------------------- pontuação

# Pontuacao que abre o comentario e pertence ao lance: "{, para enfrentar c6}", "{! forte}".
# Reticencias nao: "{... d5 e melhor}" fala de um lance das pretas.
LEADING_PUNCTUATION = re.compile(r"(?!\.\.)[.,;:!?)]+(?=\s|$)")


def space_before(item):
    """Espaco que separa um item do anterior: nenhum antes de um comentario que abre com pontuacao."""
    is_comment = isinstance(item, (InlineComment, VarComment))
    return "" if is_comment and LEADING_PUNCTUATION.match(item.text) else " "


def _join_items(items, render):
    return "".join((space_before(item) if position else "") + render(item) for position, item in enumerate(items))


# ---------------------------------------------------------------- HTML

def _escape_html(s):
    """Escapa texto vindo do PGN ou da engine, inclusive aspas (usado em atributos)."""
    return html.escape(s or "")


def analysis_urls(fen):
    return (
        f"https://lichess.org/analysis/standard/{fen.replace(' ', '_')}",
        f"https://www.chess.com/analysis?fen={urllib.parse.quote(fen)}",
    )


# No botao, so o nome do site. A explicacao vai em aria-label (leitor de tela) e title (dica do
# mouse), que nao dependem do CSS: com um <span class="sr-only">, o leitor de e-book ou o CSS
# editado que nao tinha a regra mostrava o texto inteiro, e os botoes cresciam e empilhavam.
# O nome acessivel comeca pelo texto visivel (WCAG 2.5.3).
_ANALYSE = "analisar esta posição (abre em nova aba)"


def _analysis_link(url, site, css_class):
    label = f"{site}: {_ANALYSE}"
    return (f'<a href="{url}" target="_blank" rel="noopener noreferrer" class="{css_class}" '
            f'aria-label="{label}" title="{label}">{site}</a>')


def _generate_analysis_links(fen):
    """Gera HTML dos botões de análise para uma FEN."""
    if not fen:
        return ""
    lichess_url, chesscom_url = analysis_urls(fen)
    return ("\n    <div class=\"analysis-links\">\n"
            f"        {_analysis_link(lichess_url, 'Lichess', 'lichess-btn')}\n"
            f"        {_analysis_link(chesscom_url, 'Chess.com', 'chesscom-btn')}\n"
            "    </div>\n    ")


def badge_label(analysis):
    """Texto do selo da engine ("" se não houver nota nem melhor lance)."""
    if not analysis:
        return ""
    return analysis.display_score or analysis.best_move or ""


def _render_move_analysis_badge(analysis):
    label = badge_label(analysis)
    if not label:
        return ""
    score = analysis.display_score
    title_parts = []
    if score:
        title_parts.append(f"Avaliação: {score}")
    if analysis.best_move:
        title_parts.append(f"Melhor lance: {analysis.best_move}")
    title = _escape_html(" | ".join(title_parts))
    best_attr = f' data-best="{_escape_html(analysis.best_move)}"' if analysis.best_move else ""
    return f' <span class="engine-eval" title="{title}"{best_attr}>{_escape_html(label)}</span>'


NOTICE_TONES = ("warning", "error", "info")


def _render_notice(message, tone="warning"):
    """Aviso do livro em classes (UI-RF-22, B12): as cores vem de --book-notice-*, contraste >= 5:1."""
    tone = tone if tone in NOTICE_TONES else "warning"
    return f'<div class="notice notice--{tone}">{_escape_html(message)}</div>'


def _variation_items_html(items):
    return _join_items(items, _variation_item_html)


def _variation_item_html(item):
    if isinstance(item, VarComment):
        return f'<span class="cmt">{_escape_html(item.text)}</span>'
    if isinstance(item, VarNested):
        return f"({_variation_items_html(item.items)})"
    return figurine_html(item.text)


def variation_plain_text(items):
    return _join_items(
        items, lambda item: f"({variation_plain_text(item.items)})" if isinstance(item, VarNested) else item.text)


def _exercise_html(exercise):
    return (
        f'<section class="exercise" id="exercise-{exercise.game_index}-{exercise.number}">'
        f'<h3>Exercício {exercise.number}</h3>'
        f'{to_html(exercise.figure)}'
        f'<p class="exercise-question">{_escape_html(exercise.question)}</p>'
        '<details class="exercise-solution">'
        '<summary>Solução</summary>'
        f'<p>{figurine_html(exercise.solution)}</p>'
        '</details>'
        '</section>'
    )


def _heading_html(heading):
    """Cabecalho da partida como titulo de verdade (h2), mantendo as classes do CSS (UI-RF-20, B02)."""
    lines = "".join(f'<p class="info">{_escape_html(line)}</p>' for line in (heading.info, heading.extra) if line)
    return (f'<header class="headers game-header"><h2 class="game-title">{_escape_html(heading.title)}</h2>'
            f'{lines}</header>')


def _chapter_html(chapter):
    subtitle = f'<p class="chapter-subtitle">{_escape_html(chapter.subtitle)}</p>' if chapter.subtitle else ""
    return (f"<h2>{_escape_html(chapter.title)}</h2>{subtitle}"
            + "".join(f'<p class="chapter-text">{_escape_html(text)}</p>' for text in chapter.paragraphs))


def _move_token_html(token):
    if isinstance(token, InlineComment):
        return f'<span class="cmt">{_escape_html(token.text)}</span>'
    return figurine_html(token.text) + (_render_move_analysis_badge(token.analysis) if token.analysis else "")


def _moves_html(moves):
    return '<p class="mainline">' + _join_items(moves.tokens, _move_token_html) + "</p>"


_HTML = {
    Heading: _heading_html,
    ChapterPage: _chapter_html,
    Figure: lambda e: e.html,
    AnalysisLinks: lambda e: _generate_analysis_links(e.fen),
    Notice: lambda e: _render_notice(e.text, tone=e.tone),
    Comment: lambda e: f'<p class="comment">{_escape_html(e.text)}</p>',
    Moves: _moves_html,
    Variation: lambda e: f'<p class="variant">({_variation_items_html(e.items)})</p>',
    Result: lambda e: f'<p class="mainline" style="font-weight:bold; text-align:right">{_escape_html(e.text)}</p>',
    Source: lambda e: f'<pre class="pgn-source">{_escape_html(e.text)}</pre>',
    Exercise: _exercise_html,
}


def to_html(element):
    return _HTML[type(element)](element)


def section_html(idx, elements):
    """Uma partida: <section> com os elementos, um por linha."""
    return f'<section id="game-{idx}" class="game">\n' + "\n".join(to_html(e) for e in elements) + "\n</section>"
