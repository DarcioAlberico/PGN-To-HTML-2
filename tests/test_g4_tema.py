# -*- coding: utf-8 -*-
"""G4 (Aparencia), parte pura: modo de cor, papeis da paleta, folha QSS, tamanho do texto,
icones recoloridos e amostra de cor dos temas. Sem Qt."""
import re
import unittest

import settings_schema
import ui_theme

HEX = re.compile(r"#[0-9A-Fa-f]{6}\b")
ARROWS = {name: f"C:/icones/{name}.svg" for name in ui_theme.ARROW_NAMES}


class ModoDeCorTests(unittest.TestCase):
    def test_seguir_o_windows_usa_o_esquema_do_sistema(self):
        self.assertEqual(ui_theme.resolve_scheme("system", system_dark=True), "dark")
        self.assertEqual(ui_theme.resolve_scheme("system", system_dark=False), "light")

    def test_claro_e_escuro_ignoram_o_sistema(self):
        self.assertEqual(ui_theme.resolve_scheme("light", system_dark=True), "light")
        self.assertEqual(ui_theme.resolve_scheme("dark", system_dark=False), "dark")

    def test_valor_desconhecido_cai_em_seguir_o_windows(self):
        self.assertEqual(ui_theme.resolve_scheme("roxo", system_dark=True), "dark")

    def test_rotulos_dos_modos(self):
        self.assertEqual([key for key, _label in ui_theme.COLOR_MODES], ["system", "light", "dark"])
        self.assertEqual(dict(ui_theme.COLOR_MODES)["system"], "Seguir o &Windows")


class PaletaTests(unittest.TestCase):
    def test_papeis_vem_dos_tokens(self):
        for scheme in (ui_theme.LIGHT, ui_theme.DARK):
            roles = ui_theme.palette_colors(scheme)
            self.assertEqual(roles[("all", "Window")], scheme["bg.window"])
            self.assertEqual(roles[("all", "Base")], scheme["bg.surface"])
            self.assertEqual(roles[("all", "AlternateBase")], scheme["bg.subtle"])
            self.assertEqual(roles[("all", "Button")], scheme["bg.surface"])
            for role in ("WindowText", "Text", "ButtonText", "HighlightedText"):
                self.assertEqual(roles[("all", role)], scheme["text.primary"], role)
            self.assertEqual(roles[("all", "PlaceholderText")], scheme["text.secondary"])
            self.assertEqual(roles[("all", "ToolTipBase")], scheme["tooltip.bg"])
            self.assertEqual(roles[("all", "ToolTipText")], scheme["tooltip.fg"])
            self.assertEqual(roles[("all", "Link")], scheme["accent.bg"])
            self.assertEqual(roles[("all", "Highlight")], scheme["selection.bg"])
            self.assertEqual(roles[("Inactive", "Highlight")], scheme["selection.bg.inactive"])
            for role in ("WindowText", "Text", "ButtonText"):
                self.assertEqual(roles[("Disabled", role)], scheme["text.disabled"], role)

    def test_todo_par_de_texto_da_paleta_tem_contraste(self):
        for scheme in (ui_theme.LIGHT, ui_theme.DARK):
            roles = ui_theme.palette_colors(scheme)
            for fg, bg in (("Text", "Base"), ("WindowText", "Window"), ("ButtonText", "Button"),
                           ("HighlightedText", "Highlight"), ("PlaceholderText", "Base"),
                           ("ToolTipText", "ToolTipBase"), ("Link", "Base")):
                ratio = ui_theme.contrast_ratio(roles[("all", fg)], roles[("all", bg)])
                self.assertGreaterEqual(ratio, 4.5, f"{scheme.name}: {fg} sobre {bg} = {ratio:.2f}")


class FolhaTests(unittest.TestCase):
    def test_so_usa_cores_do_proprio_esquema(self):
        for scheme in (ui_theme.LIGHT, ui_theme.DARK):
            sheet = ui_theme.build_stylesheet(scheme, ARROWS)
            values = {value.upper() for value in scheme.colors.values()}
            strange = {color for color in HEX.findall(sheet) if color.upper() not in values}
            self.assertEqual(strange, set(), scheme.name)

    def test_escuro_nao_tem_fundo_claro(self):
        sheet = ui_theme.build_stylesheet(ui_theme.DARK, ARROWS)
        sheet = re.sub(r"QToolTip \{[^}]*\}", "", sheet)  # a dica e invertida de proposito (§5.1)
        self.assertNotIn("QToolTip", sheet)
        for color in re.findall(r"background(?:-color)?:\s*(#[0-9A-Fa-f]{6})", sheet):
            self.assertLess(ui_theme._relative_luminance(color), 0.5, color)

    def test_setas_das_listas_e_numeros_usam_os_icones(self):
        sheet = ui_theme.build_stylesheet(ui_theme.LIGHT, ARROWS)
        for name in ui_theme.ARROW_NAMES:
            self.assertIn(f"url({ARROWS[name]})", sheet)

    def test_sem_setas_a_folha_nao_cita_imagem(self):
        self.assertNotIn("url(", ui_theme.build_stylesheet(ui_theme.LIGHT))

    def test_padrao_e_o_claro(self):
        self.assertEqual(ui_theme.build_stylesheet(), ui_theme.build_stylesheet(ui_theme.LIGHT))


class VariantesTests(unittest.TestCase):
    """4.3: cada variante e estado tem fundo, texto e borda definidos, com contraste medido."""

    def test_todos_os_estados_das_variantes(self):
        for scheme in (ui_theme.LIGHT, ui_theme.DARK):
            for variant in ui_theme.BUTTON_VARIANTS:
                for state in ui_theme.BUTTON_STATES:
                    look = ui_theme.button_look(scheme, variant, state)
                    self.assertEqual(set(look), {"bg", "fg", "border"})
                    if look["bg"] is None:  # fundo transparente: o da regiao
                        bg = scheme["bg.surface"]
                    else:
                        bg = look["bg"]
                    ratio = ui_theme.contrast_ratio(look["fg"], bg)
                    self.assertGreaterEqual(ratio, 4.5, f"{scheme.name} {variant} {state}: {ratio:.2f}")

    def test_estados_mudam_o_fundo(self):
        for variant in ("primary", "secondary", "ghost", "danger"):
            looks = [ui_theme.button_look(ui_theme.LIGHT, variant, state)["bg"] for state in ("normal", "hover", "pressed")]
            self.assertEqual(len(set(looks)), 3, variant)

    def test_desabilitado_usa_o_texto_desabilitado(self):
        for variant in ui_theme.BUTTON_VARIANTS:
            look = ui_theme.button_look(ui_theme.DARK, variant, "disabled")
            self.assertEqual(look["fg"], ui_theme.DARK["text.disabled"], variant)

    def test_primario_e_o_botao_de_destaque(self):
        look = ui_theme.button_look(ui_theme.LIGHT, "primary", "normal")
        self.assertEqual((look["bg"], look["fg"]), (ui_theme.LIGHT["accent.bg"], ui_theme.LIGHT["accent.fg"]))

    def test_chip_tem_barra_de_destaque(self):
        look = ui_theme.button_look(ui_theme.LIGHT, "chip", "normal")
        self.assertEqual(look["bg"], ui_theme.LIGHT["accent.subtle"])
        self.assertIn('QToolButton[variant="chip"]', ui_theme.build_stylesheet(ui_theme.LIGHT))
        self.assertIn(f'border-left: 3px solid {ui_theme.LIGHT["accent.bg"]}', ui_theme.build_stylesheet(ui_theme.LIGHT))

    def rule(self, sheet, selector_start):
        start = sheet.index(selector_start)
        return sheet[sheet.index("{", start) + 1:sheet.index("}", start)]

    def test_cada_regra_declara_o_visual_da_variante(self):
        sheet = ui_theme.build_stylesheet(ui_theme.LIGHT)
        pseudo = {"normal": "", "hover": ":hover", "pressed": ":pressed", "disabled": ":disabled"}
        for variant in ("primary", "ghost", "danger", "chip", "secondary"):
            for state in ui_theme.BUTTON_STATES:
                selector = (f"QPushButton{pseudo[state]} {{" if variant == "secondary"
                            else f'QPushButton[variant="{variant}"]{pseudo[state]},')
                body = self.rule(sheet, selector)
                look = ui_theme.button_look(ui_theme.LIGHT, variant, state)
                self.assertIn(f"background: {look['bg'] or 'transparent'};", body, (variant, state))
                self.assertIn(f"color: {look['fg']};", body, (variant, state))
                border = f"1px solid {look['border']}" if look["border"] else "none"
                self.assertIn(f"border: {border};", body, (variant, state))
                # Forma e peso so no estado normal (os outros herdam); peso so no primario e no perigo.
                self.assertEqual("border-radius: 6px" in body, state == "normal", (variant, state))
                bold = state == "normal" and variant in ("primary", "danger")
                self.assertEqual("font-weight: 600" in body, bold, (variant, state))
        for state in ui_theme.BUTTON_STATES:
            body = self.rule(sheet, f"QToolBar QToolButton{pseudo[state]} {{")
            self.assertEqual("padding: 4px 8px" in body, state == "normal", state)
            self.assertIn(f"background: {ui_theme.button_look(ui_theme.LIGHT, 'ghost', state)['bg'] or 'transparent'};", body)

    def test_folha_traz_cada_variante_e_estado(self):
        sheet = ui_theme.build_stylesheet(ui_theme.LIGHT)
        for variant in ("primary", "ghost", "danger", "chip"):
            for pseudo in ("", ":hover", ":pressed", ":disabled"):
                self.assertIn(f'[variant="{variant}"]{pseudo} {{', sheet, (variant, pseudo))
        for selector in ('QLineEdit[invalid="true"]', 'QLabel[role="error"]', 'QLabel[role="warning"]',
                         'QLabel[role="note"]', "QToolTip", "QCheckBox::indicator:checked"):
            self.assertIn(selector, sheet)


class TamanhoDoTextoTests(unittest.TestCase):
    def test_escala(self):
        self.assertEqual(ui_theme.scaled_point_size(9, 100), 9)
        self.assertEqual(ui_theme.scaled_point_size(9, 150), 13.5)
        self.assertEqual(ui_theme.scaled_point_size(10, 200), 20)

    def test_preferencia_validada(self):
        self.assertEqual(settings_schema.defaults()["ui_text_scale"], 100)
        self.assertEqual(ui_theme.TEXT_SCALES, (100, 125, 150, 175, 200))
        loaded = settings_schema.load({"ui_text_scale": 150})
        self.assertEqual(loaded["ui_text_scale"], 150)
        self.assertEqual(settings_schema.load({"ui_text_scale": 300})["ui_text_scale"], 100)


class IconesTests(unittest.TestCase):
    SVG = '<svg stroke="currentColor" fill="none"><path stroke="currentColor"/></svg>'

    def test_recolorir_troca_todo_currentColor(self):
        out = ui_theme.recolor_svg(self.SVG, "#1B2430")
        self.assertNotIn("currentColor", out)
        self.assertEqual(out.count('"#1B2430"'), 2)

    def test_icones_da_barra_tem_arquivo(self):
        self.assertEqual(set(ui_theme.TOOLBAR_ICONS),
                         {"open_pgn", "generate", "cancel", "export", "open_browser", "show_panel"})


class AmostraDoTemaTests(unittest.TestCase):
    def test_ultimo_body_vence(self):
        css = "body { background: #fbf7ef; color: #222; }\n.x{}\nbody {\n  background: #ffffff;\n}"
        self.assertEqual(ui_theme.swatch_colors(css), ("#ffffff", "#222222"))

    def test_sem_body_usa_branco_e_preto(self):
        self.assertEqual(ui_theme.swatch_colors(".x { color: red }"), ("#ffffff", "#000000"))

    def test_background_color_e_cor_curta(self):
        self.assertEqual(ui_theme.swatch_colors("body{background-color:#abc;color:#123456}"), ("#aabbcc", "#123456"))

    def test_ignora_body_dentro_de_outro_seletor(self):
        self.assertEqual(ui_theme.swatch_colors(".tbody { background: #000000 }"), ("#ffffff", "#000000"))


if __name__ == "__main__":
    unittest.main()
