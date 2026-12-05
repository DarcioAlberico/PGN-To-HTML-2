# -*- coding: utf-8 -*-
"""Aparencia da janela (Interface Grafica G4): Fusion, paleta e folha unica a partir dos
tokens de ui_theme, modo de cor, alto contraste, anel de foco, icones e tamanho do texto.

As decisoes (cores, folha, variantes) sao puras em ui_theme; aqui so se aplica no Qt.
"""
import ctypes
import os
import sys
import tempfile

from PySide6.QtCore import QByteArray, QObject, QRectF, Qt
from PySide6.QtGui import QActionGroup, QColor, QGuiApplication, QIcon, QPainter, QPalette, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QFocusFrame, QLayout, QMenu, QMenuBar, QProxyStyle, QStyle

try:
    from .. import ui_theme
except ImportError:  # rodando como script: PGN_To_HTML_2 no sys.path
    import ui_theme

ICON_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "icons")
ICON_SIZES = (16, 20, 24, 32, 48)  # o QIcon escolhe pelo devicePixelRatio da tela
# Icone do programa (tools/make_icons.py): janela, barra de tarefas, executavel e atalhos.
PROGRAM_ICON = os.path.join(ICON_DIR, "programa.ico")
APP_USER_MODEL_ID = "DarcioAlberico.PGNToHTML"


def program_icon():
    return QIcon(PROGRAM_ICON)


def use_own_taskbar_button(frozen=None, platform=sys.platform, shell32=None):
    """Rodando pelo Python, o Windows agrupa a janela com o python.exe e mostra o icone dele na
    barra de tarefas; um AppUserModelID proprio da o icone do programa. O executavel ja tem o
    icone e nao recebe o ID: com ele, o atalho fixado e a janela aberta virariam dois botoes."""
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    if frozen or platform != "win32":
        return False
    shell32 = shell32 or ctypes.windll.shell32
    shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    return True
BASE_UI_POINTS = ui_theme.FONTS["font.ui"].point_size
BASE_CODE_POINTS = ui_theme.FONTS["font.code"].point_size
BOOK_PANEL_WIDTH = (240, 380)  # minimo e maximo do painel a 100% (ui/layout.py)
PANEL_HIDE_BELOW = 1180  # largura em que o painel se recolhe a 100% (ui/preview.py)
PREVIEW_TAB_BELOW = 980  # largura em que a previa vira aba a 100% (ui/preview.py)
PANEL_SLACK = 40  # px alem do minimo: alca do dock e margens


# ---------------------------------------------------------------- sistema

def system_high_contrast():
    """Alto contraste do Windows ligado (SPI_GETHIGHCONTRAST); fora do Windows, False."""
    if sys.platform != "win32":
        return False
    from ctypes import wintypes

    class HighContrast(ctypes.Structure):
        _fields_ = (("cbSize", wintypes.UINT), ("dwFlags", wintypes.DWORD), ("lpszDefaultScheme", wintypes.LPWSTR))

    info = HighContrast()
    info.cbSize = ctypes.sizeof(HighContrast)
    ok = ctypes.windll.user32.SystemParametersInfoW(0x0042, info.cbSize, ctypes.byref(info), 0)
    return bool(ok) and bool(info.dwFlags & 0x1)  # HCF_HIGHCONTRASTON


# ---------------------------------------------------------------- paleta e estilo

def build_palette(scheme):
    """QPalette com todos os papeis vindos dos tokens (ui_theme.palette_colors)."""
    palette = QPalette()
    entries = sorted(ui_theme.palette_colors(scheme).items(), key=lambda item: item[0][0] != "all")
    for (group, role), color in entries:
        role = getattr(QPalette.ColorRole, role)
        if group == "all":
            palette.setColor(role, QColor(color))
        else:
            palette.setColor(getattr(QPalette.ColorGroup, group), role, QColor(color))
    return palette


def draw_focus_ring(painter, rect, scheme):
    """Anel duplo (§5.1, R2-03): 1 px focus.gap colado ao controle e 2 px focus.ring por fora."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    ring = ui_theme.FOCUS_RING_PX
    painter.setPen(QPen(QColor(scheme["focus.ring"]), ring))
    outer = QRectF(rect).adjusted(ring / 2, ring / 2, -ring / 2, -ring / 2)
    painter.drawRoundedRect(outer, ui_theme.RADIUS_FOCUS - ring / 2, ui_theme.RADIUS_FOCUS - ring / 2)
    painter.setPen(QPen(QColor(scheme["focus.gap"]), ui_theme.FOCUS_GAP_PX))
    gap = ring + ui_theme.FOCUS_GAP_PX / 2
    inner = QRectF(rect).adjusted(gap, gap, -gap, -gap)
    painter.drawRoundedRect(inner, ui_theme.RADIUS_CONTROL + 0.5, ui_theme.RADIUS_CONTROL + 0.5)
    painter.restore()


class FocusRingStyle(QProxyStyle):
    """Fusion com o anel de foco duplo (4.4). O anel e desenhado uma vez, pelo QFocusFrame,
    por fora do controle; o retangulo de foco pontilhado do estilo fica desligado."""

    scheme = ui_theme.LIGHT

    def pixelMetric(self, metric, option=None, widget=None):
        if metric in (QStyle.PixelMetric.PM_FocusFrameHMargin, QStyle.PixelMetric.PM_FocusFrameVMargin):
            return ui_theme.FOCUS_RING_PX + ui_theme.FOCUS_GAP_PX
        return super().pixelMetric(metric, option, widget)

    def drawControl(self, element, option, painter, widget=None):
        if element == QStyle.ControlElement.CE_FocusFrame:
            draw_focus_ring(painter, option.rect, self.scheme)
            return
        super().drawControl(element, option, painter, widget)

    def drawPrimitive(self, element, option, painter, widget=None):
        if element == QStyle.PrimitiveElement.PE_FrameFocusRect:
            return
        super().drawPrimitive(element, option, painter, widget)


class FocusRing(QObject):
    """Mostra o anel no controle que recebeu o foco pelo teclado (Tab, atalho, F6), como o
    :focus-visible da web; foco por clique nao mostra. Um QFocusFrame so, que segue o foco."""

    def __init__(self, app):
        super().__init__(app)
        self.frame = QFocusFrame()
        self.frame.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.frame.hide()
        self.mouse_buttons = QGuiApplication.mouseButtons  # trocavel no teste
        app.focusChanged.connect(self.on_focus_changed)

    @staticmethod
    def eligible(widget):
        if widget is None or isinstance(widget, (QMenu, QMenuBar, QFocusFrame)):
            return False
        return widget.window().windowType() != Qt.WindowType.Popup

    def on_focus_changed(self, _old, new):
        if not self.eligible(new) or self.mouse_buttons() != Qt.MouseButton.NoButton:
            self.frame.setWidget(None)
            self.frame.hide()
            return
        self.frame.setWidget(new)
        self.frame.show()
        self.frame.raise_()


# ---------------------------------------------------------------- icones

def _render_svg(svg_text, size):
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg_text.encode("utf-8"))).render(painter)
    painter.end()
    return pixmap


def read_icon(name):
    with open(os.path.join(ICON_DIR, name + ".svg"), encoding="utf-8") as file_obj:
        return file_obj.read()


def make_icon(name, color, disabled_color=None):
    """Icone Lucide no traco da cor do token, em varios tamanhos (devicePixelRatio)."""
    svg = read_icon(name)
    icon = QIcon()
    for size in ICON_SIZES:
        icon.addPixmap(_render_svg(ui_theme.recolor_svg(svg, color), size), QIcon.Mode.Normal)
        if disabled_color:
            icon.addPixmap(_render_svg(ui_theme.recolor_svg(svg, disabled_color), size), QIcon.Mode.Disabled)
    return icon


_ARROW_DIR = None


def arrow_files(scheme):
    """Setas e visto da folha (QSS so aceita arquivo): SVG recolorido por esquema, numa pasta
    temporaria do processo. {nome: caminho com barras normais}."""
    global _ARROW_DIR
    if _ARROW_DIR is None:
        _ARROW_DIR = tempfile.TemporaryDirectory(prefix="pgn_setas_")
    colors = {"down": scheme["text.primary"], "up": scheme["text.primary"],
              "down_disabled": scheme["text.disabled"], "up_disabled": scheme["text.disabled"],
              "check": scheme["accent.fg"]}
    paths = {}
    for name in ui_theme.ARROW_NAMES:
        icon = ui_theme.ARROW_ICONS[name.replace("_disabled", "")]
        path = os.path.join(_ARROW_DIR.name, f"{scheme.name}-{name}.svg")
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as file_obj:
                file_obj.write(ui_theme.recolor_svg(read_icon(icon), colors[name]))
        paths[name] = path.replace(os.sep, "/")
    return paths


# ---------------------------------------------------------------- aplicar

_FOCUS_STYLE = None  # com folha ativa, app.style() devolve o invólucro interno do Qt, nao este


def focus_style():
    """O estilo da aplicacao (Fusion com o anel de foco), criado uma vez."""
    global _FOCUS_STYLE
    if _FOCUS_STYLE is None:
        _FOCUS_STYLE = FocusRingStyle("Fusion")
    return _FOCUS_STYLE


def apply_appearance(app, mode="system", high_contrast=None):
    """Aplica o modo de cor na ordem que funciona (§5, R3-05): esquema do Qt -> paleta ->
    folha de novo. Com alto contraste do Windows, nada proprio: fica o tema do sistema.
    Devolve o ColorScheme aplicado, ou None com alto contraste."""
    if system_high_contrast() if high_contrast is None else high_contrast:
        app.styleHints().unsetColorScheme()
        app.setStyleSheet("")
        app.setPalette(app.style().standardPalette())
        return None
    if _FOCUS_STYLE is None:
        app.setStyle(focus_style())
    hints = app.styleHints()
    if mode in ("light", "dark"):
        hints.setColorScheme(Qt.ColorScheme.Dark if mode == "dark" else Qt.ColorScheme.Light)
    else:
        hints.unsetColorScheme()
    key = ui_theme.resolve_scheme(mode, hints.colorScheme() == Qt.ColorScheme.Dark)
    scheme = ui_theme.SCHEMES[key]
    focus_style().scheme = scheme
    app.setPalette(build_palette(scheme))
    app.setStyleSheet(ui_theme.build_stylesheet(scheme, arrow_files(scheme)))
    return scheme


def apply_text_scale(app, percent):
    """Tamanho do texto da interface (§5.2): o Qt nao aplica o do Windows a apps Win32."""
    font = app.font()
    font.setPointSizeF(ui_theme.scaled_point_size(BASE_UI_POINTS, percent))
    app.setFont(font)
    # Com folha ativa, o Qt fixa a fonte de cada widget ao polir: sem repolir, o painel do
    # livro, a previa e a barra de status ficavam em 9 pt.
    sheet = app.styleSheet()
    if sheet:
        app.setStyleSheet(sheet)


# ---------------------------------------------------------------- na janela

class AppearanceMixin:
    """Menu Ver > Modo de cor e Tamanho do texto; reaplica icones, realce e marcas na troca."""

    ui_scheme = ui_theme.LIGHT

    def _build_appearance(self):
        self.focus_ring = FocusRing(self.qt_app)
        menu = self.menus["view"]
        menu.addSeparator()
        self.color_mode_actions = self._choice_menu(menu.addMenu("&Modo de cor"), ui_theme.COLOR_MODES,
                                                    "color_mode", self.set_color_mode)
        sizes = tuple((value, f"&{value}%" if value == 100 else f"{value}%") for value in ui_theme.TEXT_SCALES)
        self.text_scale_actions = self._choice_menu(menu.addMenu("&Tamanho do texto"), sizes,
                                                    "text_scale", self.set_text_scale)
        self.qt_app.styleHints().colorSchemeChanged.connect(self.on_system_scheme_changed)
        self.toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        # O Exportar e um widget a parte na barra: nao herda o estilo da barra (ficava so o icone).
        self.export_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.set_text_scale(self.user_settings.get("ui_text_scale", 100), save=False)
        self.set_color_mode(self.user_settings.get("color_mode", "system"), save=False)

    def _choice_menu(self, menu, choices, name, handler):
        group = QActionGroup(self.window)
        actions = {}
        for value, label in choices:
            action = menu.addAction(label)
            action.setObjectName(f"action_{name}_{value}")
            action.setCheckable(True)
            group.addAction(action)
            action.triggered.connect(lambda _checked=False, v=value: handler(v))
            actions[value] = action
        return actions

    def set_color_mode(self, mode, save=True):
        self.user_settings["color_mode"] = mode
        self.color_mode_actions[mode].setChecked(True)
        scheme = apply_appearance(self.qt_app, mode)
        self.ui_scheme = scheme or ui_theme.LIGHT
        self.refresh_scheme_dependents()
        if save:
            self.save_user_settings()

    def on_system_scheme_changed(self, *_args):
        if self.user_settings.get("color_mode", "system") == "system":
            self.set_color_mode("system", save=False)

    def set_text_scale(self, percent, save=True):
        self.user_settings["ui_text_scale"] = percent
        self.text_scale_actions[percent].setChecked(True)
        apply_text_scale(self.qt_app, percent)
        code_points = ui_theme.scaled_point_size(BASE_CODE_POINTS, percent)
        for editor in (self.txt_pgn, self.txt_html, self.txt_css):
            font = editor.font()
            font.setPointSizeF(code_points)
            editor.setFont(font)
        self.fit_book_panel()
        if save:
            self.save_user_settings()

    _panel_hide_below = PANEL_HIDE_BELOW
    _preview_tab_below = PREVIEW_TAB_BELOW

    def fit_book_panel(self):
        """Com o tamanho do texto: o painel cabe inteiro na largura (sem rolagem de lado) e o
        ponto em que ele se recolhe passa a ser o que o painel aberto e o resto pedem de fato,
        para o painel nunca forçar a janela a crescer. Medido uma vez aqui, nao a cada resize."""
        # Antes de mostrar, os layouts guardam as medidas da fonte antiga: refazer e medir.
        self.window.ensurePolished()
        for layout in self.window.findChildren(QLayout):
            layout.invalidate()
        scroll = self.book_panel.widget()
        needed = scroll.widget().minimumSizeHint().width() + scroll.verticalScrollBar().sizeHint().width()
        scroll.setMinimumWidth(max(BOOK_PANEL_WIDTH[0], needed))
        scroll.setMaximumWidth(max(BOOK_PANEL_WIDTH[1], needed))
        if self.user_settings.get("ui_text_scale", 100) == 100:
            self._preview_tab_below, self._panel_hide_below = PREVIEW_TAB_BELOW, PANEL_HIDE_BELOW  # os do G2
        else:
            # Fonte e previa lado a lado, mais a alca do divisor; o painel soma a largura dele.
            side = (self.left_tabs.minimumSizeHint().width() + self.viewer_tab.minimumSizeHint().width()
                    + self.splitter.handleWidth() + PANEL_SLACK)
            self._preview_tab_below = max(PREVIEW_TAB_BELOW, side)
            self._panel_hide_below = max(PANEL_HIDE_BELOW, side + scroll.minimumWidth())
        self.on_window_resized(self.window.width())

    def panel_hide_below(self):
        """Largura abaixo da qual o painel do livro se recolhe (ui/preview.on_window_resized)."""
        return self._panel_hide_below

    def preview_tab_below(self):
        """Largura abaixo da qual a previa sai do lado e vira aba (ui/preview.on_window_resized)."""
        return self._preview_tab_below

    def refresh_scheme_dependents(self):
        """O que nao vem da paleta nem da folha: icones, realce do HTML, marcas no PGN, amostras."""
        self.refresh_icons()
        self.html_highlighter.set_scheme(self.ui_scheme)
        self.pgn_highlighter.set_scheme(self.ui_scheme)
        for editor in (self.txt_pgn, self.txt_html, self.txt_css):
            editor.set_scheme(self.ui_scheme)
        self.mark_problem_lines()
        self.refresh_theme_swatches()

    def refresh_icons(self):
        colors = self.ui_scheme
        plain = (colors["text.primary"], colors["text.disabled"])
        icons = ui_theme.TOOLBAR_ICONS
        self.toolbar_show_panel.setIcon(make_icon(icons["show_panel"], *plain))
        self.actions["open_pgn"].setIcon(make_icon(icons["open_pgn"], *plain))
        self.actions["generate"].setIcon(make_icon(icons["generate"], *plain))
        self.actions["cancel"].setIcon(make_icon(icons["cancel"], *plain))
        self.toolbar_generate.setIcon(make_icon(icons["generate"], colors["accent.fg"], colors["text.disabled"]))
        self.toolbar_cancel.setIcon(make_icon(icons["cancel"], colors["danger.fg"], colors["text.disabled"]))
        export_icon = make_icon(icons["export"], *plain)
        for action_id in ("export_html", "export_epub", "export_docx", "export_pdf"):
            self.actions[action_id].setIcon(export_icon)
        self.actions["open_browser"].setIcon(make_icon(icons["open_browser"], *plain))
        if hasattr(self, "find_buttons"):  # setas da busca (UI-RF-09)
            self.find_buttons[0].setIcon(make_icon(ui_theme.ARROW_ICONS["up"], *plain))
            self.find_buttons[1].setIcon(make_icon(ui_theme.ARROW_ICONS["down"], *plain))

    def refresh_theme_swatches(self):
        """Amostra de cor de cada tema no combo (4.7): fundo e texto da pagina do tema."""
        combo = self.css_preset_combo
        for index in range(combo.count()):
            background, text = ui_theme.swatch_colors(self.backend.load_css_preset(combo.itemData(index)))
            combo.setItemIcon(index, QIcon(swatch_pixmap(background, text, self.ui_scheme["border.control"])))


def swatch_pixmap(background, text, border, size=16):
    """Quadrado com o fundo do tema, borda de controle e um traco na cor do texto."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setPen(QPen(QColor(border), 1))
    painter.setBrush(QColor(background))
    painter.drawRect(0, 0, size - 1, size - 1)
    painter.fillRect(4, size // 2 - 1, size - 8, 2, QColor(text))
    painter.end()
    return pixmap
