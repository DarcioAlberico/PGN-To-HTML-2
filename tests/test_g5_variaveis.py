# -*- coding: utf-8 -*-
"""G5 5.8 (UI-RF-22; B08, B12): temas sobre variaveis --book-*, avisos em classes, EPUB resolvido."""
import os
import tempfile
import unittest
import zipfile

import css_vars
import html_export
import PGN_para_Livro_PERFEITO8 as app
import theme_presets
import ui_theme
from cover import contrast

REQUIRED = ("bg", "ink", "muted", "caption", "rule", "accent", "comment-bg", "comment-border", "comment-indent",
            "comment-pad", "variant-bg", "variant-border", "exercise-bg", "exercise-border", "diagram-border",
            "notice-warning-fg", "notice-warning-bg", "notice-warning-border", "notice-error-fg", "notice-error-bg",
            "notice-error-border", "notice-info-fg", "notice-info-bg", "notice-info-border", "font-body", "font-ui",
            "measure", "space")


class ResolveTests(unittest.TestCase):
    def test_variables_are_replaced_and_later_root_wins(self):
        css = ":root { --a: #111; --b: 2px; }\n:root { --a: #222; }\np { color: var(--a); border: var(--b) solid var(--a); }"
        self.assertIn("p { color: #222; border: 2px solid #222; }", css_vars.resolve(css))

    def test_fallback_and_nested_variables(self):
        css = ":root { --x: var(--y); --y: 5px; }\np { margin: var(--x); padding: var(--nada, 3px); }"
        resolved = css_vars.resolve(css)
        self.assertIn("margin: 5px;", resolved)
        self.assertIn("padding: 3px;", resolved)

    def test_root_inside_media_does_not_leak(self):
        css = ":root { --a: red; }\n@media print { :root { --a: blue; } }\np { color: var(--a); }"
        self.assertIn("p { color: red; }", css_vars.resolve(css))

    def test_resolved_css_has_no_var_left_in_any_theme(self):
        for key in theme_presets_all_keys():
            with self.subTest(tema=key):
                resolved = css_vars.resolve(html_export.finalize_css(html_export.build_css(preset=key), "classic"))
                self.assertNotIn("var(--", resolved)


def theme_presets_all_keys():
    return [theme_presets.join_preset(theme, comments)
            for theme, _label in theme_presets.THEMES for comments, _label2 in theme_presets.COMMENT_STYLES]


class ThemeVariableTests(unittest.TestCase):
    def test_base_declares_every_book_variable(self):
        root = css_vars.root_variables(html_export.build_css())
        missing = [name for name in REQUIRED if f"--book-{name}" not in root]
        self.assertEqual(missing, [])

    def test_themes_only_set_book_variables_on_root(self):
        for key in theme_presets_all_keys():
            css = html_export.build_css(preset=key)
            with self.subTest(tema=key):
                self.assertTrue(all(name.startswith("--book-") for name in css_vars.root_variables(css)))

    def test_every_combination_gives_a_different_page(self):
        resolved = {css_vars.resolve(html_export.build_css(preset=key)) for key in theme_presets_all_keys()}
        self.assertEqual(len(resolved), len(theme_presets.THEMES) * len(theme_presets.COMMENT_STYLES))  # 33

    def test_comment_style_is_carried_by_variables(self):
        for comments, expected in (("flat", {"--book-comment-indent": "0", "--book-comment-pad": "0"}),
                                   ("plain", {"--book-comment-bg": "transparent"})):
            root = css_vars.root_variables(html_export.build_css(preset=theme_presets.join_preset("magazine", comments)))
            with self.subTest(comentarios=comments):
                for name, value in expected.items():
                    self.assertEqual(root[name], value)

    def test_swatch_reads_the_theme_through_its_variables(self):
        # Amostra de cor do combo de temas (G4, 4.7): o body usa var(--book-bg); a amostra resolve.
        self.assertEqual(ui_theme.swatch_colors(html_export.build_css(preset="classic")), ("#fbf7ef", "#222222"))
        self.assertEqual(ui_theme.swatch_colors(html_export.build_css(preset="magazine")), ("#f9fafb", "#202833"))
        self.assertEqual(ui_theme.swatch_colors(html_export.build_css(preset="ereader-plain")), ("#fffdf8", "#222222"))


class NoticeTests(unittest.TestCase):
    INVALID = '[Event "Ruim"]\n\n1. e4 e5 2. Bh6 *'

    def test_notice_uses_classes_instead_of_inline_style(self):
        with tempfile.TemporaryDirectory() as directory:
            block = app.convert_pgn(self.INVALID, output_dir=directory).blocks[0]
        self.assertIn('<div class="notice notice--error">', block)
        self.assertNotIn('class="notice" style=', block)

    def test_notice_colours_reach_five_to_one(self):
        root = css_vars.root_variables(html_export.build_css())
        for tone in ("warning", "error", "info"):
            with self.subTest(tom=tone):
                self.assertGreaterEqual(contrast(root[f"--book-notice-{tone}-fg"], root[f"--book-notice-{tone}-bg"]), 5)


@unittest.skipUnless(app.HAS_EPUB, "ebooklib indisponivel")
class EpubResolvedTests(unittest.TestCase):
    def test_epub_stylesheet_has_no_custom_properties_left(self):
        with tempfile.TemporaryDirectory() as directory:
            result = app.convert_pgn('[Event "E"]\n\n1. e4 {Bom.} e5 *', output_dir=directory)
            path = os.path.join(directory, "livro.epub")
            app.write_epub_file(path, result, css_text=html_export.build_css(preset="tactics-plain"), timestamp=False)
            with zipfile.ZipFile(path) as archive:
                css = archive.read("EPUB/style/style.css").decode("utf-8")
        self.assertNotIn("var(--", css)
        self.assertRegex(css, r"p\.comment\s*\{[^}]*background:\s*transparent")


if __name__ == "__main__":
    unittest.main()
