# -*- coding: utf-8 -*-
"""Migracao F3.3: GameRenderer (modelo) == GameHtmlBuilder (arvore do python-chess).

Teste temporario: sai junto com o GameHtmlBuilder (F3.5). Depois disso, o
golden e as propriedades continuam guardando a mesma saida.
"""
import glob
import os
import tempfile
import unittest

from hypothesis import given

import PGN_para_Livro_PERFEITO8 as app
import pgn_parsing
from domain import ParsedGame
from test_propriedades import PROPERTY_SETTINGS, games

CORPUS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corpus")


def old_and_new(text, style="classic"):
    reference = list(app.iter_pgn_games(text))
    book = pgn_parsing.parse_book(text)
    pairs = []
    with tempfile.TemporaryDirectory() as directory:
        for game, entry in zip(reference, book.entries):
            if not isinstance(entry.game, ParsedGame):
                continue
            old = app.GameHtmlBuilder(diagram_style=style)
            old_html = old.process_game(game, entry.index, output_dir=directory)
            new = app.GameRenderer(diagram_style=style).render(entry.game, entry.index, output_dir=directory)
            pairs.append(((old_html, old.exercise_parts, old.warnings, len(old.diagram_assets)),
                          (new.html, new.exercise_parts, new.warnings, len(new.diagram_assets))))
    return pairs


class RendererMigrationTests(unittest.TestCase):
    maxDiff = None

    def test_corpus_renders_identically(self):
        for path in sorted(glob.glob(os.path.join(CORPUS, "*.pgn"))):
            text, _ = app.read_pgn_file(path)
            for style in ("classic", "merida"):
                with self.subTest(arquivo=os.path.basename(path), estilo=style):
                    for old, new in old_and_new(text, style):
                        self.assertEqual(new, old)

    @PROPERTY_SETTINGS
    @given(games())
    def test_random_games_render_identically(self, game):
        for old, new in old_and_new(str(game)):
            self.assertEqual(new, old)


if __name__ == "__main__":
    unittest.main()
