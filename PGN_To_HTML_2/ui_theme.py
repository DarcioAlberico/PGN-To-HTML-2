# -*- coding: utf-8 -*-
"""Tokens do sistema de design da janela (docs/interface-grafica/01-spec.md, §5.1–5.3).

Dados puros, sem Qt: cores por esquema (claro e escuro), tipografia e espaço.
A folha QSS (build_stylesheet), os papeis do QPalette (palette_colors), as
variantes de botao (button_look) e o resto da aparencia do G4 tambem sao puros;
ui/appearance.py so os aplica no Qt.

USED_PAIRS lista cada par de cores usado de fato na janela, com o contraste
mínimo (WCAG 2.x: 4,5:1 para texto, 3:1 para borda, foco e componentes). O
teste mede todos os pares nos dois esquemas.
"""
import re
from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True)
class ColorScheme:
    name: str
    colors: MappingProxyType

    def __getitem__(self, token):
        return self.colors[token]


def _scheme(name, colors):
    return ColorScheme(name=name, colors=MappingProxyType(dict(colors)))


# Token: (claro, escuro). Valores da spec §5.1; os de realce (code.*, pgn.*)
# a spec só pedia ">= 4,5:1"; foram medidos no G0 (09-g0-portao.md).
_COLORS = {
    "bg.window": ("#F6F7F9", "#1B1F24"),
    "bg.surface": ("#FFFFFF", "#23282F"),
    "bg.subtle": ("#EEF1F5", "#2B313A"),
    "border.default": ("#D9DEE5", "#3A424D"),
    "border.control": ("#7A8493", "#7A8493"),
    "text.primary": ("#1B2430", "#E6EAF0"),
    "text.secondary": ("#5B6675", "#A9B3C1"),
    # A spec dizia #6B7480 (4,42:1 sobre bg.window, abaixo dos 4,5:1 que ela mesma pede).
    "text.disabled": ("#69727E", "#8C95A3"),
    "accent.bg": ("#1F5FBF", "#5B9BFF"),
    "accent.fg": ("#FFFFFF", "#0B1422"),
    # Hover e pressionado do botao primario e do de perigo (G4, 4.3; a spec nao tinha).
    "accent.bg.hover": ("#1A51A3", "#7AAEFF"),
    "accent.bg.pressed": ("#16448A", "#8AB8FF"),
    "accent.subtle": ("#E8F0FC", "#1E2D45"),
    "state.hover": ("#EEF1F5", "#2B313A"),
    "state.pressed": ("#E2E7EE", "#333A45"),
    "selection.bg": ("#CFE0FA", "#2C4A78"),
    "selection.bg.inactive": ("#E2E7EE", "#333A45"),
    "focus.ring": ("#1F5FBF", "#8AB8FF"),
    "focus.gap": ("#FFFFFF", "#1B1F24"),
    "success.fg": ("#1E7A46", "#5FD08F"),
    "success.bg": ("#E6F4EC", "#16301F"),
    "warning.fg": ("#6B4700", "#FFD27A"),
    "warning.bg": ("#FFF4D6", "#3A2E12"),
    "danger.fg": ("#A3261B", "#FF8A7F"),
    "danger.bg": ("#FDECEA", "#3D1A17"),
    "danger.bg.hover": ("#FAD9D5", "#4D211D"),
    "danger.bg.pressed": ("#F5C4BE", "#5C2823"),
    "tooltip.bg": ("#1B2430", "#E6EAF0"),
    "tooltip.fg": ("#FFFFFF", "#1B2430"),
    "editor.line.current": ("#F3F6FA", "#2A3038"),
    "editor.line.sync": ("#FFF1B8", "#4A3F14"),
    # Dentro de um resultado de Localizar o texto vai em text.primary: as cores de
    # realce não têm 4,5:1 sobre este fundo no escuro (decisão do G0).
    "editor.find.match": ("#FFE08A", "#6B5410"),
    "editor.gutter.fg": ("#6B7480", "#8C95A3"),
    "code.tag": ("#1D4ED8", "#82B1FF"),
    "code.attr": ("#9A4A00", "#F0B36B"),
    "code.value": ("#16733A", "#7DD89B"),
    "code.comment": ("#5B6675", "#A9B3C1"),
    "code.css.selector": ("#8A2C0E", "#F5A08B"),
    "code.css.property": ("#0B5F8A", "#6CC6F0"),
    "pgn.tag": ("#1D4ED8", "#82B1FF"),
    "pgn.comment": ("#5B6675", "#A9B3C1"),
    "pgn.nag": ("#A3261B", "#FF8A7F"),
    "pgn.moveno": ("#5B6675", "#A9B3C1"),
    "preview.desk": ("#9AA5B1", "#3A424D"),
    "preview.sync.outline": ("#B7791F", "#E0A43A"),
}

LIGHT = _scheme("claro", {token: values[0] for token, values in _COLORS.items()})
DARK = _scheme("escuro", {token: values[1] for token, values in _COLORS.items()})
SCHEMES = MappingProxyType({"light": LIGHT, "dark": DARK})

TEXT, NON_TEXT = 4.5, 3.0
_HIGHLIGHT = ("code.tag", "code.attr", "code.value", "code.comment", "code.css.selector", "code.css.property",
              "pgn.tag", "pgn.comment", "pgn.nag", "pgn.moveno")

# (frente, fundo, mínimo, uso). Só pares que a janela desenha de fato.
USED_PAIRS = (
    *(("text.primary", bg, TEXT, "texto") for bg in (
        "bg.window", "bg.surface", "bg.subtle", "accent.subtle", "state.hover", "state.pressed",
        "selection.bg", "selection.bg.inactive", "editor.line.current", "editor.line.sync", "editor.find.match")),
    *(("text.secondary", bg, TEXT, "rótulo, status, placeholder") for bg in ("bg.window", "bg.surface", "bg.subtle")),
    *(("text.disabled", bg, TEXT, "texto desabilitado legível") for bg in ("bg.window", "bg.surface")),
    ("editor.gutter.fg", "bg.surface", TEXT, "números de linha"),
    *(("accent.fg", bg, TEXT, "botão primário") for bg in ("accent.bg", "accent.bg.hover", "accent.bg.pressed")),
    *(("danger.fg", bg, TEXT, "botão de perigo") for bg in ("danger.bg.hover", "danger.bg.pressed")),
    ("success.fg", "success.bg", TEXT, "faixa de sucesso"),
    ("success.fg", "bg.surface", TEXT, "status de sucesso"),
    ("warning.fg", "warning.bg", TEXT, "faixa de aviso"),
    ("warning.fg", "bg.surface", TEXT, "status de aviso"),
    ("danger.fg", "danger.bg", TEXT, "faixa de erro"),
    ("danger.fg", "bg.surface", TEXT, "mensagem de erro do campo"),
    ("tooltip.fg", "tooltip.bg", TEXT, "dica"),
    *((token, bg, TEXT, "realce de sintaxe") for token in _HIGHLIGHT
      for bg in ("bg.surface", "editor.line.current", "editor.line.sync")),
    *(("border.control", bg, NON_TEXT, "borda de campo e botão") for bg in ("bg.window", "bg.surface", "bg.subtle")),
    *(("accent.bg", bg, NON_TEXT, "contorno do botão primário") for bg in ("bg.window", "bg.surface")),
    ("accent.bg", "accent.subtle", NON_TEXT, "barra lateral do item selecionado"),
    ("focus.ring", "focus.gap", NON_TEXT, "anel de foco duplo"),
    *(("focus.ring", bg, NON_TEXT, "anel de foco sobre o fundo") for bg in ("bg.window", "bg.surface")),
    ("focus.gap", "accent.bg", NON_TEXT, "anel de foco sobre o botão primário"),
    ("danger.fg", "bg.surface", NON_TEXT, "borda de campo com erro"),
    *(("preview.sync.outline", bg, NON_TEXT, "contorno do trecho sincronizado") for bg in ("bg.subtle", "bg.surface")),
)


def _relative_luminance(hex_color):
    channels = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(foreground, background):
    """Razão de contraste WCAG 2.x entre duas cores #RRGGBB (ordem indiferente)."""
    lighter, darker = sorted((_relative_luminance(foreground), _relative_luminance(background)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


# ---------------------------------------------------------------- tipografia (§5.2)

@dataclass(frozen=True)
class FontToken:
    families: tuple
    point_size: int
    weight: int = 400
    fixed_pitch: bool = False  # sem nenhuma das famílias, usar QFontDatabase.FixedFont


_UI_FAMILIES = ("Segoe UI Variable", "Segoe UI")
FONTS = MappingProxyType({
    "font.ui": FontToken(_UI_FAMILIES, 9),
    "font.ui.strong": FontToken(_UI_FAMILIES, 9, 600),
    "font.section": FontToken(_UI_FAMILIES, 9, 600),  # cor text.secondary, caixa de sentença
    "font.title": FontToken(_UI_FAMILIES, 12, 600),
    "font.code": FontToken(("Cascadia Mono", "Consolas"), 10, fixed_pitch=True),
})

# ---------------------------------------------------------------- espaço e forma (§5.3)

SPACING = (4, 8, 12, 16, 24)
REGION_MARGIN = 12
LABEL_GAP = 4
FIELD_GAP = 12
SECTION_GAP = 16
RADIUS_CONTROL = 6
RADIUS_ITEM = 4
FOCUS_GAP_PX = 1
FOCUS_RING_PX = 2
RADIUS_FOCUS = RADIUS_CONTROL + FOCUS_RING_PX  # concêntrico ao controle
CONTROL_PADDING_V = 6  # altura mínima = altura da fonte + 2 x 6, nunca fixa
MIN_TARGET_PX = 24

# ---------------------------------------------------------------- modo de cor (UI-RF-14, 4.2)

COLOR_MODES = (("system", "Seguir o &Windows"), ("light", "&Claro"), ("dark", "&Escuro"))


def resolve_scheme(mode, system_dark):
    """Chave do esquema ("light"/"dark") para o modo escolhido; desconhecido = seguir o Windows."""
    if mode in ("light", "dark"):
        return mode
    return "dark" if system_dark else "light"


# ---------------------------------------------------------------- tamanho do texto (§5.2, 4.6)

TEXT_SCALES = (100, 125, 150, 175, 200)


def scaled_point_size(base_points, percent):
    """Tamanho da fonte com o "Tamanho do texto da interface" (100-200%)."""
    return base_points * percent / 100


# ---------------------------------------------------------------- paleta (§5.1)

_PALETTE_ROLES = (
    ("all", "Window", "bg.window"),
    ("all", "WindowText", "text.primary"),
    ("all", "Base", "bg.surface"),
    ("all", "AlternateBase", "bg.subtle"),
    ("all", "Text", "text.primary"),
    ("all", "Button", "bg.surface"),
    ("all", "ButtonText", "text.primary"),
    ("all", "BrightText", "danger.fg"),
    ("all", "Highlight", "selection.bg"),
    ("all", "HighlightedText", "text.primary"),
    ("all", "PlaceholderText", "text.secondary"),
    ("all", "ToolTipBase", "tooltip.bg"),
    ("all", "ToolTipText", "tooltip.fg"),
    ("all", "Link", "accent.bg"),
    ("all", "LinkVisited", "accent.bg"),
    ("all", "Accent", "accent.bg"),
    ("all", "Mid", "border.control"),
    ("all", "Dark", "border.control"),
    ("all", "Midlight", "border.default"),
    ("all", "Light", "bg.surface"),
    ("all", "Shadow", "border.control"),
    ("Inactive", "Highlight", "selection.bg.inactive"),
    ("Disabled", "WindowText", "text.disabled"),
    ("Disabled", "Text", "text.disabled"),
    ("Disabled", "ButtonText", "text.disabled"),
    ("Disabled", "Highlight", "selection.bg.inactive"),
)


def palette_colors(scheme):
    """{(grupo, papel): cor} do QPalette; grupo "all" vale para os tres grupos antes dos especificos."""
    return {(group, role): scheme[token] for group, role, token in _PALETTE_ROLES}


# ---------------------------------------------------------------- componentes (§5.4, 4.3)

BUTTON_VARIANTS = ("primary", "secondary", "ghost", "danger", "chip")
BUTTON_STATES = ("normal", "hover", "pressed", "disabled")

# variante -> estado -> (fundo, texto, borda); None = transparente / sem borda.
_BUTTONS = {
    "primary": {"normal": ("accent.bg", "accent.fg", "accent.bg"),
                "hover": ("accent.bg.hover", "accent.fg", "accent.bg.hover"),
                "pressed": ("accent.bg.pressed", "accent.fg", "accent.bg.pressed")},
    "secondary": {"normal": ("bg.surface", "text.primary", "border.control"),
                  "hover": ("state.hover", "text.primary", "border.control"),
                  "pressed": ("state.pressed", "text.primary", "border.control")},
    "ghost": {"normal": (None, "text.primary", None),
              "hover": ("state.hover", "text.primary", None),
              "pressed": ("state.pressed", "text.primary", None)},
    "danger": {"normal": ("danger.bg", "danger.fg", "danger.fg"),
               "hover": ("danger.bg.hover", "danger.fg", "danger.fg"),
               "pressed": ("danger.bg.pressed", "danger.fg", "danger.fg")},
    "chip": {"normal": ("accent.subtle", "text.primary", "border.control"),
             "hover": ("state.hover", "text.primary", "border.control"),
             "pressed": ("state.pressed", "text.primary", "border.control")},
}
_DISABLED = {"ghost": (None, "text.disabled", None)}


def button_look(scheme, variant, state):
    """{"bg", "fg", "border"} de um botao numa variante e estado (cores do esquema ou None)."""
    if state == "disabled":
        tokens = _DISABLED.get(variant, ("bg.surface", "text.disabled", "border.default"))
    else:
        tokens = _BUTTONS[variant][state]
    return {key: (scheme[token] if token else None) for key, token in zip(("bg", "fg", "border"), tokens, strict=False)}


def _button_rule(selector, look, extra=""):
    background = look["bg"] or "transparent"
    border = f"1px solid {look['border']}" if look["border"] else "none"
    return f"{selector} {{ background: {background}; color: {look['fg']}; border: {border};{extra} }}\n"


_PSEUDO = {"normal": "", "hover": ":hover", "pressed": ":pressed", "disabled": ":disabled"}
_SHAPE = " border-radius: 6px; padding: 4px 10px;"
ARROW_NAMES = ("down", "up", "down_disabled", "up_disabled", "check")


def _buttons_sheet(colors):
    sheet = ""
    for state in BUTTON_STATES:
        pseudo = _PSEUDO[state]
        shape = _SHAPE if state == "normal" else ""
        sheet += _button_rule(f"QPushButton{pseudo}", button_look(colors, "secondary", state), shape)
        for variant in ("primary", "ghost", "danger", "chip"):
            weight = " font-weight: 600;" if variant in ("primary", "danger") and state == "normal" else ""
            sheet += _button_rule(f'QPushButton[variant="{variant}"]{pseudo}, QToolButton[variant="{variant}"]{pseudo}',
                                  button_look(colors, variant, state), shape + weight)
    # Ferramenta da barra sem variante: fantasma (so o fundo muda com o mouse).
    for state in BUTTON_STATES:
        look = button_look(colors, "ghost", state)
        extra = " border-radius: 6px; padding: 4px 8px;" if state == "normal" else ""
        sheet += _button_rule(f"QToolBar QToolButton{_PSEUDO[state]}", look, extra)
    sheet += f'QToolButton[variant="chip"] {{ border-left: 3px solid {colors["accent.bg"]}; }}\n'
    sheet += ('QToolButton[variant="section"], QToolButton[variant="section"]:hover {'
              ' border: none; background: transparent; padding: 2px 0px; }\n')
    return sheet


def _fields_sheet(colors, arrows):
    sheet = (
        f"QLineEdit, QSpinBox, QComboBox {{ background: {colors['bg.surface']}; color: {colors['text.primary']};"
        f" border: 1px solid {colors['border.control']}; border-radius: 6px; padding: 3px 5px;"
        f" selection-background-color: {colors['selection.bg']}; selection-color: {colors['text.primary']}; }}\n"
        f"QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{ color: {colors['text.disabled']};"
        f" background: {colors['bg.window']}; border-color: {colors['border.default']}; }}\n"
        f'QLineEdit[invalid="true"] {{ border: 2px solid {colors["danger.fg"]}; }}\n'
        f"QComboBox QAbstractItemView {{ background: {colors['bg.surface']}; color: {colors['text.primary']};"
        f" border: 1px solid {colors['border.control']}; selection-background-color: {colors['selection.bg']};"
        f" selection-color: {colors['text.primary']}; }}\n"
        f"QCheckBox::indicator, QRadioButton::indicator {{ width: 14px; height: 14px;"
        f" border: 1px solid {colors['border.control']}; background: {colors['bg.surface']}; }}\n"
        f"QCheckBox::indicator {{ border-radius: 3px; }}\n"
        f"QRadioButton::indicator {{ border-radius: 8px; }}\n"
        f"QCheckBox::indicator:checked {{ background: {colors['accent.bg']}; border-color: {colors['accent.bg']}; }}\n"
        f"QRadioButton::indicator:checked {{ border: 4px solid {colors['accent.bg']}; width: 8px; height: 8px; }}\n"
        f"QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {{ background: {colors['bg.window']};"
        f" border-color: {colors['border.default']}; }}\n"
    )
    if not arrows:
        return sheet
    return sheet + (
        "QComboBox { padding-right: 18px; }\n"
        "QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: center right; width: 16px; border: none; }\n"
        f"QComboBox::down-arrow {{ image: url({arrows['down']}); width: 12px; height: 12px; }}\n"
        f"QComboBox::down-arrow:disabled {{ image: url({arrows['down_disabled']}); }}\n"
        "QSpinBox { padding-right: 20px; }\n"
        "QSpinBox::up-button, QSpinBox::down-button { subcontrol-origin: border; width: 18px; border: none; background: transparent; }\n"
        "QSpinBox::up-button { subcontrol-position: top right; }\n"
        "QSpinBox::down-button { subcontrol-position: bottom right; }\n"
        f"QSpinBox::up-arrow {{ image: url({arrows['up']}); width: 10px; height: 10px; }}\n"
        f"QSpinBox::up-arrow:disabled {{ image: url({arrows['up_disabled']}); }}\n"
        f"QSpinBox::down-arrow {{ image: url({arrows['down']}); width: 10px; height: 10px; }}\n"
        f"QSpinBox::down-arrow:disabled {{ image: url({arrows['down_disabled']}); }}\n"
        "QToolButton::menu-button { border: none; width: 16px; }\n"
        f"QToolButton::menu-arrow {{ image: url({arrows['down']}); width: 10px; height: 10px; }}\n"
        f"QCheckBox::indicator:checked {{ image: url({arrows['check']}); }}\n"
    )


def build_stylesheet(scheme=None, arrows=None):
    """A folha unica da aplicacao (§5): botoes por variante e estado, campos com borda de
    controle (>= 3:1), mensagens por papel. arrows: {nome: caminho} das setas e do visto
    recoloridos (ARROW_NAMES); sem eles, as setas ficam as do estilo."""
    colors = scheme or LIGHT
    return (
        _buttons_sheet(colors)
        + _fields_sheet(colors, arrows)
        + f"QToolTip {{ background: {colors['tooltip.bg']}; color: {colors['tooltip.fg']};"
          f" border: 1px solid {colors['tooltip.bg']}; padding: 4px; }}\n"
        + f'QLabel[role="error"] {{ color: {colors["danger.fg"]}; }}\n'
        + f'QLabel[role="warning"] {{ color: {colors["warning.fg"]}; }}\n'
        + f'QLabel[role="success"] {{ color: {colors["success.fg"]}; }}\n'
        + f'QLabel[role="note"] {{ color: {colors["text.secondary"]}; }}\n'
        + f'QPushButton[swatch="custom"] {{ border: 2px solid {colors["text.primary"]}; }}\n'
        + f"QFrame#preview_banner {{ background: {colors['bg.subtle']}; border: 1px solid {colors['border.default']};"
          f" border-radius: 6px; }}\n"
    )


# ---------------------------------------------------------------- icones (§5.5, 4.5)

# Acao da barra -> icone Lucide (PGN_To_HTML_2/icons, licenca em THIRD_PARTY_NOTICES.md).
TOOLBAR_ICONS = MappingProxyType({
    "show_panel": "panel-left",
    "open_pgn": "folder-open",
    "generate": "play",
    "cancel": "circle-stop",
    "export": "download",
    "open_browser": "external-link",
})
ARROW_ICONS = MappingProxyType({"down": "chevron-down", "up": "chevron-up", "check": "check"})


def recolor_svg(svg_text, color):
    """O SVG do Lucide desenha com currentColor; aqui vira a cor do token."""
    return svg_text.replace("currentColor", color)


# ---------------------------------------------------------------- amostra do tema (4.7)

_BODY_RULE = re.compile(r"(?:^|[},])\s*body\s*\{([^}]*)\}")
_BACKGROUND = re.compile(r"background(?:-color)?\s*:\s*(#[0-9A-Fa-f]{6}\b|#[0-9A-Fa-f]{3}\b)")
_COLOR = re.compile(r"(?<![-\w])color\s*:\s*(#[0-9A-Fa-f]{6}\b|#[0-9A-Fa-f]{3}\b)")


def _resolve_variables(css_text):
    try:
        from . import css_vars
    except ImportError:
        import css_vars
    return css_vars.resolve(css_text)


def _full_hex(color):
    color = color.lower()
    return "#" + "".join(c * 2 for c in color[1:]) if len(color) == 4 else color


def swatch_colors(css_text):
    """(fundo, texto) da pagina num CSS de tema: o ultimo body que declara cada um vence.

    Desde o G5 (5.8) os temas usam variaveis (body { background: var(--book-bg) }): o CSS e
    resolvido antes da leitura."""
    background, text = "#ffffff", "#000000"
    for rule in _BODY_RULE.finditer(_resolve_variables(css_text)):
        found = _BACKGROUND.search(rule.group(1))
        if found:
            background = _full_hex(found.group(1))
        found = _COLOR.search(rule.group(1))
        if found:
            text = _full_hex(found.group(1))
    return background, text
