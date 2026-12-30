# -*- coding: utf-8 -*-
"""G0.4: tools/ui_snapshot.py (UI-RNF-08).

Capturas do livro: determinísticas, comparáveis por pixel (duas execuções,
mesmos bytes). Capturas da janela: para os olhos, mas uma prévia em branco é
erro (a captura falhou), não imagem válida.
"""
import filecmp
import json
import os
import subprocess
import sys
import tempfile
import unittest

import conftest

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(REPO_DIR, "tools", "ui_snapshot.py")
sys.path.insert(0, os.path.join(REPO_DIR, "tools"))


def _has_web_engine():
    try:
        import PySide6.QtWebEngineWidgets  # noqa: F401
    except ImportError:
        return False
    return True


def run_tool(*args):
    done = subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True, timeout=300,
                          env=conftest.child_env())
    return done, (json.loads(done.stdout.strip().splitlines()[-1]) if done.stdout.strip() else None)


class PreviewColorsTests(unittest.TestCase):
    def test_blank_and_real_previews(self):
        from PySide6.QtGui import QColor, QImage, QPainter
        from PySide6.QtWidgets import QApplication

        import ui_snapshot

        QApplication.instance() or QApplication([])
        blank = QImage(200, 100, QImage.Format_RGB32)
        blank.fill(QColor("#FFFFFF"))
        self.assertEqual(ui_snapshot.preview_colors(blank), 1)
        drawn = QImage(blank)
        painter = QPainter(drawn)
        for index in range(40):
            painter.fillRect(index * 5, 0, 5, 100, QColor(index * 6, 80, 200 - index * 4))
        painter.end()
        self.assertGreater(ui_snapshot.preview_colors(drawn), ui_snapshot.MIN_PREVIEW_COLORS)

    def test_todos_inclui_cada_tema(self):
        import theme_presets
        import ui_snapshot

        self.assertLessEqual({key for key, _label in theme_presets.THEMES}, set(ui_snapshot._all_presets()))


@unittest.skipUnless(_has_web_engine(), "Qt WebEngine indisponivel")
class BookSnapshotTests(unittest.TestCase):
    def test_book_captures_are_identical_byte_for_byte(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            runs = [run_tool("livro", "--out", folder, "--temas", "classic,modern", "--larguras", "375,1280")
                    for folder in (first, second)]
            for done, _report in runs:
                self.assertEqual(done.returncode, 0, done.stderr[-2000:])
            names = sorted(os.listdir(first))
            self.assertEqual(names, ["livro-classic-1280.png", "livro-classic-375.png",
                                     "livro-modern-1280.png", "livro-modern-375.png"])
            self.assertEqual(sorted(os.listdir(second)), names)
            from PySide6.QtGui import QImage
            from PySide6.QtWidgets import QApplication

            import ui_snapshot

            QApplication.instance() or QApplication([])
            for name in names:
                with self.subTest(captura=name):
                    self.assertTrue(filecmp.cmp(os.path.join(first, name), os.path.join(second, name), shallow=False))
                    # duas capturas em branco tambem seriam iguais
                    colors = ui_snapshot.preview_colors(QImage(os.path.join(first, name)))
                    self.assertGreater(colors, ui_snapshot.MIN_PREVIEW_COLORS)
            self.assertEqual(runs[0][1]["capturas"], len(names))

    def test_book_capture_without_the_figurine_font_fails(self):
        """Sem a fonte, a captura saia com letras ou sem as pecas, conforme a hora da foto."""
        script = ("import sys; sys.path.insert(0, sys.argv.pop(1)); import ui_snapshot, chess_diagrams; "
                  "chess_diagrams.copy_support_files = lambda *_: []; sys.exit(ui_snapshot.main())")
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run([sys.executable, "-c", script, os.path.dirname(TOOL), "livro", "--out", folder,
                                   "--temas", "classic", "--larguras", "375"],
                                  capture_output=True, text=True, timeout=300, env=conftest.child_env())
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("PGN Figurine: error", done.stderr)
            self.assertEqual(os.listdir(folder), [])


@unittest.skipUnless(_has_web_engine(), "Qt WebEngine indisponivel")
class WindowSnapshotTests(unittest.TestCase):
    def test_window_capture_has_a_real_preview(self):
        with tempfile.TemporaryDirectory() as folder:
            done, report = run_tool("janela", "--out", folder, "--tamanho", "1280x720", "--aba", "previa")
            self.assertEqual(done.returncode, 0, done.stderr[-2000:])
            self.assertTrue(os.path.isfile(report["arquivo"]))
            self.assertEqual(os.path.basename(report["arquivo"]), "janela-1280x720-previa.png")
            self.assertGreater(report["cores_previa"], report["minimo"])


if __name__ == "__main__":
    unittest.main()
