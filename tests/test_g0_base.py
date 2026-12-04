# -*- coding: utf-8 -*-
"""G0 da interface gráfica: rede de proteção dos testes de janela (UI-RNF-09)."""
import json
import os
import subprocess
import sys
import unittest

import conftest

try:
    import pgn_qt_window
except ImportError:  # PySide6 ausente
    pgn_qt_window = None

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestEnvironmentTests(unittest.TestCase):
    def test_preferences_live_in_a_temporary_folder(self):
        import app_settings

        self.assertTrue(app_settings.get_settings_path().startswith(conftest.TEST_APPDATA))
        self.assertNotEqual(conftest.TEST_APPDATA, conftest.REAL_APPDATA)

    def test_qt_runs_offscreen_without_gpu(self):
        self.assertEqual(os.environ["QT_QPA_PLATFORM"], "offscreen")
        self.assertIn("--disable-gpu", os.environ["QTWEBENGINE_CHROMIUM_FLAGS"])


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class SharedWindowTests(unittest.TestCase):
    def test_one_window_for_the_whole_session(self):
        self.assertIs(conftest.shared_window(), conftest.shared_window())

    def test_reset_brings_the_window_back_to_a_clean_state(self):
        window = conftest.shared_window()
        window.txt_pgn.setPlainText("1. e4 *")
        window.book_author_edit.setText("Ana")
        window.inline_limit_spin.setValue(7)
        window.selected_game_indexes = [1]
        conftest.reset_window(window)
        self.assertEqual((window.txt_pgn.toPlainText(), window.book_author_edit.text()), ("", ""))
        self.assertEqual((window.inline_limit_spin.value(), window.selected_game_indexes), (120, None))
        self.assertEqual(window.get_book_title(), "Livro de Xadrez")
        self.assertIsNone(window.conversion_result)

    def test_the_window_saves_preferences_only_in_the_temporary_folder(self):
        window = conftest.shared_window()
        window.book_author_edit.setText("Ana")
        self.addCleanup(conftest.reset_window, window)
        window.flush_user_settings()  # gravacao adiada 500 ms (UI-RF-07): grava agora
        self.assertTrue(window.settings_path.startswith(conftest.TEST_APPDATA))
        with open(window.settings_path, encoding="utf-8") as saved:
            self.assertEqual(json.load(saved)["book_author"], "Ana")

    def test_closing_a_window_runs_in_its_own_process(self):
        # UI-RNF-09: "fechar a janela" destroi estado do Qt; roda num processo filho.
        probe = subprocess.run([sys.executable, os.path.join(REPO_DIR, "tests", "janela_fechar.py")],
                               capture_output=True, text=True, timeout=120, env=conftest.child_env())
        self.assertEqual(probe.returncode, 0, probe.stderr[-2000:])
        self.assertEqual(json.loads(probe.stdout.strip().splitlines()[-1]),
                         {"folders_left": [False, False], "worker_alive": False})


if __name__ == "__main__":
    unittest.main()
