# -*- coding: utf-8 -*-
"""F8: distribuição (fontes como recurso do pacote, leitura do nome das fontes)."""
import os
import sys
import tempfile
import unittest
from unittest import mock

import chess_diagrams

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def font_with_names(directory, filename, records):
    """Cópia da ChessMerida com a tabela name trocada por `records` [(nameID, texto)]."""
    from fontTools.ttLib import TTFont

    font = TTFont(chess_diagrams.get_merida_font_source_path())
    table = font["name"]
    table.names = []
    # Um idioma por registro: setName substitui registro com os mesmos IDs, e
    # ao gravar a tabela fica em ordem de idioma, a mesma ordem da lista.
    for language, (name_id, text) in enumerate(records, start=0x401):
        table.setName(text, name_id, 3, 1, language)
    path = os.path.join(directory, filename)
    font.save(path)
    return path


class FontFamilyTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = folder.name

    def test_family_is_the_first_family_record(self):
        # O primeiro registro 1 vale, mesmo quando é igual ao nome do arquivo.
        path = font_with_names(self.dir, "Abc.ttf", [(4, "Abc Completo"), (1, "Abc"), (1, "Outra")])
        self.assertEqual(chess_diagrams._read_font_family(path), "Abc")

    def test_blank_family_records_are_skipped(self):
        path = font_with_names(self.dir, "Abc.ttf", [(1, "   "), (1, "Xadrez Fino")])
        self.assertEqual(chess_diagrams._read_font_family(path), "Xadrez Fino")

    def test_font_without_family_record_uses_the_file_name(self):
        path = font_with_names(self.dir, "Sem Nome.ttf", [(4, "Nome Completo")])
        self.assertEqual(chess_diagrams._read_font_family(path), "Sem Nome")

    def test_unreadable_font_uses_the_file_name(self):
        path = os.path.join(self.dir, "Quebrada.ttf")
        with open(path, "wb") as out:
            out.write(b"isto nao e uma fonte")
        self.assertEqual(chess_diagrams._read_font_family(path), "Quebrada")

    def test_without_fonttools_the_file_name_is_used(self):
        with mock.patch.object(chess_diagrams, "TTFont", None):
            self.assertEqual(chess_diagrams._read_font_family("C:/x/ChessMerida.ttf"), "ChessMerida")

    def test_real_fonts_keep_their_families(self):
        families = {os.path.basename(spec["font_path"]): spec["font_family"]
                    for spec in chess_diagrams.get_diagram_font_specs()}
        self.assertEqual(families.get("ChessMerida.ttf"), "Chess Merida")
        self.assertEqual(families.get("ChessLeipzig.ttf"), "Chess Leipzig")


class PackagedFontTests(unittest.TestCase):
    """RNF-06: as fontes vêm do próprio pacote, achadas com importlib.resources."""

    def test_fonts_are_package_resources(self):
        package_fonts = os.path.join(os.path.dirname(os.path.abspath(chess_diagrams.__file__)), "Fonts")
        self.assertEqual(list(chess_diagrams._iter_font_search_dirs()), [package_fonts])
        self.assertEqual(os.path.dirname(chess_diagrams.get_merida_font_source_path()), package_fonts)


@unittest.skipUnless(os.environ.get("PGN_TESTES_LENTOS"), "defina PGN_TESTES_LENTOS=1 para rodar")
class InstalledPackageTests(unittest.TestCase):
    """Wheel instalado numa venv fora do repositório, comandos rodando de outra pasta.

    A venv usa os pacotes já instalados no Python (--system-site-packages) para
    não baixar PySide6 de novo; o próprio programa entra só pelo wheel.
    """

    @classmethod
    def setUpClass(cls):
        import subprocess

        cls._folder = tempfile.TemporaryDirectory()
        root = cls._folder.name
        run = lambda *args: subprocess.run(args, check=True, capture_output=True, text=True, timeout=600)  # noqa: E731
        run(sys.executable, "-m", "pip", "wheel", REPO_DIR, "--no-deps", "--no-build-isolation", "-w", root)
        wheel = next(os.path.join(root, n) for n in os.listdir(root) if n.endswith(".whl"))
        run(sys.executable, "-m", "venv", "--system-site-packages", os.path.join(root, "venv"))
        cls.scripts = os.path.join(root, "venv", "Scripts")
        run(os.path.join(cls.scripts, "python.exe"), "-m", "pip", "install", "--no-deps", "--no-index", wheel)
        cls.work = os.path.join(root, "trabalho")
        os.makedirs(cls.work)

    @classmethod
    def tearDownClass(cls):
        cls._folder.cleanup()

    def command(self, *args):
        import subprocess

        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        return subprocess.run(args, cwd=self.work, env=env, capture_output=True, text=True, timeout=300)

    def test_package_and_fonts_come_from_the_venv(self):
        probe = self.command(os.path.join(self.scripts, "python.exe"), "-c",
                             "import PGN_To_HTML_2.chess_diagrams as c; print(c.__file__); "
                             "print(c.get_merida_font_source_path())")
        package_file, font = probe.stdout.split()
        self.assertTrue(package_file.startswith(self.scripts.rsplit(os.sep, 1)[0]), package_file)
        self.assertTrue(font.startswith(os.path.dirname(package_file)), font)

    def test_command_line_writes_every_format(self):
        from docx import Document

        source = os.path.join(REPO_DIR, "tests", "corpus", "10_marcadores_diagrama.pgn")
        cli = os.path.join(self.scripts, "pgn-to-html.exe")
        for name, style in (("livro.html", "merida"), ("livro.epub", "merida"), ("livro.docx", "classic"),
                            ("livro.pdf", "classic")):
            with self.subTest(saida=name):
                result = self.command(cli, source, "-o", name, "--style", style)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertGreater(os.path.getsize(os.path.join(self.work, name)), 1000)
        self.assertTrue(os.path.isfile(os.path.join(self.work, "Fonts", "ChessMerida.ttf")))
        pictures = Document(os.path.join(self.work, "livro.docx")).inline_shapes
        self.assertGreater(len(pictures), 0)

    def test_window_entry_point_imports_as_a_package(self):
        probe = self.command(os.path.join(self.scripts, "python.exe"), "-c",
                             "from PGN_To_HTML_2.PGN_para_Livro_PERFEITO8 import main; print(callable(main))")
        self.assertEqual(probe.stdout.strip(), "True", probe.stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.scripts, "pgn-to-html-gui.exe")))


class ClassicPngTests(unittest.TestCase):
    """O PNG do diagrama clássico (usado no DOCX) sai sem Cairo, que é uma DLL nativa."""

    def test_png_without_cairo(self):
        import chess
        import chess.svg
        from PIL import Image

        svg = chess.svg.board(chess.Board(), size=360)
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "tabuleiro.png")
            with mock.patch.dict(sys.modules, {"cairosvg": None, "cairocffi": None}):  # maquina sem Cairo
                chess_diagrams.generate_png(svg, path, size=360)
            with Image.open(path) as image:
                pixels = image.convert("RGB")
                size = image.size
                # a1 é casa escura e h1 é clara (cores do chess.svg); as peças ficam no meio da casa.
                a1 = pixels.getpixel((22, 338))
                h1 = pixels.getpixel((338, 338))
        self.assertEqual(size, (360, 360))
        self.assertLess(sum(a1), sum(h1))


if __name__ == "__main__":
    unittest.main()
