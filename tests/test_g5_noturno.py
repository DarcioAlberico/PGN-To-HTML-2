# -*- coding: utf-8 -*-
"""G5 5.9 (UI-RF-25, B09; D4): tema Noturno e "Adaptar ao modo escuro do leitor"."""
import os
import re
import tempfile
import unittest
import zipfile

from unittest import mock

import conftest
import css_vars
import html_export
import PGN_para_Livro_PERFEITO8 as app
import theme_presets
from cover import contrast

try:
    import pgn_qt_window
    from PySide6.QtGui import QTextCursor
except ImportError:  # PySide6 ausente
    pgn_qt_window = None

TEXT_PAIRS = (  # (texto, fundo) de tudo o que se le no livro
    ("ink", "bg"), ("muted", "bg"), ("caption", "bg"), ("ink", "comment-bg"), ("muted", "comment-bg"),
    ("ink", "variant-bg"), ("muted", "variant-bg"), ("ink", "exercise-bg"),
    ("notice-warning-fg", "notice-warning-bg"), ("notice-error-fg", "notice-error-bg"),
    ("notice-info-fg", "notice-info-bg"),
)


def night_root():
    return css_vars.root_variables(html_export.build_css(preset="night"))


def media_blocks(css_text, query):
    """Corpos dos blocos @media cuja condicao contem query (chaves equilibradas)."""
    blocks = []
    for match in re.finditer(r"@media([^{]*)\{", css_text):
        if query not in match.group(1):
            continue
        depth, start = 1, match.end()
        for index in range(start, len(css_text)):
            depth += {"{": 1, "}": -1}.get(css_text[index], 0)
            if depth == 0:
                blocks.append(css_text[start:index])
                break
    return blocks


class NightThemeTests(unittest.TestCase):
    def test_night_is_a_theme_and_every_combination_has_its_key(self):
        self.assertIn(("night", "Noturno"), theme_presets.THEMES)
        keys = {theme_presets.join_preset(t, c) for t, _ in theme_presets.THEMES for c, _ in theme_presets.COMMENT_STYLES}
        self.assertEqual(len(keys), len(theme_presets.THEMES) * len(theme_presets.COMMENT_STYLES))
        self.assertEqual(html_export.normalize_css_preset("noturno"), "night")

    def test_every_text_reaches_seven_to_one(self):
        root = {name[len("--book-"):]: value for name, value in night_root().items()}
        for text, background in TEXT_PAIRS:
            with self.subTest(par=(text, background)):
                self.assertGreaterEqual(contrast(root[text], root[background]), 7)

    def test_board_keeps_its_colours_with_a_light_border(self):
        css = html_export.build_css(preset="night")
        root = night_root()
        self.assertGreaterEqual(contrast(root["--book-diagram-border"], root["--book-bg"]), 7)
        self.assertRegex(css, r"\.chess-merida-diagram\s*\{[^}]*color:\s*#000000[^}]*background:\s*#ffffff")

    def test_links_of_the_table_of_contents_follow_the_ink(self):
        resolved = css_vars.resolve(html_export.build_css(preset="night"))
        screen = resolved.rsplit("@media print", 1)[0]  # o ultimo @media print e o da impressao clara
        rules = re.findall(r"\.toc a\s*\{([^}]*)\}", screen)
        self.assertIn("color: " + night_root()["--book-ink"], rules[-1])  # a ultima regra de tela vence

    def test_printing_is_always_light(self):
        css = html_export.build_css(preset="night")
        prints = [block for block in media_blocks(css, "print") if ":root" in block]
        self.assertTrue(prints, "o tema Noturno precisa de @media print com as cores claras")
        light = css_vars.root_variables(html_export.CSS)
        printed = css_vars.root_variables(prints[-1].replace(":root", ":root", 1))
        for name in ("--book-bg", "--book-ink", "--book-comment-bg", "--book-variant-bg", "--book-diagram-border"):
            with self.subTest(variavel=name):
                self.assertEqual(printed[name], light[name])


class DarkAdaptTests(unittest.TestCase):
    def test_option_adds_the_night_colours_only_for_a_dark_screen(self):
        plain = html_export.build_css(preset="magazine")
        adapted = html_export.build_css(preset="magazine", dark_adapt=True)
        self.assertNotIn("prefers-color-scheme", plain)
        blocks = media_blocks(adapted, "prefers-color-scheme: dark")
        self.assertEqual(len(blocks), 1)
        self.assertIn("screen", re.search(r"@media([^{]*prefers-color-scheme: dark[^{]*)\{", adapted).group(1))
        dark = css_vars.root_variables(blocks[0])
        self.assertEqual(dark["--book-bg"], night_root()["--book-bg"])
        # fora do modo escuro, o tema continua o mesmo
        self.assertEqual(css_vars.root_variables(adapted)["--book-bg"], css_vars.root_variables(plain)["--book-bg"])

    def test_night_theme_does_not_need_the_option(self):
        self.assertNotIn("prefers-color-scheme", html_export.build_css(preset="night", dark_adapt=True))

    @unittest.skipUnless(app.HAS_EPUB, "ebooklib indisponivel")
    def test_epub_leaves_the_dark_block_out(self):
        # No EPUB as variaveis sao resolvidas; o bloco escuro daria texto claro sobre fundo claro.
        with tempfile.TemporaryDirectory() as directory:
            result = app.convert_pgn('[Event "E"]\n\n1. e4 {Bom.} e5 *', output_dir=directory)
            path = os.path.join(directory, "livro.epub")
            css = html_export.build_css(preset="classic", dark_adapt=True)
            app.write_epub_file(path, result, css_text=css, timestamp=False)
            with zipfile.ZipFile(path) as archive:
                epub_css = archive.read("EPUB/style/style.css").decode("utf-8")
        self.assertNotIn("prefers-color-scheme", epub_css)
        self.assertNotIn("var(--", epub_css)


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class DarkAdaptWindowTests(unittest.TestCase):
    """A opcao na janela: painel Livro > Aparencia, abaixo do estilo dos comentarios."""

    @classmethod
    def setUpClass(cls):
        cls.app = conftest.shared_window()

    def setUp(self):
        self.asked, self.answers = [], []

        def ask(_self, title, text, accept, reject):
            self.asked.append(title)
            return self.answers.pop(0) if self.answers else False

        patch = mock.patch.object(pgn_qt_window.App, "ask", ask)
        patch.start()
        self.addCleanup(patch.stop)
        conftest.reset_window(self.app)
        self.addCleanup(conftest.reset_window, self.app)

    def expected_css(self, dark_adapt):
        return self.app.backend.load_css_preset(self.app.get_selected_css_preset(),
                                                diagram_style=self.app.get_selected_diagram_style(),
                                                dark_adapt=dark_adapt)

    def test_checkbox_rebuilds_the_css_and_is_saved(self):
        box = self.app.dark_adapt_checkbox
        self.assertFalse(box.isChecked())
        self.assertIn("não muda a janela", box.toolTip())
        box.setChecked(True)
        self.assertEqual(self.app.txt_css.toPlainText(), self.expected_css(True))
        self.assertIn("prefers-color-scheme: dark", self.app.txt_css.toPlainText())
        self.assertTrue(self.app.settings_data()["book_dark_adapt"])
        self.assertFalse(self.app.css_edited())
        box.setChecked(False)
        self.assertEqual(self.app.txt_css.toPlainText(), self.expected_css(False))
        self.assertEqual(self.asked, [])

    def test_edited_css_asks_and_keep_undoes_the_click(self):
        cursor = self.app.txt_css.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.app.txt_css.setTextCursor(cursor)
        self.app.txt_css.insertPlainText("\n.minha { color: red; }")
        css = self.app.txt_css.toPlainText()
        self.answers = [False]  # Manter meu CSS
        self.app.dark_adapt_checkbox.setChecked(True)
        self.assertEqual(self.asked, ["Refazer o CSS e descartar o CSS editado?"])
        self.assertFalse(self.app.dark_adapt_checkbox.isChecked())
        self.assertEqual(self.app.txt_css.toPlainText(), css)

    def test_saved_preference_comes_back(self):
        settings = dict(self.app.settings_data(), book_dark_adapt=True)
        self.app.apply_user_settings(settings)
        self.assertTrue(self.app.dark_adapt_checkbox.isChecked())
        self.assertEqual(self.app.txt_css.toPlainText(), self.expected_css(True))

    def test_night_theme_is_offered_in_the_theme_list(self):
        self.assertGreaterEqual(self.app.css_preset_combo.findData("night"), 0)


if __name__ == "__main__":
    unittest.main()
