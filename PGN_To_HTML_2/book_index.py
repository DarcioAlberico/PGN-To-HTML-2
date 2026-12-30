# -*- coding: utf-8 -*-
"""Indices do fim do livro: jogadores e aberturas.

Puro: recebe os GameSummary do livro e devolve indices com nome e partidas, na ordem de
impressao. Cada formato escreve os numeros do seu jeito: o da partida no HTML, no EPUB e
no DOCX; o da pagina no PDF (page_numbers, lido do proprio PDF por pdf_export).
"""
import html
import re
from collections import defaultdict
from dataclasses import dataclass

try:
    from .eco_names import eco_code, family_name
    from .exercise_solutions import SOLUTIONS_CSS
    from .text_find import fold
except ImportError:
    from eco_names import eco_code, family_name
    from exercise_solutions import SOLUTIONS_CSS
    from text_find import fold

NONE, PLAYERS, OPENINGS, BOTH = "none", "players", "openings", "both"
KINDS = (NONE, PLAYERS, OPENINGS, BOTH)

GAME_NOTE = "Os números são os das partidas."
PAGE_NOTE = "Os números são os das páginas."


@dataclass(frozen=True)
class Entry:
    name: str
    games: tuple  # GameSummary, na ordem do livro


@dataclass(frozen=True)
class Index:
    id: str
    title: str
    entries: tuple


@dataclass(frozen=True)
class Reference:
    """Um numero do indice: o texto mostrado, a ancora da partida e a explicacao."""

    text: str
    anchor: str
    label: str


def normalize_kind(kind):
    kind = (kind or NONE).strip().lower()
    if kind not in KINDS:
        raise ValueError(f"Índice desconhecido: {kind}")
    return kind


# ---------------------------------------------------------------- entradas

def _player_name(name):
    """Espacos, virgula e reticencias por igual: "Tal,M." e "Tal,  M..." viram "Tal, M."."""
    return re.sub(r"\.{2,}$", ".", " ".join(re.sub(r"\s*,\s*", ", ", name).split()))


def _entries(games_by_key, names):
    """Em ordem alfabetica sem acentos; o proprio nome desempata, para a ordem ser sempre a mesma."""
    entries = [Entry(names[key], tuple(games)) for key, games in games_by_key.items()]
    return tuple(sorted(entries, key=lambda entry: (fold(entry.name), entry.name)))


_RESULTS = {"1-0", "0-1", "1/2-1/2", "1/2"}
_ANONYMOUS = {"nn", "n.n.", "n.n", "n. n."}


def _is_played_game(summary):
    """Partida entre dois jogadores, e nao capitulo ou exercicio com o titulo na tag White.

    Livros em PGN trazem "Chapter 1", "Mate em 2" ou "1...d6" no lugar dos nomes. Partida tem os dois
    nomes e ao menos dois destes sinais: resultado, ano, nomes sem algarismo (apelido de site tem)."""
    if not (summary.white and summary.black):
        return False
    signs = (summary.result in _RESULTS, re.search(r"\d{4}", summary.date),
             not re.search(r"\d", summary.white + summary.black))
    return sum(map(bool, signs)) >= 2


def player_entries(summaries):
    """Jogador -> partidas. Maiusculas nao contam; vale a primeira grafia do livro."""
    games, names = defaultdict(list), {}
    for summary in filter(_is_played_game, summaries):
        players = [name for name in (_player_name(summary.white), _player_name(summary.black))
                   if name.casefold() not in _ANONYMOUS]
        for name in players:
            names.setdefault(name.casefold(), name)
        for key in dict.fromkeys(name.casefold() for name in players):  # contra si mesmo: uma vez
            games[key].append(summary)
    return _entries(games, names)


def _opening_names(summaries):
    """Codigo -> nomes de abertura (tag Opening) que as partidas dele trazem."""
    names = defaultdict(dict)
    for summary in summaries:
        if summary.opening:
            names[eco_code(summary.eco)].setdefault(summary.opening.casefold(), summary.opening)
    return names


def _opening_label(summary, names):
    """"B90 Defesa Siciliana": o nome da partida; sem ele, o unico nome do codigo no livro ou o da familia."""
    code = eco_code(summary.eco)
    known = names.get(code, {})
    name = known.get(summary.opening.casefold(), "")
    if not name and code:
        name = next(iter(known.values())) if len(known) == 1 else family_name(code)
    return f"{code} {name}".strip() or summary.eco


def opening_entries(summaries):
    """Abertura -> partidas, por codigo ECO; as que so tem nome vao depois dos codigos."""
    known = _opening_names(summaries)
    games, names = defaultdict(list), {}
    for summary in summaries:
        label = _opening_label(summary, known)
        if label:
            names.setdefault(label.casefold(), label)
            games[label.casefold()].append(summary)
    return tuple(sorted(_entries(games, names), key=lambda entry: not eco_code(entry.name)))


_BUILDERS = (
    (PLAYERS, "index-players", "Índice de jogadores", player_entries),
    (OPENINGS, "index-openings", "Índice de aberturas", opening_entries),
)


def build_indexes(kind, summaries):
    """Os indices pedidos que tem alguma entrada: livro sem ECO nao ganha indice de aberturas vazio."""
    kind = normalize_kind(kind)
    summaries = [summary for summary in (summaries or []) if summary.anchor]
    indexes = [Index(index_id, title, build(summaries))
               for name, index_id, title, build in _BUILDERS if kind in (name, BOTH)]
    return [index for index in indexes if index.entries]


def references(entry, page_numbers=None):
    """Numeros de uma entrada. Com page_numbers (ancora -> pagina), a pagina, uma vez cada."""
    if page_numbers is None:
        return [Reference(str(game.index), game.anchor, f"Partida {game.index}: {game.title}") for game in entry.games]
    found = {}
    for game in entry.games:
        page = page_numbers[game.anchor]
        found.setdefault(page, Reference(str(page), game.anchor, f"Página {page}: {game.title}"))
    return [found[page] for page in sorted(found)]


# ---------------------------------------------------------------- HTML e EPUB

# "toc book-index": as cores de links e titulos do sumario valem aqui, em qualquer tema.
INDEX_CSS = """.toc.book-index { margin: 60px 0 0; padding: 0; border: 0; break-before: page; break-after: auto; }
.toc.book-index + .toc.book-index { margin-top: 40px; break-before: auto; }
.book-index h2 { break-after: avoid; }
.book-index .index-note { margin: 0 0 14px; font-size: 0.9em; font-style: italic; break-after: avoid; }
.book-index ul { list-style: none; margin: 0; padding: 0; columns: 2 15em; column-gap: 2.5em; }
.toc.book-index li { margin: 0 0 6px; padding-left: 1.2em; text-indent: -1.2em; break-inside: avoid; }
@media print { .index-rule { display: none; } }
"""

_SECTION_ID = re.compile(r'<section\b[^>]*\bid="([^"]+)"')


def block_anchors(blocks):
    """Ancora -> posicao do bloco (HTML de uma partida ou exercicio) em que ela esta."""
    anchors = {}
    for position, block in enumerate(blocks):
        for anchor in _SECTION_ID.findall(block):
            anchors.setdefault(anchor, position)
    return anchors


def _reference_html(reference, href):
    label = html.escape(reference.label)
    return f'<a href="{html.escape(href(reference.anchor))}" aria-label="{label}" title="{label}">{reference.text}</a>'


def index_html(index, page_numbers=None, href="#{}".format):
    """Uma <section> com o indice; href monta o endereco de uma ancora (no EPUB, outro arquivo)."""
    items = "\n".join(
        f'<li><span class="index-name">{html.escape(entry.name)}</span> '
        + ", ".join(_reference_html(reference, href) for reference in references(entry, page_numbers)) + "</li>"
        for entry in index.entries
    )
    note = GAME_NOTE if page_numbers is None else PAGE_NOTE
    return (f'<section class="toc book-index" id="{index.id}" role="doc-index" aria-labelledby="{index.id}-title">'
            f'<h2 id="{index.id}-title">{index.title}</h2><p class="index-note">{note}</p>\n<ul>{items}</ul></section>')


def indexes_html(indexes, page_numbers=None, solutions=""):
    """O fim do HTML: a lista de solucoes (exercise_solutions; so no papel) e os indices, com o proprio
    CSS; "" sem nenhum dos dois."""
    if not indexes and not solutions:
        return ""
    css = INDEX_CSS + (SOLUTIONS_CSS if solutions else "")
    parts = ([solutions] if solutions else []) + [index_html(index, page_numbers) for index in indexes]
    return ('<hr class="index-rule">' if indexes else "") + f"<style>{css}</style>\n" + "\n".join(parts)


def toc_links_html(indexes):
    """Linha do sumario que leva aos indices."""
    if not indexes:
        return ""
    links = " • ".join(f'<a href="#{index.id}">{index.title}</a>' for index in indexes)
    return f'<p class="toc-indexes">{links}</p>'
