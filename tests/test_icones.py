# -*- coding: utf-8 -*-
"""Icones do programa e dos arquivos .pgn (tools/make_icons.py) e onde eles sao usados."""
import os
import sys
import tempfile
import unittest
from unittest import mock

from PIL import Image, ImageChops, ImageStat

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICON_DIR = os.path.join(REPO, "PGN_To_HTML_2", "icons")
sys.path.insert(0, os.path.join(REPO, "tools"))
import make_icons  # noqa: E402

ICONS = ("programa.ico", "arquivo-pgn.ico")


def ico_image(path, size):
    icon = Image.open(path)
    icon.size = (size, size)
    return icon.copy().convert("RGBA")


def mean_difference(first, second):
    return sum(ImageStat.Stat(ImageChops.difference(first, second)).mean) / 4


class IconFileTests(unittest.TestCase):
    def test_cada_icone_tem_todos_os_tamanhos_do_windows(self):
        for name in ICONS:
            with self.subTest(name):
                sizes = Image.open(os.path.join(ICON_DIR, name)).info["sizes"]
                self.assertEqual(sorted(sizes), [(s, s) for s in make_icons.SIZES])

    def test_tamanhos_pequenos_tem_desenho_proprio(self):
        # 16 px nao e o de 256 reduzido: sem livro nem texto, cavalo maior e cheio.
        for name in ICONS:
            with self.subTest(name):
                path = os.path.join(ICON_DIR, name)
                reduced = ico_image(path, 256).resize((16, 16), Image.LANCZOS)
                self.assertGreater(mean_difference(ico_image(path, 16), reduced), 8)

    def test_arquivos_sao_os_que_o_script_gera(self):
        # Quem mudar o desenho regenera os .ico (python tools/make_icons.py).
        renders = {"programa.ico": make_icons.program_icon, "arquivo-pgn.ico": make_icons.pgn_file_icon}
        with tempfile.TemporaryDirectory() as directory:
            for name, render in renders.items():
                path = os.path.join(directory, name)
                make_icons.save_ico(path, render)
                for size in (16, 48, 256):
                    with self.subTest(name, size=size):
                        committed = ico_image(os.path.join(ICON_DIR, name), size)
                        self.assertLess(mean_difference(ico_image(path, size), committed), 1)

    def test_folha_de_previa(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "previa.png")
            icons = [Image.new("RGBA", (s, s), (255, 0, 0, 255)) for s in make_icons.SIZES]
            make_icons.preview(path, icons, icons)
            sheet = Image.open(path)
            self.assertEqual(sheet.height, 2 * (256 + 40))
            self.assertEqual(sheet.getpixel((5, 5)), (245, 246, 248))  # claro em cima
            self.assertEqual(sheet.getpixel((5, sheet.height - 5)), (32, 33, 36))  # escuro embaixo


class PackagingTests(unittest.TestCase):
    def read(self, *parts, encoding="utf-8"):
        with open(os.path.join(REPO, *parts), encoding=encoding) as source:
            return source.read()

    def test_executaveis_levam_o_icone(self):
        spec = self.read("packaging", "pgn_to_html.spec")
        self.assertIn('ICON = os.path.join(REPO, "PGN_To_HTML_2", "icons", "programa.ico")', spec)
        self.assertEqual(spec.count("icon=ICON"), 2)  # janela e linha de comando

    def test_instalador_usa_os_icones(self):
        iss = self.read("packaging", "pgn_to_html.iss", encoding="utf-8-sig")
        self.assertIn(r"SetupIconFile={#SourceDir}\_internal\PGN_To_HTML_2\icons\programa.ico", iss)
        self.assertIn(r'#define FileIcon "_internal\PGN_To_HTML_2\icons\arquivo-pgn.ico"', iss)
        self.assertIn(r'ValueData: """{app}\{#FileIcon}"",0"', iss)

    def test_wheel_leva_os_icones(self):
        self.assertIn('"icons/*.ico"', self.read("pyproject.toml"))


class TaskbarTests(unittest.TestCase):
    def test_pelo_python_no_windows_ganha_id_proprio(self):
        from ui import appearance

        shell32 = mock.Mock()
        self.assertTrue(appearance.use_own_taskbar_button(frozen=False, platform="win32", shell32=shell32))
        shell32.SetCurrentProcessExplicitAppUserModelID.assert_called_once_with(appearance.APP_USER_MODEL_ID)

    def test_executavel_e_outros_sistemas_ficam_como_estao(self):
        from ui import appearance

        shell32 = mock.Mock()
        self.assertFalse(appearance.use_own_taskbar_button(frozen=True, platform="win32", shell32=shell32))
        self.assertFalse(appearance.use_own_taskbar_button(frozen=False, platform="linux", shell32=shell32))
        shell32.SetCurrentProcessExplicitAppUserModelID.assert_not_called()


class WindowIconTests(unittest.TestCase):
    def test_janela_tem_o_icone_do_programa(self):
        import conftest
        from PySide6.QtCore import QSize

        app = conftest.shared_window()
        sizes = app.qt_app.windowIcon().availableSizes()
        self.assertIn(QSize(16, 16), sizes)
        self.assertIn(QSize(256, 256), sizes)


if __name__ == "__main__":
    unittest.main()
