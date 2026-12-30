# -*- coding: utf-8 -*-
"""PGN sem janela: ler uma partida, escolher partidas de varios arquivos e anotar lances.

Trabalha no texto original de cada partida, nao na arvore: exportar pelo python-chess trocaria a
quebra das linhas, a ordem das tags e os simbolos de quem anotou. O PGN de origem nunca e gravado.
"""
import re

try:
    from . import converter, games_filter, pgn_parsing
    from .book_project import ProjectError
except ImportError:
    import converter
    import games_filter
    import pgn_parsing
    from book_project import ProjectError

SORTS = ("data", "eco", "brancas", "evento")

# Os mesmos simbolos de chess.pgn.MOVETEXT_REGEX. annotate() confere o resultado lendo a partida de novo.
_TOKEN = re.compile(
    r"(?P<skip>\{[^}]*\}?|;[^\n]*|^%[^\n]*|\$\d+|[?!]{1,2}|1-0|0-1|1/2-1/2|\*)|(?P<open>\()|(?P<close>\))|"
    r"(?P<move>[NBKRQ]?[a-h]?[1-8]?[-x]?[a-h][1-8](?:=?[nbrqkNBRQK])?|--|Z0|0000|@@@@|O-O(?:-O)?|0-0(?:-0)?)",
    re.MULTILINE)
_AFTER_MOVE = re.compile(r"[+#]*(?:\s*(?:[?!]{1,2}|\$\d+|\{[^}]*\}))*")
_COMMENTS = re.compile(r"(?:\s*\{[^}]*\})*")
_HEADERS = re.compile(r'(?:[ \t]*\[[A-Za-z0-9][\w+#=:-]*\s+"[^\n]*\s*)*')


# ----------------------------------------------------------------- uma partida

def find_game(text, number):
    """(partida, texto original) da partida de numero dado."""
    found = next((entry for index, entry in enumerate(converter.iter_pgn_entries(text), 1) if index == number), None)
    if found is None:
        raise ValueError(f"partida {number} não encontrada")
    return found


def move_index(game, move):
    """Quantos meios-lances da linha principal ate `move`: '17' (brancas), '17...' (pretas), '0' (inicio), '' (fim)."""
    nodes = list(game.mainline())
    move = move.strip()
    if not move:
        return len(nodes)
    match = re.fullmatch(r"(\d+)(\.\.\.|\.)?", move)
    if not match:
        raise ValueError(f"lance inválido: {move!r} (use 17 para o das brancas ou 17... para o das pretas)")
    number, white = int(match.group(1)), match.group(2) != "..."
    if number == 0:
        return 0
    board = game.board()
    for index, node in enumerate(nodes, 1):
        if board.fullmove_number == number and board.turn == white:
            return index
        board.push(node.move)
    raise ValueError(f"não tem o lance {move}")


def read_game(text, number, limit=20_000):
    """Partida para ler: cabecalho, quantidade de lances e o PGN original (ate `limit` caracteres)."""
    game, source = find_game(text, number)
    return {"number": number, "headers": dict(game.headers), "moves": sum(1 for _node in game.mainline()),
            "errors": [str(error) for error in game.errors] + pgn_parsing.misread_errors(source),
            "pgn": source[:limit], "truncated": len(source) > limit}


def read_games(text, numbers, limit=50_000):
    """Varias partidas de uma vez, com `limit` caracteres para o conjunto."""
    return [read_game(text, number, limit // len(numbers)) for number in numbers]


# ----------------------------------------------------------------- anotar

def _note_text(note, where):
    """Comentario do PGN com o texto e os marcadores da nota."""
    comment = " ".join(note.get("comment", "").split())
    parts = [comment.replace("{", "(").replace("}", ")")] if comment else []
    if note.get("diagram") or note.get("flip"):
        parts.append("[%diag flip]" if note.get("flip") else "[%diag]")
    if note.get("exercise"):
        question = " ".join(note["exercise"].split()).translate(str.maketrans('"{}[]', "'()()"))
        parts.append(f'[%exercise "{question}"]')
    if not parts:
        raise ProjectError([f"{where}: diga comment, diagram ou exercise."])
    return " {" + " ".join(parts) + "}"


def _insertion_points(source):
    """Posicoes do texto em que entra um comentario: antes do 1o lance e depois de cada lance da linha principal."""
    start = _HEADERS.match(source).end()
    points, depth = [_COMMENTS.match(source, start).end()], 0
    position = points[0]
    while match := _TOKEN.search(source, position):
        position = match.end()
        if match.group("open"):
            depth += 1
        elif match.group("close"):
            depth = max(0, depth - 1)
        elif match.group("move") and not depth:
            position = _AFTER_MOVE.match(source, position).end()
            points.append(position)
    return points


def _moves(game):
    return list(game.mainline_moves())


def _kept(before, after, inserts):
    """A partida anotada tem os mesmos lances, e cada nota ficou no lance dela."""
    if after is None or _moves(before) != _moves(after):
        return False
    nodes = [after, *after.mainline()]
    return all("".join(note.split()) in "".join(nodes[index].comment.split())
               for index, text in inserts.items() for note in re.findall(r"\{([^}]*)\}", text))


def _annotated(game, source, notes, number):
    """Texto da partida com as notas [(posicao na lista, nota)]."""
    if game.errors or pgn_parsing.misread_errors(source):
        raise ProjectError([f"content.notes: a partida {number} tem erro de PGN e não pode receber notas."])
    points, inserts = _insertion_points(source), {}
    for position, note in notes:
        where = f"content.notes[{position}]"
        try:
            index = move_index(game, note.get("move", ""))
        except ValueError as exc:
            raise ProjectError([f"{where}: partida {number}: {exc}"]) from exc
        inserts[index] = inserts.get(index, "") + _note_text(note, where)
    if len(points) == len(_moves(game)) + 1:
        for index in sorted(inserts, reverse=True):
            head = source[:points[index]]
            # Na linha de uma tag, o comentario seria lido como parte dela.
            only_tags = head and _HEADERS.match(head).end() == len(head)
            line = "\n\n" if only_tags and not head[-1].isspace() else ""
            source = head + line + inserts[index] + source[points[index]:]
        if _kept(game, next(converter.iter_pgn_games(source), None), inserts):
            return source
    raise ProjectError([f"content.notes: não consegui localizar os lances da partida {number} no texto."])


def annotate(text, notes, skip_unreadable=False):
    """O PGN com os comentarios, diagramas e exercicios de `notes` nos lances pedidos.

    skip_unreadable: deixa como esta a partida em que nao da para por a nota, em vez de dar erro."""
    if not notes:
        return text
    text = converter.clean_pgn_text(text)
    wanted = {}
    for position, note in enumerate(notes):
        wanted.setdefault(note["game"], []).append((position, note))
    pieces, copied = [], 0
    for number, (game, start, end) in enumerate(converter.iter_pgn_spans(text), 1):
        if number in wanted:
            try:
                changed = _annotated(game, text[start:end], wanted.pop(number), number)
            except ProjectError:
                if not skip_unreadable:
                    raise
                changed = text[start:end]
            pieces += [text[copied:start], changed]
            copied = end
            if not wanted:
                break
    if wanted:
        raise ProjectError([f"content.notes[{found[0][0]}]: partida {number} não encontrada."
                            for number, found in sorted(wanted.items())])
    return "".join(pieces) + text[copied:]


# ----------------------------------------------------------------- escolher e juntar

def _sort_key(name):
    def key(entry):
        summary = entry[0]
        value = {"data": summary.date, "eco": summary.eco, "brancas": summary.white, "evento": summary.event}[name]
        value = (value or "").strip()
        return (not value.strip("?.- "), value.casefold())
    return key


def _without_duplicates(entries):
    """Uma copia de cada partida (jogadores e lances iguais): a de texto maior, que e a mais comentada."""
    best = {}
    for entry in entries:
        summary, source, moves = entry
        key = (summary.white.casefold(), summary.black.casefold(), moves) if moves else source
        if key not in best or len(source) > len(best[key][1]):
            best[key] = entry  # troca o valor sem mudar a ordem
    return list(best.values())


def choose_games(texts, games=None, search="", sort="", unique=False):
    """(texto do PGN novo, resumos das partidas). A numeracao segue de um texto para o outro."""
    entries = []
    for text in texts:
        for game, source in converter.iter_pgn_entries(text):
            moves = tuple(move.uci() for move in game.mainline_moves()) if unique else ()
            entries.append((converter.build_game_summary(game, len(entries) + 1), source, moves))
    if games:
        if max(games) > len(entries):
            raise ValueError(f"partida {max(games)} não encontrada (há {len(entries)})")
        entries = [entries[number - 1] for number in games]
    if search:
        found = {summary.index for summary in games_filter.filter_games([entry[0] for entry in entries], search)}
        entries = [entry for entry in entries if entry[0].index in found]
    if unique:
        entries = _without_duplicates(entries)
    if sort:
        entries.sort(key=_sort_key(sort))
    if not entries:
        raise ValueError("nenhuma partida escolhida")
    return "\n\n".join(source for _summary, source, _moves in entries) + "\n", [entry[0] for entry in entries]
