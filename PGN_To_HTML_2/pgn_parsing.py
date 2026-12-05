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

# [%diag] (com argumentos, como "flip") e sinonimo de #diagram: decisao 3 da spec, ADR 0007.
# O argumento flip inverte o tabuleiro desse diagrama (pretas embaixo); os outros sao ignorados.
DIAGRAM_COMMENT_PATTERN = re.compile(r"(?:#diagram\b|\[%\s*diag(?:ram)?\b[^\]]*\]|\[#\])", re.IGNORECASE)
DIAGRAM_FLIP_PATTERN = re.compile(r"\[%\s*diag(?:ram)?\b[^\]]*\bflip\b[^\]]*\]", re.IGNORECASE)
EXERCISE_COMMENT_PATTERN = re.compile(
    r"(?:#exercise\b(?P<hash_text>.*)|\[%\s*exercise(?:\s+\"(?P<bracket_quoted>[^\"]*)\"|\s+(?P<bracket_text>[^\]]*))?\])",
    re.IGNORECASE | re.DOTALL,
)
# Comandos que programas de xadrez gravam dentro do comentário. São dados para
# máquina, não texto para o leitor.
ENGINE_COMMAND_PATTERN = re.compile(r"\[%\s*(?:clk|emt|eval|csl|cal|mdl)\b[^\]]*\]", re.IGNORECASE)


def comment_requests_diagram(comment):
    return bool(comment and DIAGRAM_COMMENT_PATTERN.search(comment))


def comment_requests_flip(comment):
    """[%diag flip] ou [%diagram flip]: o diagrama desse lance sai com as pretas embaixo."""
    return bool(comment and DIAGRAM_FLIP_PATTERN.search(comment))


def _strip_marker(pattern, comment):
    comment = comment or ""
    if not pattern.search(comment):
        # Sem marcador, o texto e do anotador: nada de cortar pontuacao.
        return comment.strip()
    cleaned = pattern.sub("", comment)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned.strip(" \t\r\n,;:-")


def strip_diagram_marker(comment):
    return _strip_marker(DIAGRAM_COMMENT_PATTERN, comment)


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
    return _strip_marker(EXERCISE_COMMENT_PATTERN, comment)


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
        # san, move_number, white e ply sao preenchidos em visit_move; a raiz
        # nao tem lance e nunca os le.
        self.nags = set()
        self.comment = ""
        self.starting_comment = ""


# board.san() empurra o lance, procura xeque e mate e desfaz; o leitor do
# python-chess empurra o mesmo lance logo depois. Para nao fazer o trabalho
# duas vezes, calculamos o SAN sem sufixo antes do lance e o sufixo depois,
# com o tabuleiro que o leitor ja atualizou (mesma regra de
# Board._algebraic_and_push). Se a API privada sumir, usa board.san().
_SAN_WITHOUT_SUFFIX = getattr(chess.Board, "_algebraic_without_suffix", None)


def _san_suffix(board_after, move):
    if not move:
        return ""
    is_check = board_after.is_check()
    if (is_check and board_after.is_checkmate()) or board_after.is_variant_loss() or board_after.is_variant_win():
        return "#"
    return "+" if is_check else ""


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
        self.awaiting_suffix = None

    def begin_headers(self):
        return self.headers

    def visit_header(self, tagname, tagvalue):
        self.headers[tagname] = tagvalue

    def visit_board(self, board):
        if self.initial_board is None:
            self.initial_board = board.copy()  # posicao inicial: pilha vazia
        node, self.awaiting_suffix = self.awaiting_suffix, None
        if node is not None:
            node.san += _san_suffix(board, node.move)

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
        if _SAN_WITHOUT_SUFFIX is None:
            node.san = board.san(move)
        else:
            # O sufixo (+/#) vem em visit_board, depois do push do proprio leitor.
            node.san = _SAN_WITHOUT_SUFFIX(board, move)
            self.awaiting_suffix = node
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
        # A maioria dos lances nao tem comentario: sem texto, nada de regex.
        items.append(
            MoveItem(
                san=node.san,
                move_number=node.move_number,
                white=node.white,
                ply=node.ply,
                nags=tuple(sorted(node.nags)),
                starting_comment=clean_control_markers(node.starting_comment) if node.starting_comment else "",
                raw_comment=raw,
                comment=clean_control_markers(raw) if raw else "",
                wants_diagram=bool(raw) and comment_requests_diagram(raw),
                diagram_flipped=bool(raw) and comment_requests_flip(raw),
                exercise_question=parse_exercise_marker(raw) if raw else None,
                fen_after=fens.get(id(node)),
                variations=tuple(_freeze_line(alt) for alt in _alternatives(node)),
            )
        )
        node = node.children[0] if node.children else None
    return tuple(items)


def _mainline_nodes(root):
    nodes = []
    node = root.children[0] if root.children else None
    while node is not None:
        nodes.append(node)
        node = node.children[0] if node.children else None
    return nodes


def _needs_position(node):
    comment = node.comment
    return bool(comment) and (comment_requests_diagram(comment) or parse_exercise_marker(comment) is not None)


def _mainline_fens(visitor):
    """FEN depois dos lances da linha principal que pedem diagrama ou exercício.

    Só refaz a linha principal (uma vez) quando algum comentário pede posição.
    Partida com FEN inválida já virou InvalidGame, então initial_board existe.
    """
    nodes = _mainline_nodes(visitor.root)
    needs = {id(node) for node in nodes if _needs_position(node)}
    if not needs:
        return {}
    board = visitor.initial_board.copy()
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
        raw = text[start:handle.tell()]
        source = raw.strip()
        if visitor.is_empty_default_game():
            if _HAS_WORD.search(source):
                stray_texts.append(source)
            continue
        line = text.count("\n", 0, start + len(raw) - len(raw.lstrip())) + 1
        entries.append(BookEntry(index=len(entries) + 1, game=_freeze_game(visitor, source), source=source, line=line))
    return Book(entries=tuple(entries), stray_texts=tuple(stray_texts))
