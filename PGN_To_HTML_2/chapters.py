# -*- coding: utf-8 -*-
"""Capitulos do livro: titulo em pagina nova, com ou sem texto, e as partidas que vem depois.

Um capitulo e um bloco do ConversionResult, como uma partida; os exportadores acham os capitulos nos
proprios blocos (parts). De onde eles vem (projeto ou PGN) e assunto de chapter_plan.
"""
import html
import re
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

try:
    from .page import ChapterPage, to_html
except ImportError:
    from page import ChapterPage, to_html

# Vai junto dos blocos, e nao no tema: o CSS do usuario pode ser qualquer um, e livro sem capitulo nao muda.
CHAPTER_CSS = """.book-chapter { margin: 4em 0 2.5em; break-before: page; }
.book-chapter h2 { margin: 0 0 0.4em; font-size: 1.8em; line-height: 1.2; text-align: center; break-after: avoid; }
.book-chapter .chapter-subtitle { margin: 0 0 1.4em; text-align: center; font-style: italic; break-after: avoid; }
.book-chapter .chapter-text { margin: 0; text-align: justify; text-indent: 1.4em; }
.book-chapter .chapter-text:first-of-type { margin-top: 1.4em; text-indent: 0; }
.toc .toc-chapter { list-style: none; margin-top: 1em; }
.toc .toc-chapter > a { font-weight: bold; }
.toc .toc-chapter > ol { margin-top: 4px; }
@media print { .book-chapter { margin-top: 2em; } }
"""

_CHAPTER = re.compile(r'<section class="book-chapter" id="(?P<anchor>chapter-\d+)"><h2>(?P<title>.*?)</h2>')
_BLOCK_GAME = re.compile(r'<section\b[^>]*\bid="(?:game|exercise)-(\d+)')
_SECTION_ID = re.compile(r'<section\b[^>]*\bid="([^"]+)"')


@dataclass(frozen=True)
class Chapter:
    title: str
    subtitle: str = ""
    text: Tuple[str, ...] = ()
    game: Optional[int] = None  # vem antes desta partida (ou da primeira depois dela); None = fim do livro
    grouped: bool = False  # so existe para as partidas que reune: sem nenhuma no livro, sai


@dataclass
class Part:
    """Um capitulo e as partidas dele; sem titulo, as que vem antes do primeiro capitulo."""

    title: str = ""
    anchor: str = ""
    games: List = field(default_factory=list)  # GameSummary


def insert(result, chapters):
    """Poe os capitulos entre os blocos do livro. chapters vem na ordem em que devem sair."""
    if not chapters:
        return
    old = list(zip(result.blocks, result.block_elements, result.block_titles, strict=True))
    waiting = list(chapters)
    for blocks in (result.blocks, result.block_elements, result.block_titles):
        blocks.clear()
    for block, elements, title in old:
        match = _BLOCK_GAME.search(block)
        number = int(match[1]) if match else 0
        due = [chapter for chapter in waiting if chapter.game is not None and chapter.game <= number]
        waiting = waiting[len(due):]
        _add(result, due, followed=True)
        result.add_block(title, number, elements, block)
    _add(result, waiting, followed=False)


def _add(result, chapters, followed):
    for position, chapter in enumerate(chapters):
        if chapter.grouped and not (followed and position == len(chapters) - 1):
            continue  # nenhuma partida do grupo saiu no livro (so exercicios, por exemplo)
        number = 1 + sum(map(is_chapter, result.blocks))
        page = ChapterPage(chapter.title, chapter.subtitle, chapter.text)
        block = f'<section class="book-chapter" id="chapter-{number}">{to_html(page)}</section>'
        result.add_block(chapter.title, 0, [page], block)


def is_chapter(block):
    return bool(_CHAPTER.match(block))


def join_blocks(blocks):
    """Blocos separados por <hr>; capitulo ja comeca em pagina nova e dispensa o traco."""
    joined = []
    for previous, block in zip([None, *blocks], blocks, strict=False):
        if previous is not None and not (is_chapter(previous) or is_chapter(block)):
            joined.append("<hr>")
        joined.append(block)
    return "".join(joined)


def parts(blocks, summaries):
    """Os capitulos do livro na ordem, cada um com as partidas dele."""
    positions, openings = {}, []
    for position, block in enumerate(blocks):
        match = _CHAPTER.match(block)
        if match:
            openings.append((position, Part(html.unescape(match["title"]), match["anchor"])))
        for anchor in _SECTION_ID.findall(block):
            positions.setdefault(anchor, position)
    found = [Part()]
    for summary in summaries or []:
        while openings and openings[0][0] < positions.get(summary.anchor, 0):
            found.append(openings.pop(0)[1])
        found[-1].games.append(summary)
    found += [part for _position, part in openings]
    return [part for part in found if part.anchor or part.games]


def style_html(blocks):
    return f"<style>{CHAPTER_CSS}</style>" if any(map(is_chapter, blocks)) else ""
