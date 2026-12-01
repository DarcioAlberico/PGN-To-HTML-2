# -*- coding: utf-8 -*-
"""Leitura do PGN para o modelo de domínio (domain.py), numa única passada.

Um visitor do python-chess monta o modelo enquanto o PGN é lido: o SAN de
cada lance é calculado com o tabuleiro que o próprio leitor já mantém. Não há
árvore intermediária nem segunda travessia; antes, GameNode.board() refazia
a partida desde o início a cada lance, o que custava O(n²).

As regras de posicionamento dos comentários são as do GameBuilder do
python-chess (1.11). Os testes de propriedade comparam os dois.
"""
import io
import re

import chess
import chess.pgn

try:
    from .domain import Book, BookEntry, GameHeaders, InvalidGame, MoveItem, ParsedGame
except ImportError:
    from domain import Book, BookEntry, GameHeaders, InvalidGame, MoveItem, ParsedGame


# ---------------------------------------------------------------- marcadores

DIAGRAM_COMMENT_PATTERN = re.compile(r"(?:#diagram\b|\[%\s*diagram\s*\]|\[#\])", re.IGNORECASE)
EXERCISE_COMMENT_PATTERN = re.compile(
    r"(?:#exercise\b(?P<hash_text>.*)|\[%\s*exercise(?:\s+\"(?P<bracket_quoted>[^\"]*)\"|\s+(?P<bracket_text>[^\]]*))?\])",
    re.IGNORECASE | re.DOTALL,
)
# Comandos que programas de xadrez gravam dentro do comentário. São dados para
# máquina, não texto para o leitor.
ENGINE_COMMAND_PATTERN = re.compile(r"\[%\s*(?:clk|emt|eval|csl|cal|mdl)\b[^\]]*\]", re.IGNORECASE)


def comment_requests_diagram(comment):
    return bool(comment and DIAGRAM_COMMENT_PATTERN.search(comment))


def strip_diagram_marker(comment):
    cleaned = DIAGRAM_COMMENT_PATTERN.sub("", comment or "")
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned.strip(" \t\r\n,;:-")


def parse_exercise_marker(comment):
    match = EXERCISE_COMMENT_PATTERN.search(comment or "")
    if not match:
        return None
    question = (
        match.group("hash_text")
        or match.group("bracket_quoted")
        or match.group("bracket_text")
        or ""
    )
    return re.sub(r"\s+", " ", question).strip(" \t\r\n,;:-\"")


def comment_requests_exercise(comment):
    return parse_exercise_marker(comment) is not None


def strip_exercise_marker(comment):
    cleaned = EXERCISE_COMMENT_PATTERN.sub("", comment or "")
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned.strip(" \t\r\n,;:-")


def strip_engine_commands(comment):
    cleaned = ENGINE_COMMAND_PATTERN.sub("", comment or "")
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def clean_control_markers(comment):
    return strip_exercise_marker(strip_diagram_marker(strip_engine_commands(comment)))


# ---------------------------------------------------------------- visitor

DEFAULT_HEADERS = {
    "Event": "?",
    "Site": "?",
    "Date": "????.??.??",
    "Round": "?",
    "White": "?",
    "Black": "?",
    "Result": "*",
}


class _Node:
    """Nó mutável durante a leitura; vira MoveItem no fim da partida."""

    __slots__ = ("parent", "children", "move", "san", "move_number", "white", "ply", "nags", "comment",
                 "starting_comment")

    def __init__(self, parent=None, move=None):
        self.parent = parent
        self.children = []
        self.move = move
        self.san = ""
        self.move_number = 0
        self.white = True
        self.ply = 0
        self.nags = set()
        self.comment = ""
        self.starting_comment = ""


def _join(first, second):
    return " ".join(part for part in (first, second) if part)


class _BookVisitor(chess.pgn.BaseVisitor):
    def begin_game(self):
        self.root = _Node()
        self.stack = [self.root]
        self.pending_starting_comment = ""
        self.in_variation = False
        self.headers = chess.pgn.Headers()
        self.errors = []
        self.initial_board = None

    def begin_headers(self):
        return self.headers

    def visit_header(self, tagname, tagvalue):
        self.headers[tagname] = tagvalue

    def visit_board(self, board):
        if self.initial_board is None:
            self.initial_board = board.copy(stack=False)

    def visit_nag(self, nag):
        self.stack[-1].nags.add(nag)

    def begin_variation(self):
        self.stack.append(self.stack[-1].parent)
        self.in_variation = False

    def end_variation(self):
        self.stack.pop()

    def visit_result(self, result):
        if self.headers.get("Result", "*") == "*":
            self.headers["Result"] = result

    def visit_comment(self, comment):
        top = self.stack[-1]
        if self.in_variation or (top.parent is None and not top.children):
            top.comment = _join(top.comment, comment)
        else:
            self.pending_starting_comment = _join(self.pending_starting_comment, comment)

    def visit_move(self, board, move):
        node = _Node(self.stack[-1], move)
        node.san = board.san(move)
        node.move_number = board.fullmove_number
        node.white = board.turn == chess.WHITE
        node.ply = board.ply() + 1
        node.starting_comment = self.pending_starting_comment
        self.pending_starting_comment = ""
        self.stack[-1].children.append(node)
        self.stack[-1] = node
        self.in_variation = True

    def handle_error(self, error):
        self.errors.append(error)

    def result(self):
        return self

    def is_empty_default_game(self):
        if self.root.comment or self.root.children:
            return False
        return all(self.headers.get(key) == value for key, value in DEFAULT_HEADERS.items())


# ---------------------------------------------------------------- congelamento

def _alternatives(node):
    """Variantes que substituem `node`: só existem se ele for a continuação principal."""
    siblings = node.parent.children
    return siblings[1:] if siblings[0] is node else ()


def _freeze_line(first, fens=None):
    fens = fens or {}
    items = []
    node = first
    while node is not None:
        raw = node.comment
        items.append(
            MoveItem(
                san=node.san,
                move_number=node.move_number,
                white=node.white,
                ply=node.ply,
                nags=tuple(sorted(node.nags)),
                starting_comment=clean_control_markers(node.starting_comment),
                raw_comment=raw,
                comment=clean_control_markers(raw),
                wants_diagram=comment_requests_diagram(raw),
                exercise_question=parse_exercise_marker(raw),
                fen_after=fens.get(id(node)),
                variations=tuple(_freeze_line(alt) for alt in _alternatives(node)),
            )
        )
        node = node.children[0] if node.children else None
    return tuple(items)


def _mainline_fens(visitor):
    """FEN depois dos lances da linha principal que pedem diagrama ou exercício.

    Só refaz a linha principal (uma vez) quando algum comentário pede posição.
    """
    nodes = []
    node = visitor.root.children[0] if visitor.root.children else None
    while node is not None:
        nodes.append(node)
        node = node.children[0] if node.children else None
    needs = {id(n) for n in nodes if comment_requests_diagram(n.comment) or parse_exercise_marker(n.comment) is not None}
    if not needs or visitor.initial_board is None:
        return {}
    board = visitor.initial_board.copy(stack=False)
    fens = {}
    for node in nodes:
        board.push(node.move)
        if id(node) in needs:
            fens[id(node)] = board.fen()
    return fens


def _freeze_game(visitor, source):
    headers = GameHeaders(tuple(visitor.headers.items()))
    if visitor.errors:
        return InvalidGame(headers=headers, source=source, errors=tuple(str(e) for e in visitor.errors))
    first = visitor.root.children[0] if visitor.root.children else None
    return ParsedGame(
        headers=headers,
        intro_comment=clean_control_markers(visitor.root.comment),
        moves=_freeze_line(first, _mainline_fens(visitor)) if first else (),
    )


# ---------------------------------------------------------------- livro

_HAS_WORD = re.compile(r"[^\W\d_]")


def parse_book(pgn_text):
    """Lê todas as partidas do texto.

    A numeração é a mesma de iter_pgn_games: entradas "vazias" (só tags padrão,
    sem lances nem comentário) não contam. Se uma delas tiver texto, é texto
    fora de partida e vai para stray_texts, para o usuário ser avisado.
    """
    text = (pgn_text or "").lstrip("﻿")
    handle = io.StringIO(text)
    entries = []
    stray_texts = []
    while True:
        start = handle.tell()
        visitor = chess.pgn.read_game(handle, Visitor=_BookVisitor)
        if visitor is None:
            break
        source = text[start:handle.tell()].strip()
        if visitor.is_empty_default_game():
            if _HAS_WORD.search(source):
                stray_texts.append(source)
            continue
        entries.append(BookEntry(index=len(entries) + 1, game=_freeze_game(visitor, source), source=source))
    return Book(entries=tuple(entries), stray_texts=tuple(stray_texts))
