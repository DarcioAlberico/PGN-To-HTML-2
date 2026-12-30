# -*- coding: utf-8 -*-
"""Quais capitulos o livro tem: os escritos no projeto (content.chapters) e os que o PGN indica (chapters_by).

Livros em PGN guardam prefacio, introducao e aberturas de capitulo como "partidas" sem lances, com o
titulo na tag White; outros repetem o capitulo em White ou em Event de cada partida.
"""
import re

try:
    from . import converter, pgn_parsing, plain_text
    from .book_project import CHAPTERS_BY, ProjectError
    from .chapters import Chapter
    from .domain import ParsedGame
    from .eco_names import eco_code, family_name
    from .game_html import _clean_header_value
except ImportError:
    import converter
    import pgn_parsing
    import plain_text
    from book_project import CHAPTERS_BY, ProjectError
    from chapters import Chapter
    from domain import ParsedGame
    from eco_names import eco_code, family_name
    from game_html import _clean_header_value

NO_CHAPTERS, TITLES = CHAPTERS_BY[:2]
OTHERS = "Outras partidas"


def _year(summary):
    match = re.match(r"\d{4}", summary.date)
    return match[0] if match else ""


_GROUPS = {
    "white": lambda summary: summary.white,
    "event": lambda summary: summary.event,
    "year": _year,
    "opening": lambda summary: family_name(eco_code(summary.eco)),
}


def _line(text):
    return " ".join(plain_text.clean(text).split())


def _own_chapters(items, total):
    """Capitulos do projeto. Texto: linha em branco separa os paragrafos."""
    problems = [f"content.chapters[{position}].before: partida {item['before']} não encontrada (há {total})."
                for position, item in enumerate(items) if item.get("before", 0) > total]
    problems += [f"content.chapters[{position}].title: informe o título."
                 for position, item in enumerate(items) if not _line(item["title"])]
    if problems:
        raise ProjectError(problems)
    return [Chapter(_line(item["title"]), _line(item.get("subtitle", "")),
                    tuple(filter(None, map(_line, re.split(r"\n\s*\n", item.get("text", ""))))), item.get("before"))
            for item in items]


def _in_selection(chapters, selected):
    """So os capitulos que tem partida escolhida entre eles e o seguinte; os do fim do livro ficam."""
    if selected is None:
        return chapters
    starts = sorted({chapter.game for chapter in chapters if chapter.game is not None})
    used = {start for start, end in zip(starts, [*starts, float("inf")][1:], strict=True)
            if any(start <= number < end for number in selected)}
    return [chapter for chapter in chapters if chapter.game is None or chapter.game in used]


def _is_title(game):
    """Entrada so de texto: titulo em White, sem posicao, lance de verdade nem marcador de diagrama."""
    return (isinstance(game, ParsedGame) and bool(_clean_header_value(game.headers.get("White")))
            and not game.headers.get("FEN") and all(move.is_null and not move.variations for move in game.moves)
            and not game.wants_initial_diagram and not any(move.wants_diagram for move in game.moves))


def _title_chapter(entry):
    game = entry.game
    comments = [game.intro_comment]
    for move in game.moves:
        comments += [move.starting_comment, move.comment]
    text = [_line(paragraph) for comment in comments for paragraph in pgn_parsing.paragraphs(comment)]
    return Chapter(_line(game.headers.get("White")), _line(_clean_header_value(game.headers.get("Black"))),
                   tuple(filter(None, text)), entry.index)


def has_titles(text):
    """O PGN tem entradas que chapters_by=titles faria capitulos?"""
    return any(_is_title(entry.game) for entry in converter.parse_book(text).entries)


def _grouped(summaries, value_of):
    """Capitulo novo a cada mudanca do valor; as partidas sem ele, depois do primeiro, sao OTHERS."""
    found, current = [], ""
    for summary in summaries:
        title = _line(value_of(summary)) or (OTHERS if current else "")
        if title != current:
            found.append(Chapter(title, game=summary.index, grouped=True))
            current = title
    return found


def plan(content, text, selected=None):
    """(capitulos na ordem, partidas escolhidas sem as que viraram capitulo, avisos)."""
    own, by = content.get("chapters", []), content.get("chapters_by", NO_CHAPTERS)
    if not own and by == NO_CHAPTERS:
        return [], selected, []
    summaries = converter.scan_pgn_headers(text)
    chapters, found, notes = _in_selection(_own_chapters(own, len(summaries)), selected), [], []
    chosen = [summary for summary in summaries if selected is None or summary.index in selected]
    if by == TITLES:
        entries = [entry for entry in converter.parse_book(text).entries if selected is None or entry.index in selected]
        titles = [entry for entry in entries if _is_title(entry.game)]
        found = [_title_chapter(entry) for entry in titles]
        selected = {summary.index for summary in chosen} - {entry.index for entry in titles}
    elif by != NO_CHAPTERS:
        found = _grouped(chosen, _GROUPS[by])
        repeated = len(found) - len({chapter.title for chapter in found})
        if repeated:
            notes.append(f"{repeated} capítulo(s) com título repetido: as partidas não estão agrupadas no PGN "
                         "(ordene antes com o comando partidas --sort).")
    if by != NO_CHAPTERS and not found:
        notes.append(f"Nenhum capítulo encontrado no PGN (chapters_by: {by}).")
    # Na mesma partida, o capitulo escrito no projeto vem antes do que o PGN indica.
    chapters = sorted(chapters + found, key=lambda chapter: float("inf") if chapter.game is None else chapter.game)
    return chapters, selected, notes
