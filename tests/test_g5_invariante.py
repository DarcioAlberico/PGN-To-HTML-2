# -*- coding: utf-8 -*-
"""Invariante do G5 (5.1, R5-06): o texto das partidas nao muda.

O G5 muda a marcacao do livro (folha de rosto, titulos, variaveis dos temas,
descricao dos diagramas) e atualiza os golden de HTML no mesmo commit. Um diff
grande de marcacao esconderia uma mudanca de conteudo; por isso o texto de
lances, comentarios, NAGs e exercicios de cada partida fica registrado a parte,
em tests/golden/<caso>.partidas.txt, e esse registro NAO e regenerado pelo
ATUALIZAR_GOLDEN. So se cria (caso novo no corpus) com CRIAR_TEXTO_PARTIDAS=1.
"""
import os
import tempfile
import unittest

from game_text import game_text
from test_golden import GOLDEN_DIR, MERIDA_CASES, convert_case, corpus_names, render_html_golden

CREATE = bool(os.environ.get("CRIAR_TEXTO_PARTIDAS"))


class GameTextInvariantTests(unittest.TestCase):
    maxDiff = None

    def check(self, name, html_text):
        path = os.path.join(GOLDEN_DIR, name + ".partidas.txt")
        actual = game_text(html_text)
        if CREATE and not os.path.isfile(path):
            with open(path, "w", encoding="utf-8", newline="\n") as file_obj:
                file_obj.write(actual)
            return
        self.assertTrue(os.path.isfile(path), f"registro ausente: {path} (caso novo: CRIAR_TEXTO_PARTIDAS=1)")
        with open(path, encoding="utf-8") as file_obj:
            self.assertEqual(actual, file_obj.read(), f"o texto das partidas mudou: {name}")

    def test_game_text_is_the_same_in_every_case(self):
        for name in corpus_names():
            with self.subTest(caso=name), tempfile.TemporaryDirectory() as directory:
                result, warning = convert_case(name, directory)
                self.check(name, render_html_golden(result, warning))

    def test_merida_style_has_the_same_game_text(self):
        for name in sorted(MERIDA_CASES):
            with self.subTest(caso=name), tempfile.TemporaryDirectory() as directory:
                result, warning = convert_case(name, directory, style="merida")
                self.check(name, render_html_golden(result, warning))

    def test_every_case_has_game_text(self):
        for name in corpus_names():
            with self.subTest(caso=name), open(os.path.join(GOLDEN_DIR, name + ".partidas.txt"),
                                                encoding="utf-8") as file_obj:
                self.assertIn("|", file_obj.read())


class GameTextExtractorTests(unittest.TestCase):
    def test_extracts_moves_comments_and_nags_by_game(self):
        html_text = ('<section id="game-1" class="game"><div class="headers"><div>Ana - Bia</div></div>'
                     '<p class="mainline">1. e4 <span class="cmt">Abre.</span> 1... e5 2. '
                     '<span class="fig">N</span>f3!? <img src="x.png" alt="d"> </p>'
                     '<figure class="diagram"><figcaption>Brancas jogam</figcaption></figure></section>')
        self.assertEqual(game_text(html_text), "game-1 | mainline | 1. e4 Abre. 1... e5 2. Nf3!?\n")

    def test_header_and_diagram_markup_do_not_count(self):
        before = '<section id="game-1"><div class="headers"><div>Ana</div></div><p class="mainline">1. e4</p></section>'
        after = ('<section id="game-1"><header class="headers game-header"><h2 class="game-title">Ana</h2>'
                 '</header><p class="mainline">1.  e4</p></section>')
        self.assertEqual(game_text(before), game_text(after))


if __name__ == "__main__":
    unittest.main()
