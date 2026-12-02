# -*- coding: utf-8 -*-
"""G0.3: tokens do sistema de design da janela (spec §5.1–5.3), sem Qt.

O contraste é medido em cada par de cores usado de fato (ui_theme.USED_PAIRS),
nos dois esquemas. Trocar um valor à mão para um que não passe derruba o teste.
"""
import re
import unittest

import ui_theme

HEX = re.compile(r"^#[0-9A-F]{6}$")


class ContrastFormulaTests(unittest.TestCase):
    def test_known_ratios(self):
        self.assertAlmostEqual(ui_theme.contrast_ratio("#000000", "#FFFFFF"), 21.0, places=2)
        self.assertAlmostEqual(ui_theme.contrast_ratio("#FFFFFF", "#FFFFFF"), 1.0, places=2)
        self.assertAlmostEqual(ui_theme.contrast_ratio("#777777", "#FFFFFF"), 4.48, places=2)
        # canal escuro (<= 10/255) usa o trecho linear da formula: c / 12,92
        self.assertAlmostEqual(ui_theme.contrast_ratio("#0A0A0A", "#FFFFFF"), 19.80, places=2)
        self.assertEqual(ui_theme.contrast_ratio("#1F5FBF", "#FFFFFF"), ui_theme.contrast_ratio("#FFFFFF", "#1F5FBF"))


class TokenTests(unittest.TestCase):
    def test_both_schemes_define_the_same_tokens(self):
        self.assertEqual(set(ui_theme.LIGHT.colors), set(ui_theme.DARK.colors))

    def test_colors_are_six_digit_uppercase_hex(self):
        for scheme in ui_theme.SCHEMES.values():
            for token, value in scheme.colors.items():
                with self.subTest(esquema=scheme.name, token=token):
                    self.assertRegex(value, HEX)

    def test_spec_values_for_the_accent_d1(self):
        self.assertEqual((ui_theme.LIGHT["accent.bg"], ui_theme.DARK["accent.bg"]), ("#1F5FBF", "#5B9BFF"))

    def test_every_used_pair_names_existing_tokens(self):
        for fg, bg, _minimum, _use in ui_theme.USED_PAIRS:
            with self.subTest(par=(fg, bg)):
                self.assertIn(fg, ui_theme.LIGHT.colors)
                self.assertIn(bg, ui_theme.LIGHT.colors)


class UsedPairContrastTests(unittest.TestCase):
    def test_every_used_pair_meets_its_minimum_in_both_schemes(self):
        failures = []
        for scheme in ui_theme.SCHEMES.values():
            for fg, bg, minimum, use in ui_theme.USED_PAIRS:
                ratio = ui_theme.contrast_ratio(scheme[fg], scheme[bg])
                if ratio < minimum:
                    failures.append(f"{scheme.name}: {fg} sobre {bg} = {ratio:.2f} < {minimum} ({use})")
        self.assertEqual(failures, [])

    def test_highlight_colors_cover_html_css_and_pgn(self):
        used_on_surface = {fg for fg, bg, _m, _u in ui_theme.USED_PAIRS if bg == "bg.surface"}
        for token in ui_theme.LIGHT.colors:
            if token.startswith(("code.", "pgn.")):
                with self.subTest(token=token):
                    self.assertIn(token, used_on_surface)


class TypographyAndSpaceTests(unittest.TestCase):
    def test_font_tokens(self):
        fonts = ui_theme.FONTS
        self.assertEqual(fonts["font.ui"].point_size, 9)
        self.assertEqual((fonts["font.ui.strong"].weight, fonts["font.section"].weight, fonts["font.title"].weight),
                         (600, 600, 600))
        self.assertEqual(fonts["font.title"].point_size, 12)
        self.assertEqual(fonts["font.code"].families[:2], ("Cascadia Mono", "Consolas"))
        self.assertTrue(fonts["font.code"].fixed_pitch)

    def test_spacing_is_a_multiple_of_four(self):
        self.assertEqual(ui_theme.SPACING, (4, 8, 12, 16, 24))
        for name in ("REGION_MARGIN", "LABEL_GAP", "FIELD_GAP", "SECTION_GAP"):
            with self.subTest(medida=name):
                self.assertIn(getattr(ui_theme, name), ui_theme.SPACING)

    def test_focus_ring_is_concentric_with_the_control(self):
        self.assertEqual(ui_theme.RADIUS_FOCUS, ui_theme.RADIUS_CONTROL + ui_theme.FOCUS_RING_PX)
        self.assertGreaterEqual(ui_theme.MIN_TARGET_PX, 24)

    def test_module_has_no_qt(self):
        import sys

        source = open(ui_theme.__file__, encoding="utf-8").read()
        self.assertNotIn("PySide6", source)
        self.assertIn("ui_theme", sys.modules)


if __name__ == "__main__":
    unittest.main()
