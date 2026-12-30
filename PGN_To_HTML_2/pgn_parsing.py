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
    from . import plain_text
    from .domain import Book, BookEntry, GameHeaders, InvalidGame, MoveItem, ParsedGame
except ImportError:
    import plain_text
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
# evp: grafico de avaliacao da partida (ChessBase); c_...: setas e casas do Chess.com.
ENGINE_COMMAND_PATTERN = re.compile(
    r"\[%\s*(?:clk|emt|eval|evp|csl|cal|mdl|timestamp|c_[a-z]+)\b[^\]]*\]", re.IGNORECASE)
# Pergunta de treino do ChessBase: [%tqu "En","Pergunta?","dica","...","e2e4","",10]. O leitor quer a
# pergunta; dicas, lances e pontos sao do programa. O idioma, duas letras, nem sempre vem.
TRAINING_PATTERN = re.compile(r"\[%\s*tqu\b(?P<fields>[^\]]*)\]", re.IGNORECASE)
_TRAINING_QUESTION = re.compile(r'\s*(?:"[A-Za-z]{2}"\s*,\s*)?"(?P<question>[^"]*)"')
# Figurinos que o ChessBase grava como caracteres de uso privado (U+E024 a U+E028): sem a fonte dele,
# um quadrado vazio. So antes de uma casa: outros programas dao outro uso aos mesmos codigos.
_CHESSBASE_PIECE = re.compile("[\ue024-\ue028](?=[a-hx1-8])")
# Quebra de paragrafo dentro de um comentario: linha em branco ou " --- ", como sai de alguns conversores.
_PARAGRAPH_BREAK = re.compile(r"[^\S\n]*\n[^\S\n]*\n\s*|(?:^|\s+)-{3,}(?:\s+|$)")
PARAGRAPH = "\u2029"


def comment_requests_diagram(comment):
    return bool(comment and DIAGRAM_COMMENT_PATTERN.search(comment))


def comment_requests_flip(comment):
    """[%diag flip] ou [%diagram flip]: o diagrama desse lance sai com as pretas embaixo."""
    return bool(comment and DIAGRAM_FLIP_PATTERN.search(comment))


_LOOSE_START = re.compile(r"\A(?:[\s,;:]|-(?![+]))+")
_LOOSE_END = re.compile(r"(?:[\s,;:]|(?<![+])-)+\Z")


def _strip_marker(pattern, comment):
    comment = comment or ""
    if not pattern.search(comment):
        # Sem marcador, o texto e do anotador: nada de cortar pontuacao.
        return comment.strip()
    cleaned = pattern.sub("", comment)
    cleaned = re.sub(r"\s{2,}", _one_space, cleaned)
    if all(match.group(0).startswith("[") for match in pattern.finditer(comment)):
        return cleaned.strip()  # comando de programa: a pontuacao em volta e do texto
    # "#diagram - legenda" e "texto: #diagram" perdem a pontuacao que sobra, mas nao o "+-" da avaliacao.
    return _LOOSE_END.sub("", _LOOSE_START.sub("", cleaned))


def strip_diagram_marker(comment):
    return _strip_marker(DIAGRAM_COMMENT_PATTERN, comment)


def parse_exercise_marker(comment):
    match = EXERCISE_COMMENT_PATTERN.search(strip_engine_commands(comment))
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
    """Texto do comentario sem os dados para maquina; PARAGRAPH separa os paragrafos."""
    cleaned = TRAINING_PATTERN.sub(_training_question, ENGINE_COMMAND_PATTERN.sub("", comment or ""))
    cleaned = _CHESSBASE_PIECE.sub(lambda match: "KQRBN"[ord(match[0]) - 0xE024], cleaned)
    cleaned = _PARAGRAPH_BREAK.sub(PARAGRAPH, cleaned)
    return re.sub(r"\s{2,}", _one_space, cleaned).strip()


def _one_space(match):
    return PARAGRAPH if PARAGRAPH in match[0] else " "


def _training_question(match):
    question = _TRAINING_QUESTION.match(match["fields"])
    return f" {question['question']} " if question else " "


def paragraphs(comment):
    return [part.strip() for part in comment.split(PARAGRAPH) if part.strip()]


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


def is_empty_game(headers, has_content):
    """Entrada que nao conta como partida: sem lances nem comentario e so com as tags padrao vazias.

    Uma FEN (ou outra tag) ja e conteudo: partida so com posicao desenha o diagrama.
    A mesma regra vale no livro, na lista de partidas e na validacao, para a numeracao ser uma so.
    """
    return not has_content and dict(headers.items()) == DEFAULT_HEADERS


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


class TolerantGameBuilder(chess.pgn.GameBuilder):
    """O do python-chess quebra quando sobra um parentese depois de um lance ilegal; _BookVisitor tambem tolera."""

    def begin_variation(self):
        self.variation_stack.append(self.variation_stack[-1].parent or self.variation_stack[0])
        self.in_variation = False

    def end_variation(self):
        if len(self.variation_stack) > 1:
            self.variation_stack.pop()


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
        self.stack.append(self.stack[-1].parent or self.root)
        self.in_variation = False

    def end_variation(self):
        if len(self.stack) > 1:  # depois de um lance ilegal, o leitor fecha variante que nao abriu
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
        if self.pending_starting_comment:
            # Comentario guardado para um proximo lance que nao veio: e do ultimo lance.
            last = _mainline_nodes(self.root)[-1]
            last.comment = _join(last.comment, self.pending_starting_comment)
            self.pending_starting_comment = ""
        return self

    def is_empty(self):
        return is_empty_game(self.headers, bool(self.root.comment or self.root.children))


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


def _has_marker(comment):
    return bool(comment) and (comment_requests_diagram(comment) or comment_requests_exercise(comment))


def _ignored_markers(root):
    """Pedidos de diagrama ou exercicio fora da linha principal, ou antes de um lance."""
    placed = {id(root), *(id(node) for node in _mainline_nodes(root))}
    count, pending = 0, [root]
    while pending:
        node = pending.pop()
        pending.extend(node.children)
        count += _has_marker(node.starting_comment) + (id(node) not in placed and _has_marker(node.comment))
    return count


def _mainline_fens(visitor):
    """FEN depois dos lances da linha principal que pedem diagrama ou exercício.

    Só refaz a linha principal (uma vez) quando algum comentário pede posição.
    Partida com FEN inválida já virou InvalidGame, então initial_board existe.
    """
    nodes = _mainline_nodes(visitor.root)
    needs = {id(node) for node in nodes if _has_marker(node.comment)}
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
    errors = [str(error) for error in visitor.errors] + misread_errors(source)
    if errors:
        return InvalidGame(headers=headers, source=source, errors=tuple(errors))
    first = visitor.root.children[0] if visitor.root.children else None
    intro = visitor.root.comment
    return ParsedGame(
        headers=headers,
        intro_comment=clean_control_markers(intro),
        moves=_freeze_line(first, _mainline_fens(visitor)) if first else (),
        initial_fen=visitor.initial_board.fen() if _has_marker(intro) else "",
        wants_initial_diagram=comment_requests_diagram(intro),
        initial_diagram_flipped=comment_requests_flip(intro),
        initial_exercise_question=parse_exercise_marker(intro),
        ignored_markers=_ignored_markers(visitor.root),
    )


# ---------------------------------------------------------------- leitura enganada

# O python-chess pula em silencio o que nao reconhece. "2. Cf3" (cavalo em portugues) vira
# "2. f3", outra partida; uma chave sem fechar engole as partidas seguintes. Nos dois casos o
# livro mostra o texto original com o erro, em vez de lances que ninguem jogou.
_TAG = r'^[ \t]*\[[A-Za-z0-9][\w+#=:-]*\s+".*$'
_HEADERS = re.compile(rf"(?:{_TAG}\s*)+", re.MULTILINE)
_NOT_MOVES = re.compile(rf"{_TAG}|^[ \t]*%.*$|\{{[^}}]*(?:\}}|\Z)|;.*$", re.MULTILINE)
_RESULT = re.compile(r"(?<!\S)(?:1-0|0-1|1/2-1/2|\*)(?!\S)")
_FOREIGN_PIECE = re.compile(r"(?<![^\s.()])[ACDEFGHIJLMSTUVWXYZ][a-h]?[1-8]?[x:]?[a-h][1-8](?![0-9A-Za-z])")
# Um cabecalho dentro do comentario: [Event] seguida de outra tag ou de linha em branco.
_SWALLOWED_GAME = re.compile(r'\{[^}]*^[ \t]*\[Event\s+".*\n[ \t]*(?:\[|$)', re.MULTILINE)


def misread_errors(source):
    """Trechos que o leitor aceitaria com outro sentido, sem acusar erro."""
    errors = []
    movetext = _HEADERS.sub("", source, count=1)
    if _SWALLOWED_GAME.search(movetext):
        errors.append("chave { sem fechar: o comentário engoliu a partida seguinte")
    foreign = _FOREIGN_PIECE.search(_RESULT.split(_NOT_MOVES.sub(" ", movetext), maxsplit=1)[0])
    if foreign:
        errors.append(f"letra de peça que não é do PGN em {foreign.group(0)} (use K, Q, R, B e N)")
    return errors


# ---------------------------------------------------------------- livro

def clean_pgn_text(pgn_text):
    """Texto do PGN sem BOM nem caracteres de controle, que nao existem em HTML, EPUB e DOCX."""
    return plain_text.clean(pgn_text).lstrip("\ufeff")


class LineCounter:
    """Linha (a partir de 1) de posicoes crescentes do texto, sem recontar desde o inicio."""

    def __init__(self, text):
        self.text, self.position, self.line = text, 0, 1

    def line_at(self, position):
        self.line += self.text.count("\n", self.position, position)
        self.position = position
        return self.line


def first_text_position(text, start, end):
    raw = text[start:end]
    return start + len(raw) - len(raw.lstrip())


_HAS_WORD = re.compile(r"[^\W\d_]")


def parse_book(pgn_text):
    """Lê todas as partidas do texto.

    A numeração é a mesma de iter_pgn_games: entradas "vazias" (só tags padrão,
    sem lances nem comentário) não contam. Se uma delas tiver texto, é texto
    fora de partida e vai para stray_texts, para o usuário ser avisado.
    """
    text = clean_pgn_text(pgn_text)
    handle = io.StringIO(text)
    lines = LineCounter(text)
    entries = []
    stray_texts = []
    while True:
        start = handle.tell()
        visitor = chess.pgn.read_game(handle, Visitor=_BookVisitor)
        if visitor is None:
            break
        raw = text[start:handle.tell()]
        source = raw.strip()
        if visitor.is_empty():
            if _HAS_WORD.search(source):
                stray_texts.append(source)
            continue
        line = lines.line_at(first_text_position(text, start, handle.tell()))
        entries.append(BookEntry(index=len(entries) + 1, game=_freeze_game(visitor, source), source=source, line=line))
    return Book(entries=tuple(entries), stray_texts=tuple(stray_texts))
