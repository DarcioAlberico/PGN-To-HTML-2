# -*- coding: utf-8 -*-
"""Tabuleiro invertido (pretas embaixo): [%diag flip] num diagrama e a opcao do livro "Lado do
tabuleiro: do lado de quem joga" (--flip). ADR 0007, revista em 2026-12-04."""
import hashlib
import os
import re
import tempfile
import unittest
import zipfile

import chess_diagrams
import converter
import pgn_parsing
import PGN_para_Livro_PERFEITO8 as app

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
GAME = '[Event "F"]\n\n1. e4 {[%diag flip] invertido} e5 {#diagram} 2. Nf3 {#diagram} *'
BLACK_TO_MOVE_SETUP = '[Event "S"]\n[SetUp "1"]\n[FEN "8/8/8/4k3/8/8/4P3/4K3 b - - 0 1"]\n\n1... Kd5 *'


def flips(html):
    """Uma entrada por diagrama, na ordem: True se tem data-flipped."""
    return ["data-flipped" in tag for tag in re.findall(r"<(?:img|pre)[^>]*data-fen=[^>]*>", html)]


class MarcadorTests(unittest.TestCase):
    def test_flip_no_marcador_de_diagrama(self):
        for comment in ("[%diag flip]", "[%diagram flip]", "[%DIAG FLIP]", "antes [%diag  flip ] depois"):
            with self.subTest(comentario=comment):
                self.assertTrue(pgn_parsing.comment_requests_diagram(comment))
                self.assertTrue(pgn_parsing.comment_requests_flip(comment))

    def test_sem_flip_nao_inverte(self):
        for comment in ("[%diag]", "#diagram", "[#]", "[%diagram]", "o flip do adversario", "[%clk flip]",
                        "[%diag flipped]", "", None):
            with self.subTest(comentario=comment):
                self.assertFalse(pgn_parsing.comment_requests_flip(comment))

    def test_marcador_sai_do_texto(self):
        result = converter.convert_pgn(GAME, output_dir=tempfile.mkdtemp())
        self.assertNotIn("flip", re.sub(r'data-flipped="true"', "", result.blocks[0]))
        self.assertIn("invertido", result.blocks[0])


class RegraTests(unittest.TestCase):
    def test_quando_inverte(self):
        flipped = chess_diagrams.diagram_flipped
        self.assertFalse(flipped(AFTER_E4))  # padrao: brancas embaixo
        self.assertTrue(flipped(AFTER_E4, "side_to_move"))  # pretas jogam
        self.assertFalse(flipped(START, "side_to_move"))  # brancas jogam
        self.assertTrue(flipped(START, "white", marker=True))  # o marcador vale sempre
        self.assertTrue(flipped(START, "side_to_move", marker=True))
        self.assertFalse(flipped("8/8/8/8/8/8/8/8", "side_to_move"))  # FEN sem quem joga

    def test_orientacao_desconhecida_e_recusada(self):
        with self.assertRaises(ValueError):
            converter.convert_pgn(GAME, output_dir=tempfile.mkdtemp(), diagram_side="pretas")


class DesenhoTests(unittest.TestCase):
    def test_texto_em_fonte_gira_180_graus(self):
        normal = chess_diagrams.build_merida_diagram_text(AFTER_E4).splitlines()
        flipped = chess_diagrams.build_merida_diagram_text(AFTER_E4, flipped=True).splitlines()
        self.assertEqual((normal[0], normal[-1]), (flipped[0], flipped[-1]))  # moldura igual
        # Sem pedir, brancas embaixo (de a1 a h1), nas duas funcoes.
        self.assertEqual(normal[8], "$RnBqKbNr%")
        self.assertEqual(chess_diagrams.build_font_diagram_text(AFTER_E4, "fonte").splitlines(), normal)
        self.assertEqual(flipped[1], "$rNbKqBnR%")  # brancas em cima, de h1 a a1
        self.assertEqual(flipped[8], "$TmVlWvMt%")  # pretas embaixo, de h8 a a8 (rei na coluna e)
        self.assertEqual(flipped[4], "$+ +p+ + %")  # peao de e4 na 4a fileira de cima, 4a coluna
        # Cor das casas: girar 180 graus nao troca (a1 e h8 sao escuras).
        empty = "8/8/8/8/8/8/8/8 w - - 0 1"
        self.assertEqual(chess_diagrams.build_merida_diagram_text(empty, True),
                         chess_diagrams.build_merida_diagram_text(empty))

    def test_svg_invertido_e_cache_separado(self):
        key = chess_diagrams.diagram_cache_key
        # A chave do diagrama normal continua a de sempre: o cache antigo vale.
        old = hashlib.sha1(f"{AFTER_E4}|classic|360".encode("utf-8")).hexdigest()[:12]
        self.assertEqual(key(AFTER_E4, "classic", 360), old)
        self.assertNotEqual(key(AFTER_E4, "classic", 360, flipped=True), old)
        with tempfile.TemporaryDirectory() as directory:
            normal = chess_diagrams.generate_svg(AFTER_E4, os.path.join(directory, "n.svg"))
            flipped = chess_diagrams.generate_svg(AFTER_E4, os.path.join(directory, "f.svg"), flipped=True)
        # Rei branco (e1): embaixo e na coluna e no normal; em cima e na 4a coluna (e) no invertido.
        king = r'white-king" transform="translate\((\d+), (\d+)\)'
        self.assertEqual(re.search(king, normal).groups(), ("195", "330"))
        self.assertEqual(re.search(king, flipped).groups(), ("150", "15"))

    def test_texto_alternativo_avisa(self):
        label = chess_diagrams.diagram_label(AFTER_E4, "Pretas jogam", "1. e4", flipped=True)
        self.assertTrue(label.endswith("Tabuleiro com as pretas embaixo."))
        self.assertNotIn("embaixo", chess_diagrams.diagram_label(AFTER_E4, "Pretas jogam", "1. e4"))
        self.assertIn("Tabuleiro com as pretas embaixo.",
                      chess_diagrams.diagram_long_label(AFTER_E4, "Pretas jogam", "1. e4", flipped=True))


class LivroTests(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.dir = self._folder.name

    def tearDown(self):
        self._folder.cleanup()

    def test_marcador_e_opcao_nos_dois_estilos(self):
        for style in ("classic", "fonte"):
            with self.subTest(estilo=style):
                white = converter.convert_pgn(GAME, output_dir=self.dir, diagram_style=style)
                side = converter.convert_pgn(GAME, output_dir=self.dir, diagram_style=style, diagram_side="side_to_move")
                self.assertEqual(flips(white.blocks[0]), [True, False, False])
                self.assertEqual(flips(side.blocks[0]), [True, False, True])  # depois de 2. Nf3, pretas jogam
                self.assertEqual(side.diagram_side, "side_to_move")

    def test_diagrama_inicial_e_exercicio_seguem_a_opcao(self):
        result = converter.convert_pgn(BLACK_TO_MOVE_SETUP, output_dir=self.dir, diagram_side="side_to_move")
        self.assertEqual(flips(result.blocks[0]), [True])
        exercise = '[Event "X"]\n\n1. e4 {[%exercise "Como as pretas respondem?"]} e5 *'
        result = converter.convert_pgn(exercise, output_dir=self.dir, diagram_side="side_to_move",
                                       exercise_mode="exercises")
        self.assertTrue(all(flips(block) == [True] for block in result.blocks), result.blocks)

    def test_docx_avisa_nas_duas_formas(self):
        for style in ("classic", "fonte"):
            with self.subTest(estilo=style):
                result = converter.convert_pgn(GAME, output_dir=self.dir, diagram_style=style)
                path = os.path.join(self.dir, f"{style}.docx")
                app.write_docx_file(path, result)
                with zipfile.ZipFile(path) as package:
                    document = package.read("word/document.xml").decode("utf-8")
                self.assertEqual(document.count("Tabuleiro com as pretas embaixo."), 1 if style == "classic" else 2)

    def test_linha_de_comando(self):
        import cli

        pgn = os.path.join(self.dir, "p.pgn")
        with open(pgn, "w", encoding="utf-8") as out:
            out.write(GAME)
        for extra, expected in (([], [True, False, False]), (["--flip"], [True, False, True])):
            with self.subTest(opcoes=extra):
                html = os.path.join(self.dir, "livro.html")
                self.assertEqual(cli.main([pgn, "-o", html, "--no-timestamp", *extra]), 0)
                with open(html, encoding="utf-8") as source:
                    self.assertEqual(flips(source.read()), expected)


try:
    import pgn_qt_window
except ImportError:
    pgn_qt_window = None


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class JanelaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import conftest

        cls.conftest = conftest
        cls.app = conftest.shared_window()

    def setUp(self):
        self.conftest.reset_window(self.app)

    def test_opcao_no_painel(self):
        app = self.app
        combo = app.diagram_side_combo
        self.assertEqual([combo.itemText(i) for i in range(combo.count())], ["Brancas embaixo", "Do lado de quem joga"])
        self.assertEqual(app.get_selected_diagram_side(), "white")
        combo.setCurrentIndex(combo.findData("side_to_move"))
        self.assertEqual(app._conversion_options()["diagram_side"], "side_to_move")
        self.assertIn("Vale na próxima geração.", combo.toolTip())
        app.flush_user_settings()
        import settings_schema

        self.assertEqual(settings_schema.load(app.load_user_settings())["diagram_side"], "side_to_move")
        self.conftest.reset_window(app)
        self.assertEqual(app.get_selected_diagram_side(), "white")
        app.apply_user_settings(settings_schema.load({"version": 2, "diagram_side": "side_to_move"}))
        self.assertEqual(app.get_selected_diagram_side(), "side_to_move")

    def test_rotulo_com_mnemonico_proprio(self):
        from PySide6.QtWidgets import QLabel

        label = next(w for w in self.app.book_panel.findChildren(QLabel) if w.buddy() is self.app.diagram_side_combo)
        self.assertEqual(label.text(), "Lado do ta&buleiro")
