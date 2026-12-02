# -*- coding: utf-8 -*-
"""Propriedades do conversor (F2.3, invariantes 1, 2 e 4 da spec).

Partidas aleatorias com lances legais, variantes aninhadas, comentarios e
NAGs. O texto visivel do HTML deve conter:
1. todos os lances, na ordem em que o PGN os escreve;
2. todos os comentarios, na mesma ordem;
4. nenhum HTML vindo de comentario.

derandomize=True deixa a execucao reproduzivel, o que o mutator exige.
"""
import html as html_module
import os
import re
import unittest

import chess
import chess.pgn
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

import PGN_para_Livro_PERFEITO8 as app
from conftest import SCRATCH_DIR
from figurines import UNICODE_FIGURINES, strip_figurine_tags

SAN_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:O-O-O|O-O|[KQRBN][a-h]?[1-8]?x?[a-h][1-8]|[a-h](?:x[a-h])?[1-8](?:=[QRBN])?)(?![A-Za-z0-9])"
)
WORDS = ["bom", "plano", "ideia", "ataque", "defesa", "centro", "<b>negrito</b>", "a & b", '"aspas"']
# $146 vira "N" colado ao lance ("e4N") e confundiria o extrator de SAN do teste.
NAGS = [1, 2, 3, 4, 5, 6, 7, 10, 13, 14, 15, 16, 17, 18, 19, 22, 36, 40, 44, 132, 138, 140, 141, 142, 250]
# PGN_PROP_EXEMPLOS reduz os exemplos em execucoes repetidas (ex.: mutator).
PROPERTY_SETTINGS = settings(
    max_examples=int(os.environ.get("PGN_PROP_EXEMPLOS", "150")),
    deadline=None,
    derandomize=True,
    database=None,
    suppress_health_check=[HealthCheck.too_slow],
)


def _comment(rng):
    return " ".join(rng.choice(WORDS) for _ in range(rng.randint(1, 3)))


def _annotate(rng, node):
    if rng.random() < 0.25:
        node.comment = _comment(rng)
    if rng.random() < 0.2:
        node.nags.add(rng.choice(NAGS))


def _grow(rng, node, board, plies, depth):
    """Estende `node` com ate `plies` lances; pode abrir alternativas (variantes)."""
    for _ in range(plies):
        moves = list(board.legal_moves)
        if not moves:
            return
        move = rng.choice(moves)
        child = node.add_variation(move)
        _annotate(rng, child)
        others = [m for m in moves if m != move]
        if depth < 2 and others and rng.random() < 0.2:
            alt_move = rng.choice(others)
            alt = node.add_variation(alt_move)
            if rng.random() < 0.3:
                alt.starting_comment = _comment(rng)
            _annotate(rng, alt)
            alt_board = board.copy()
            alt_board.push(alt_move)
            _grow(rng, alt, alt_board, rng.randint(0, 5), depth + 1)
        board.push(move)
        node = child


@st.composite
def games(draw):
    rng = draw(st.randoms(use_true_random=False))
    game = chess.pgn.Game()
    if rng.random() < 0.3:
        game.comment = _comment(rng)
    _grow(rng, game, chess.Board(), rng.randint(1, 40), depth=0)
    return game


def visible_text(html_text):
    text = re.sub(r"<[^>]+>", " ", strip_figurine_tags(html_text))
    return re.sub(r"\s+", " ", html_module.unescape(text))


def exported(game, comments):
    exporter = chess.pgn.StringExporter(headers=False, variations=True, comments=comments)
    return game.accept(exporter)


def comments_in_pgn_order(game):
    return [c.strip() for c in re.findall(r"\{([^}]*)\}", exported(game, comments=True)) if c.strip()]


class FidelityProperties(unittest.TestCase):
    @PROPERTY_SETTINGS
    @given(games())
    def test_every_move_appears_in_pgn_order(self, game):
        expected = SAN_RE.findall(exported(game, comments=False))
        block = app.convert_pgn(str(game), output_dir=SCRATCH_DIR).blocks[0]
        self.assertEqual(SAN_RE.findall(visible_text(block)), expected)

    @PROPERTY_SETTINGS
    @given(games())
    def test_every_comment_appears_in_order(self, game):
        # Comentario que abre paragrafo ganha maiuscula: compara sem caixa.
        text = visible_text(app.convert_pgn(str(game), output_dir=SCRATCH_DIR).blocks[0]).casefold()
        position = 0
        for comment in comments_in_pgn_order(game):
            found = text.find(" ".join(comment.split()).casefold(), position)
            self.assertGreaterEqual(found, 0, f"comentario ausente ou fora de ordem: {comment!r}")
            position = found

    @unittest.skipUnless(app.HAS_DOCX, "python-docx indisponivel")
    @PROPERTY_SETTINGS
    @given(games())
    def test_docx_has_the_same_moves_as_html(self, game):
        # Invariante 5: os formatos saem do mesmo modelo e mostram os mesmos lances.
        import tempfile

        with tempfile.TemporaryDirectory() as directory:
            result = app.convert_pgn(str(game), output_dir=directory)
            path = os.path.join(directory, "livro.docx")
            app.write_docx_file(path, result, timestamp=False)
            docx_text = " ".join(p.text for p in app.Document(path).paragraphs)
        docx_text = docx_text.translate({ord(fig): letter for letter, fig in UNICODE_FIGURINES.items()})
        self.assertEqual(SAN_RE.findall(docx_text), SAN_RE.findall(visible_text(result.blocks[0])))

    @PROPERTY_SETTINGS
    @given(games())
    def test_comment_html_is_never_rendered_as_markup(self, game):
        block = app.convert_pgn(str(game), output_dir=SCRATCH_DIR).blocks[0]
        self.assertNotIn("<b>negrito", block)


if __name__ == "__main__":
    unittest.main()
