# -*- coding: utf-8 -*-
"""G4 (Aparencia) na janela: Fusion e folha unica (4.1), modo de cor (4.2), variantes medidas
em pixels (4.3), anel de foco (4.4), icones (4.5), tamanho do texto (4.6) e amostras (4.7)."""
import glob
import os
import re
import unittest
from collections import Counter
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    import pgn_qt_window
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QApplication, QHBoxLayout, QPushButton, QToolButton, QWidget, QWidgetAction
    from ui import appearance
    from ui.widgets import set_variant
except ImportError:  # PySide6 ausente
    pgn_qt_window = None

import conftest
import ui_theme

PACKAGE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PGN_To_HTML_2")
HEX = re.compile(r"#[0-9A-Fa-f]{6}\b|#[0-9A-Fa-f]{3}\b")


def color_at(image, x, y):
    return QColor(image.pixel(x, y)).name().upper()


def dominant_color(image):
    """Cor mais comum entre os pixels opacos (o traco do icone)."""
    counts = Counter(QColor(image.pixel(x, y)).name().upper()
                     for x in range(image.width()) for y in range(image.height())
                     if QColor.fromRgba(image.pixel(x, y)).alpha() == 255)
    return counts.most_common(1)[0][0]


class SemCorFixaTests(unittest.TestCase):
    def test_nenhum_hex_em_ui_nem_no_editor_de_capa(self):
        files = glob.glob(os.path.join(PACKAGE, "ui", "*.py")) + [os.path.join(PACKAGE, "cover_dialog.py")]
        found = {}
        for path in files:
            with open(path, encoding="utf-8") as file_obj:
                hits = HEX.findall(file_obj.read())
            if hits:
                found[os.path.basename(path)] = hits
        self.assertEqual(found, {})


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class AparenciaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = conftest.shared_window()
        cls.qapp = cls.app.qt_app

    def setUp(self):
        conftest.reset_window(self.app)
        self.addCleanup(conftest.reset_window, self.app)

    def role(self, role, group=QPalette.ColorGroup.Active):
        return self.qapp.palette().color(group, role).name().upper()

    # ------------------------------------------------------------ 4.1
    def test_fusion_e_folha_unica_na_aplicacao(self):
        style = appearance.focus_style()
        self.assertEqual(style.baseStyle().name().lower(), "fusion")
        self.assertIs(style.scheme, ui_theme.LIGHT)
        self.assertIn('QToolButton[variant="primary"]', self.qapp.styleSheet())
        self.assertEqual(self.app.window.styleSheet(), "")
        stray = [type(w).__name__ for w in self.app.window.findChildren(QWidget) if w.styleSheet()]
        self.assertEqual(stray, [])

    def test_alto_contraste_nao_instala_paleta_nem_folha(self):
        with mock.patch.object(appearance, "system_high_contrast", return_value=True):
            self.app.set_color_mode("dark", save=False)
        self.assertEqual(self.qapp.styleSheet(), "")
        self.assertNotEqual(self.role(QPalette.ColorRole.Window), ui_theme.DARK["bg.window"])
        self.assertIs(self.app.ui_scheme, ui_theme.LIGHT)

    # ------------------------------------------------------------ 4.2
    def test_cada_modo_pelos_papeis_e_pelas_regioes(self):
        for mode, scheme in (("dark", ui_theme.DARK), ("light", ui_theme.LIGHT)):
            self.app.set_color_mode(mode, save=False)
            self.assertTrue(self.app.color_mode_actions[mode].isChecked())
            self.assertIs(self.app.ui_scheme, scheme)
            Role, Group = QPalette.ColorRole, QPalette.ColorGroup
            for role, token in ((Role.Window, "bg.window"), (Role.Base, "bg.surface"), (Role.Text, "text.primary"),
                                (Role.Highlight, "selection.bg"), (Role.PlaceholderText, "text.secondary")):
                self.assertEqual(self.role(role), scheme[token], (mode, role))
            self.assertEqual(self.role(Role.Highlight, Group.Inactive), scheme["selection.bg.inactive"])
            self.assertEqual(self.role(Role.Text, Group.Disabled), scheme["text.disabled"])
            for widget, token in ((self.app.book_panel, "bg.window"), (self.app.txt_pgn.viewport(), "bg.surface"),
                                  (self.app.window.statusBar(), "bg.window"), (self.app.problems_table.viewport(), "bg.surface")):
                color = widget.palette().color(widget.backgroundRole()).name().upper()
                self.assertEqual(color, scheme[token], (mode, type(widget).__name__))

    def test_menu_salva_o_modo(self):
        self.app.color_mode_actions["dark"].trigger()
        self.assertEqual(self.app.user_settings["color_mode"], "dark")
        self.assertEqual(self.app.settings_data()["color_mode"], "dark")
        self.assertEqual(self.role(QPalette.ColorRole.Window), ui_theme.DARK["bg.window"])

    def test_seguir_o_windows_desfaz_o_esquema_forcado(self):
        self.app.set_color_mode("dark", save=False)
        with mock.patch.object(self.qapp.styleHints(), "unsetColorScheme", wraps=self.qapp.styleHints().unsetColorScheme) as unset:
            self.app.set_color_mode("system", save=False)
        unset.assert_called_once_with()  # offscreen o Qt nao relata o esquema; aqui so o pedido
        self.assertEqual(self.role(QPalette.ColorRole.Window), ui_theme.LIGHT["bg.window"])

    def test_realce_do_html_e_linha_sincronizada_seguem_o_modo(self):
        self.app.set_color_mode("dark", save=False)
        formats = self.app.html_highlighter.formats
        self.assertEqual(formats["tag_name"].foreground().color().name().upper(), ui_theme.DARK["code.tag"])
        styled = self.app._inject_viewer_helper_style("<head></head>")
        self.assertIn(ui_theme.DARK["preview.sync.outline"], styled)

    # ------------------------------------------------------------ 4.3
    def grab(self, variant, state):
        holder = QWidget()
        layout = QHBoxLayout(holder)
        button = QToolButton() if variant == "chip" else QPushButton()
        button.setText("Botão de teste")
        if variant != "secondary":
            set_variant(button, variant)
        layout.addWidget(button)
        holder.show()
        holder.activateWindow()
        QApplication.processEvents()
        # Mouse de verdade (QTest): WA_UnderMouse sozinho nao liga o :hover da folha. Sempre
        # sai do botao antes; mover para o mesmo ponto nao gera evento.
        QTest.mouseMove(holder, QPoint(1, 1))
        if state == "hover":
            QTest.mouseMove(button, button.rect().center())
        QApplication.processEvents()
        if state == "pressed":
            button.setDown(True)
        elif state == "disabled":
            button.setEnabled(False)
        image = holder.grab(button.geometry()).toImage()  # com o fundo do pai (fantasma e transparente)
        holder.hide()  # janelas antigas empilhadas roubariam o mouse do proximo botao
        holder.deleteLater()
        return image

    def test_variantes_e_estados_medidos(self):
        for mode, scheme in (("light", ui_theme.LIGHT), ("dark", ui_theme.DARK)):
            self.app.set_color_mode(mode, save=False)
            for variant in ui_theme.BUTTON_VARIANTS:
                for state in ui_theme.BUTTON_STATES:
                    look = ui_theme.button_look(scheme, variant, state)
                    image = self.grab(variant, state)
                    x = 8 if variant == "chip" else 5  # depois da borda (o chip tem barra de 3 px)
                    background = color_at(image, x, image.height() // 2)
                    self.assertEqual(background, look["bg"] or scheme["bg.window"], (mode, variant, state))
                    colors = {QColor(image.pixel(px, py)).name().upper()
                              for px in range(image.width()) for py in range(image.height())}
                    self.assertIn(look["fg"], colors, (mode, variant, state, "texto"))

    # ------------------------------------------------------------ 4.4
    def test_anel_de_foco_duplo_no_botao_primario(self):
        ring = self.app.focus_ring
        button = self.app.toolbar.widgetForAction(self.app.toolbar_generate)
        self.app.window.show()  # o anel acompanha a geometria real do botao
        self.addCleanup(self.app.window.hide)
        QApplication.processEvents()
        for mode, scheme in (("light", ui_theme.LIGHT), ("dark", ui_theme.DARK)):
            self.app.set_color_mode(mode, save=False)
            ring.mouse_buttons = lambda: Qt.MouseButton.NoButton
            ring.on_focus_changed(None, button)
            self.assertIs(ring.frame.widget(), button)
            self.assertFalse(ring.frame.isHidden())
            image = ring.frame.parentWidget().grab(ring.frame.geometry()).toImage()
            y = image.height() // 2
            outer, gap, inside = color_at(image, 0, y), color_at(image, 2, y), color_at(image, 6, y)
            self.assertEqual((outer, gap, inside), (scheme["focus.ring"], scheme["focus.gap"], scheme["accent.bg"]), mode)
            self.assertGreaterEqual(ui_theme.contrast_ratio(outer, gap), 3)
            self.assertGreaterEqual(ui_theme.contrast_ratio(outer, scheme["bg.window"]), 3)
            self.assertGreaterEqual(ui_theme.contrast_ratio(gap, inside), 3)
        ring.mouse_buttons = lambda: Qt.MouseButton.LeftButton  # foco por clique: sem anel
        ring.on_focus_changed(None, button)
        self.assertTrue(ring.frame.isHidden())
        self.assertIsNone(ring.frame.widget())

    def test_menu_nao_ganha_anel(self):
        self.assertFalse(appearance.FocusRing.eligible(self.app.menus["view"]))
        self.assertFalse(appearance.FocusRing.eligible(None))

    # ------------------------------------------------------------ 4.5
    def test_toda_acao_da_barra_tem_icone_na_cor_do_modo(self):
        for action in self.app.toolbar.actions():
            if action.isSeparator() or isinstance(action, QWidgetAction):
                continue
            self.assertFalse(action.icon().isNull(), action.text())
        self.assertFalse(self.app.export_button.defaultAction().icon().isNull())
        for mode, scheme in (("light", ui_theme.LIGHT), ("dark", ui_theme.DARK)):
            self.app.set_color_mode(mode, save=False)
            self.assertEqual(dominant_color(self.app.actions["open_pgn"].icon().pixmap(24).toImage()),
                             scheme["text.primary"], mode)
            self.assertEqual(dominant_color(self.app.toolbar_generate.icon().pixmap(24).toImage()),
                             scheme["accent.fg"], mode)
        self.assertEqual(self.app.toolbar.toolButtonStyle(), Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.assertEqual(self.app.export_button.toolButtonStyle(), Qt.ToolButtonStyle.ToolButtonTextBesideIcon)

    def test_icones_com_licenca(self):
        icons = os.path.join(PACKAGE, "icons")
        for name in list(ui_theme.TOOLBAR_ICONS.values()) + list(ui_theme.ARROW_ICONS.values()):
            self.assertTrue(os.path.isfile(os.path.join(icons, name + ".svg")), name)
        self.assertTrue(os.path.isfile(os.path.join(icons, "LICENSE-lucide.txt")))
        with open(os.path.join(os.path.dirname(PACKAGE), "THIRD_PARTY_NOTICES.md"), encoding="utf-8") as file_obj:
            self.assertIn("Lucide", file_obj.read())

    # ------------------------------------------------------------ 4.6
    def test_tamanho_do_texto(self):
        self.app.text_scale_actions[150].trigger()
        self.assertAlmostEqual(self.qapp.font().pointSizeF(), 13.5)
        self.assertAlmostEqual(self.app.txt_pgn.font().pointSizeF(), 15)
        # Tambem dentro do painel e na barra de status (com folha ativa o Qt nao propagava).
        for widget in (self.app.book_title_edit, self.app.status_lbl, self.app.viewer_mode_combo):
            self.assertAlmostEqual(widget.font().pointSizeF(), 13.5, msg=type(widget).__name__)
        self.assertEqual(self.app.settings_data()["ui_text_scale"], 150)

    def test_texto_grande_recolhe_o_painel_antes_de_forcar_a_janela(self):
        self.app.set_preview_placement("side")
        self.app.set_text_scale(150, save=False)
        self.assertGreater(self.app.panel_hide_below(), 1180)  # o painel aberto pede mais largura
        self.app.window.show()
        self.addCleanup(self.app.window.hide)
        self.app.window.resize(1280, 720)
        self.app.on_window_resized(1280)
        QApplication.processEvents()
        self.assertLessEqual(self.app.window.minimumSizeHint().width(), 1280)
        self.app.set_text_scale(100, save=False)
        self.assertEqual(self.app.panel_hide_below(), 1180)

    # ------------------------------------------------------------ 4.7
    def test_amostra_de_cor_de_cada_tema(self):
        combo = self.app.css_preset_combo
        for index in range(combo.count()):
            icon = combo.itemIcon(index)
            self.assertFalse(icon.isNull(), combo.itemText(index))
            expected = ui_theme.swatch_colors(self.app.backend.load_css_preset(combo.itemData(index)))[0]
            image = icon.pixmap(16).toImage()
            self.assertEqual(QColor(image.pixel(2, 2)).name(), expected, combo.itemText(index))


if __name__ == "__main__":
    unittest.main()
