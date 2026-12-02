# -*- coding: utf-8 -*-
"""Tokens do sistema de design da janela (docs/interface-grafica/01-spec.md, §5.1–5.3).

Dados puros, sem Qt: cores por esquema (claro e escuro), tipografia e espaço.
O QPalette, a folha QSS e apply_appearance entram no G4 e leem daqui.

USED_PAIRS lista cada par de cores usado de fato na janela, com o contraste
mínimo (WCAG 2.x: 4,5:1 para texto, 3:1 para borda, foco e componentes). O
teste mede todos os pares nos dois esquemas.
"""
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
    ("accent.fg", "accent.bg", TEXT, "botão primário"),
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
