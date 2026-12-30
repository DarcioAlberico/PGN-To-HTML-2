# -*- coding: utf-8 -*-
"""Capa do livro: catalogo de modelos e desenho em SVG (sem Qt).

Um modelo de capa e a combinacao de um *layout* (onde fica cada coisa), uma
*paleta* (cores) e uma *tipografia*. O catalogo e o produto cartesiano dos
tres, ordenado para que os primeiros modelos ja mostrem todos os layouts com
paletas diferentes. O usuario escolhe um modelo e pode trocar cores, fonte,
tamanho e alinhamento do titulo e importar uma imagem (CoverSettings).

Titulo e autor sao obrigatorios para montar uma capa (cover_errors); editora
e subtitulo sao opcionais.

O SVG usa so o que o QtSvg (SVG Tiny 1.2) e os navegadores desenham igual:
retangulos, caminhos, texto, gradiente linear, transform e <image> com data
URI ja recortada no tamanho da caixa (Pillow), sem preserveAspectRatio.
"""
import base64
import html
import math
import io
import os
import re
from dataclasses import asdict, dataclass, fields, replace
from functools import lru_cache

import chess.svg

try:
    from . import plain_text
    from .text_find import fold as _fold
except ImportError:  # rodando como script: PGN_To_HTML_2 no sys.path
    import plain_text
    from text_find import fold as _fold

WIDTH, HEIGHT = 1200, 1697  # proporcao do A4 (1:raiz de 2): a capa ocupa a folha inteira
DY = HEIGHT - 1800  # os layouts nasceram em 1200 x 1800; o que fica no pe da pagina sobe DY
BOTTOM_LIMIT = HEIGHT - 24  # nenhum texto passa daqui (pe da folha)
MARGIN = 100

TITLE_REQUIRED = "Informe o título do livro."
AUTHOR_REQUIRED = "Informe o autor do livro."


# ----------------------------------------------------------------- dados


@dataclass(frozen=True)
class Palette:
    id: str
    name: str
    bg: str  # fundo
    fg: str  # texto sobre o fundo (contraste AA)
    accent: str  # faixas, blocos, molduras
    on_accent: str  # texto sobre accent (contraste AA)
    light: str  # casa clara (decorativa)
    dark: str  # casa escura (decorativa)
    muted: str  # subtitulo e editora sobre o fundo (contraste AA)


@dataclass(frozen=True)
class TypePair:
    id: str
    name: str
    title_family: str
    body_family: str
    title_weight: str = "700"
    uppercase: bool = False
    italic: bool = False
    width_factor: float = 0.56  # largura media de um caractere, em em


@dataclass(frozen=True)
class Layout:
    id: str
    name: str
    draw: object  # funcao(canvas) -> None
    uses_image: bool = False


@dataclass(frozen=True)
class CoverTemplate:
    layout: Layout
    palette: Palette
    typepair: TypePair

    @property
    def id(self):
        return f"{self.layout.id}.{self.palette.id}.{self.typepair.id}"

    @property
    def name(self):
        return f"{self.layout.name} · {self.palette.name} · {self.typepair.name}"


@dataclass(frozen=True)
class CoverText:
    title: str
    author: str
    subtitle: str = ""
    publisher: str = ""

    @classmethod
    def from_info(cls, info):
        return cls(
            title=(info.title or "").strip(),
            author=(info.author or "").strip(),
            subtitle=(getattr(info, "subtitle", "") or "").strip(),
            publisher=(getattr(info, "publisher", "") or "").strip(),
        )


ALIGNMENTS = ("", "left", "center", "right")  # "" = o do layout


@dataclass
class CoverSettings:
    """Escolhas do usuario sobre um modelo; vazio = o valor do modelo."""

    template_id: str = ""
    image_path: str = ""
    bg: str = ""
    fg: str = ""
    accent: str = ""
    title_family: str = ""
    title_scale: float = 1.0
    align: str = ""
    overlay: float = 0.55  # escurecimento da imagem sob o texto (0 a 0,9)
    show_text: bool = True
    # Ponto da foto que fica dentro do recorte (0 = borda esquerda/topo, 1 = direita/base). Antes o
    # recorte era sempre pelo centro e podia cortar o assunto da foto.
    focus_x: float = 0.5
    focus_y: float = 0.5
    # Capa completa para grafica (cover_spread): contracapa e lombada.
    back_text: str = ""  # sinopse
    isbn: str = ""  # como o usuario digitou (com hifens)
    pages: float = 0.0  # 0 = nao informado
    paper: str = "offset75"
    spine_mm: float = 0.0  # 0 = estimar pelas paginas e o papel
    back_color: str = ""  # contracapa: "bg", "accent" ou "" (a cor que domina a frente)

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        """Le as preferencias gravadas; valores invalidos voltam ao padrao."""
        if not isinstance(data, dict):
            return None
        settings = cls()
        for item in fields(cls):
            default = getattr(settings, item.name)
            setattr(settings, item.name, _coerce(data.get(item.name, default), default))
        settings.title_scale = min(max(settings.title_scale, 0.5), 1.6)
        settings.overlay = min(max(settings.overlay, 0.0), 0.9)
        settings.focus_x = min(max(settings.focus_x, 0.0), 1.0)
        settings.focus_y = min(max(settings.focus_y, 0.0), 1.0)
        settings.pages = float(min(max(round(settings.pages), 0), 5000))
        settings.spine_mm = min(max(settings.spine_mm, 0.0), 80.0)
        if settings.back_color not in ("", "bg", "accent"):
            settings.back_color = ""
        for name in ("bg", "fg", "accent"):
            if getattr(settings, name) and not is_color(getattr(settings, name)):
                setattr(settings, name, "")
        if settings.align not in ALIGNMENTS:
            settings.align = ""
        if get_template(settings.template_id) is None:
            settings.template_id = default_template_id()
        return settings


def _coerce(value, default):
    """value com o tipo de default (bool, float ou str); sem conversao possivel, default."""
    if isinstance(default, bool):
        return bool(value)
    if isinstance(default, float):
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError):
            return default
        return number if math.isfinite(number) else default
    return value if isinstance(value, str) else default


def is_color(value):
    return bool(re.fullmatch(r"#[0-9A-Fa-f]{6}", value or ""))


def cover_errors(title, author):
    """Campos obrigatorios da capa que faltam: {campo: mensagem}."""
    errors = {}
    if not (title or "").strip():
        errors["title"] = TITLE_REQUIRED
    if not (author or "").strip():
        errors["author"] = AUTHOR_REQUIRED
    return errors


def alt_text(text):
    parts = [f"Capa: {text.title}"]
    if text.subtitle:
        parts.append(text.subtitle)
    parts.append(f"de {text.author}")
    if text.publisher:
        parts.append(text.publisher)
    return ", ".join(parts)


# ----------------------------------------------------------------- contraste (WCAG 2.2)


def _channel(value):
    value /= 255
    return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4


def luminance(color):
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast(color_a, color_b):
    high, low = sorted((luminance(color_a), luminance(color_b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def readable_on(color):
    """Preto ou branco, o que contrastar mais com color."""
    return "#FFFFFF" if contrast("#FFFFFF", color) >= contrast("#111111", color) else "#111111"


def legible_on(background, candidates, minimum=4.5):
    """A cor de candidates que mais contrasta com background; abaixo do minimo, preto ou branco.

    As casas claras e escuras sao decorativas e nem sempre contrastam entre si
    (a auditoria do FigCraft achou letras a-h a 2,3:1 sobre as colunas)."""
    best = max(candidates, key=lambda color: contrast(color, background))
    return best if contrast(best, background) >= minimum else readable_on(background)


# ----------------------------------------------------------------- catalogo

PALETTES = (
    Palette("marfim", "Ébano e marfim", "#F5F0E6", "#1C1A17", "#1C1A17", "#F5F0E6", "#EDE3CF", "#2B2620", "#5A5246"),
    Palette("torneio", "Verde de torneio", "#F3F1E7", "#1F3A2B", "#2E5E43", "#FFFFFF", "#EEEED2", "#769656", "#4A5A4F"),
    Palette("marinho", "Azul-marinho e ouro", "#14213D", "#F4EBD0", "#C9A227", "#14213D", "#E5D3A1", "#24375E", "#C9B98A"),
    Palette("vinho", "Vinho e creme", "#5B1A2B", "#F8EBD8", "#E8C07D", "#3A0F1B", "#F3DFC1", "#7A2A3E", "#E7C9B5"),
    Palette("grafite", "Grafite e coral", "#22252A", "#F2F2F2", "#E0533D", "#16181C", "#3A3F47", "#2C3036", "#B8BDC6"),
    Palette("sepia", "Sépia antigo", "#EADBC0", "#3B2A1A", "#7A4E2D", "#FBF3E4", "#F2E6CF", "#B58863", "#6B513A"),
    Palette("areia", "Areia e ferrugem", "#E9E2D4", "#2D2A26", "#A4522A", "#FFFFFF", "#F3EDE2", "#8C7B66", "#5E574D"),
    Palette("floresta", "Floresta", "#1E3B2F", "#EEF3E8", "#A7C957", "#14261E", "#C9DDB0", "#2D5443", "#B9CDB0"),
    Palette("oceano", "Oceano", "#E8F1F5", "#0E2A3B", "#0B5D7A", "#FFFFFF", "#CFE3EC", "#2F7FA0", "#3C5A6B"),
    Palette("terracota", "Terracota", "#F6E9DF", "#3D1F12", "#B34A26", "#FFFFFF", "#F0D5C2", "#C4693F", "#6E4330"),
    Palette("lavanda", "Lavanda", "#EFEAF6", "#2A1E44", "#5B3E96", "#FFFFFF", "#DDD3EE", "#8E79B9", "#55467A"),
    Palette("noite", "Noite e âmbar", "#0F1020", "#E9E6FF", "#F2C14E", "#1A1426", "#2A2C4A", "#1B1D36", "#B3AFD6"),
    Palette("papel", "Papel e tinta", "#FFFFFF", "#111111", "#D7263D", "#FFFFFF", "#EEEEEE", "#222222", "#555555"),
    Palette("madeira", "Madeira", "#F0D9B5", "#2B1B0E", "#B58863", "#1E120A", "#F0D9B5", "#B58863", "#5C3F26"),
)

TYPEPAIRS = (
    TypePair("classica", "Serifa clássica", "Georgia, 'Times New Roman', serif", "Georgia, 'Times New Roman', serif",
             width_factor=0.56),
    TypePair("elegante", "Elegante", "'Palatino Linotype', 'Book Antiqua', Palatino, serif",
             "'Palatino Linotype', 'Book Antiqua', Palatino, serif", title_weight="400", italic=True,
             width_factor=0.5),
    TypePair("moderna", "Moderna", "'Segoe UI', 'Helvetica Neue', Arial, sans-serif",
             "'Segoe UI', 'Helvetica Neue', Arial, sans-serif", width_factor=0.56),
    TypePair("impacto", "Impacto", "Impact, 'Arial Narrow', sans-serif", "'Segoe UI', Arial, sans-serif",
             title_weight="400", uppercase=True, width_factor=0.62),
    TypePair("editorial", "Editorial", "Georgia, 'Times New Roman', serif", "'Trebuchet MS', 'Segoe UI', sans-serif",
             uppercase=True, width_factor=0.76),
)

# Fontes oferecidas no editor (as de TYPEPAIRS e outras comuns no Windows).
TITLE_FONTS = (
    "Georgia", "Palatino Linotype", "Book Antiqua", "Times New Roman", "Cambria", "Garamond",
    "Segoe UI", "Arial", "Arial Black", "Trebuchet MS", "Verdana", "Tahoma", "Impact", "Century Gothic",
    "Franklin Gothic Medium", "Bookman Old Style", "Constantia", "Calibri",
)


# ----------------------------------------------------------------- pecas e imagens


def _piece_markup(symbol, fill, detail):
    """Peca do python-chess (45 x 45) recolorida: fill no corpo, detail nos tracos claros."""
    markup = chess.svg.PIECES[symbol.lower()]  # pecas pretas: corpo cheio, detalhes claros
    markup = re.sub(r'\s(id|class)="[^"]*"', "", markup)
    # Em dois passos: se fill for branco, a segunda troca nao pode pega-lo.
    markup = re.sub(r"#000000\b|#000\b", "@FILL@", markup)
    markup = re.sub(r"#ffffff\b|#fff\b", "@DETAIL@", markup, flags=re.IGNORECASE)
    return markup.replace("@FILL@", fill).replace("@DETAIL@", detail)


def piece(symbol, x, y, size, fill, detail, opacity=1.0):
    scale = size / 45
    opacity_attr = f' opacity="{opacity:.2f}"' if opacity < 1 else ""
    return (f'<g transform="translate({x:.1f},{y:.1f}) scale({scale:.4f})"{opacity_attr}>'
            f"{_piece_markup(symbol, fill, detail)}</g>")


@lru_cache(maxsize=64)
def _image_data_uri(path, mtime, box_w, box_h, focus):
    from PIL import Image, ImageOps

    with Image.open(path) as image:
        image = ImageOps.exif_transpose(image)
        if image.mode.startswith("I"):  # cinza de 16 bits: convert("RGB") cortaria tudo em branco
            image = image.convert("I").point(lambda value: value * (1 / 256)).convert("L")
        image = image.convert("RGB")
        fitted = ImageOps.fit(image, (box_w, box_h), method=Image.Resampling.LANCZOS, centering=focus)
    buffer = io.BytesIO()
    fitted.save(buffer, format="JPEG", quality=88, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def image_data_uri(path, box_w, box_h, focus=(0.5, 0.5)):
    """Imagem recortada (como object-fit: cover) no tamanho da caixa, ou "" se nao abrir.

    focus: ponto (x, y) da imagem, de 0 a 1, que o recorte mantem (como object-position)."""
    focus = tuple(round(min(max(float(value), 0.0), 1.0), 2) for value in focus)
    from PIL import Image

    try:
        return _image_data_uri(os.path.abspath(path), os.path.getmtime(path), int(box_w), int(box_h), focus)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):  # SyntaxError: PNG corrompido
        return ""


def check_image(path):
    """Mensagem de erro se o arquivo nao e uma imagem legivel; "" se esta tudo bem."""
    if not os.path.isfile(path):
        return "Arquivo de imagem não encontrado."
    from PIL import Image

    try:
        with Image.open(path) as image:
            image.load()  # verify() aceita JPEG cortado ao meio
    except Image.DecompressionBombError:
        return "A imagem é grande demais. Reduza-a antes de usar na capa."
    except Exception:  # Pillow levanta varios tipos para arquivo invalido
        return "Não foi possível abrir a imagem (use PNG, JPEG, WEBP, BMP ou GIF)."
    return ""


# ----------------------------------------------------------------- texto


def _clean(text):
    return plain_text.clean(text).strip()


# Medidor de texto: (texto, familias CSS, tamanho em px, peso, italico) -> largura em px.
# cover.py nao depende do Qt; cover_raster registra um que mede com a fonte de verdade (a mesma
# que desenha a capa). Sem medidor, vale a estimativa por caractere (largura media da tipografia).
_text_measurer = None


def set_text_measurer(measurer):
    """Registra (ou tira, com None) o medidor de texto usado na quebra de linhas."""
    global _text_measurer
    _text_measurer = measurer


def text_measure(family, weight="400", italic=False, factor=0.56, letter_spacing=0.0):
    """Funcao (texto, tamanho) -> largura, com o medidor registrado ou a estimativa.

    letter_spacing: fracao do tamanho somada a cada caractere (o SVG usa letter-spacing)."""
    def measure(text, size):
        extra = letter_spacing * size * len(text)
        if _text_measurer is not None:
            return _text_measurer(text, family, size, weight, italic) + extra
        return len(text) * size * factor + extra

    return measure


def wrap_measured(text, width, size, measure):
    """Quebra gulosa por palavras, pela largura medida."""
    lines, current = [], ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if current and measure(candidate, size) > width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def fit_text(text, width, size, factor, max_lines, min_size=28, measure=None):
    """(tamanho, linhas) com o maior tamanho <= size em que o texto cabe em max_lines.

    measure: funcao (texto, tamanho) -> largura (text_measure); sem ela, a estimativa por
    caractere com factor (largura media de um caractere, em em)."""
    measure = measure or (lambda line, at: len(line) * at * factor)
    while True:
        lines = wrap_measured(text, width, size, measure)
        if len(lines) <= max_lines and all(measure(line, size) <= width for line in lines):
            return size, lines
        if size <= min_size:
            return size, _truncated(lines, max_lines, width, size, measure)
        size = max(min_size, size * 0.92)


def _truncated(lines, max_lines, width, size, measure):
    """No tamanho minimo: a linha larga demais perde letras e ganha reticencias (sobra ao menos uma
    letra), e a ultima tambem as ganha quando houve linhas que nao couberam."""
    kept = [_cut_line(line, width, size, measure) for line in lines[:max_lines]]
    if len(lines) > max_lines and not kept[-1].endswith("…"):
        kept[-1] = _cut_line(kept[-1], width, size, measure, always=True)
    return kept


def _cut_line(line, width, size, measure, always=False):
    if not always and measure(line, size) <= width:
        return line
    while len(line) > 1 and measure(line + "…", size) > width:
        line = line[:-1]
    return line.rstrip(" ,;:") + "…"


def resolve_palette(template, settings):
    """Paleta do modelo com as cores do usuario; texto sobre destaque sempre legivel."""
    overrides = {name: getattr(settings, name) for name in ("bg", "fg", "accent") if getattr(settings, name)}
    palette = replace(template.palette, **overrides)
    if "accent" in overrides:
        palette = replace(palette, on_accent=readable_on(palette.accent))
    if "bg" in overrides and "fg" not in overrides and contrast(palette.fg, palette.bg) < 4.5:
        palette = replace(palette, fg=readable_on(palette.bg))
    if "bg" in overrides or "fg" in overrides:
        palette = replace(palette, muted=palette.fg)
    return palette


class Canvas:
    """Area de desenho de uma capa: paleta e fontes ja com as escolhas do usuario."""

    def __init__(self, template, settings, text):
        self.template = template
        self.settings = settings
        self.text = CoverText(*(_clean(value) for value in (text.title, text.author, text.subtitle, text.publisher)))
        self.p = resolve_palette(template, settings)
        self.t = template.typepair
        self.title_family = (f"'{settings.title_family}', {self.t.title_family}"
                             if settings.title_family else self.t.title_family)
        self.parts = []
        self.lowest_text = 0.0  # pe do texto mais baixo (linha de base + descendente)
        self.bottom_limit = BOTTOM_LIMIT  # o layout aperta quando tem moldura embaixo
        self.defs = []

    # -- primitivas
    def add(self, markup):
        self.parts.append(markup)

    def rect(self, x, y, w, h, fill, opacity=1.0, stroke=None, stroke_width=0, rx=0):
        attrs = f'x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{fill}"'
        if opacity < 1:
            attrs += f' fill-opacity="{opacity:.2f}"'
        if stroke:
            attrs += f' stroke="{stroke}" stroke-width="{stroke_width}"'
        if rx:
            attrs += f' rx="{rx}"'
        self.add(f"<rect {attrs}/>")

    def frame(self, x, y, w, h, color, width):
        self.rect(x, y, w, h, "none", stroke=color, stroke_width=width)

    def line(self, x1, y1, x2, y2, color, width, opacity=1.0):
        extra = f' stroke-opacity="{opacity:.2f}"' if opacity < 1 else ""
        self.add(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" '
                 f'stroke-width="{width}"{extra}/>')

    def gradient(self, gid, stops, vertical=True):
        coords = 'x1="0" y1="0" x2="0" y2="1"' if vertical else 'x1="0" y1="0" x2="1" y2="1"'
        stop_tags = "".join(
            f'<stop offset="{offset}" stop-color="{color}" stop-opacity="{opacity:.2f}"/>'
            for offset, color, opacity in stops
        )
        self.defs.append(f'<linearGradient id="{gid}" {coords}>{stop_tags}</linearGradient>')
        return f"url(#{gid})"

    def board(self, x, y, cols, rows, square, light=None, dark=None, opacity=1.0, start_dark=False):
        light, dark = light or self.p.light, dark or self.p.dark
        group = [f'<g opacity="{opacity:.2f}">' if opacity < 1 else "<g>"]
        for row in range(rows):
            for col in range(cols):
                is_dark = (row + col + start_dark) % 2 == 1
                color = dark if is_dark else light
                if color != "none":
                    group.append(f'<rect x="{x + col * square:.1f}" y="{y + row * square:.1f}" '
                                 f'width="{square:.1f}" height="{square:.1f}" fill="{color}"/>')
        group.append("</g>")
        self.add("".join(group))

    def piece(self, symbol, x, y, size, fill, detail=None, opacity=1.0):
        self.add(piece(symbol, x, y, size, fill, detail or self.p.bg, opacity))

    def image(self, x, y, w, h):
        """Imagem do usuario na caixa; sem imagem, um fundo de exemplo."""
        focus = (self.settings.focus_x, self.settings.focus_y)
        uri = image_data_uri(self.settings.image_path, w, h, focus) if self.settings.image_path else ""
        if uri:
            self.add(f'<image x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" xlink:href="{uri}"/>')
            return
        fill = self.gradient(f"ph{len(self.defs)}", [(0, self.p.dark, 1), (1, self.p.accent, 1)], vertical=False)
        self.rect(x, y, w, h, fill)
        size = min(w, h) * 0.7
        self.piece("n", x + (w - size) / 2, y + (h - size) / 2, size, self.p.light, self.p.dark, opacity=0.35)

    # -- texto
    def _anchor(self, x, width, default):
        align = self.settings.align or default
        return {"left": (x, "start"), "right": (x + width, "end")}.get(align, (x + width / 2, "middle"))

    def text_lines(self, lines, x, y, width, size, color, family, weight="400", italic=False, align="center",
                   spacing=1.12, letter=0.0):
        """Escreve linhas a partir do topo y; devolve o y logo abaixo da ultima linha."""
        ax, anchor = self._anchor(x, width, align)
        style = ' font-style="italic"' if italic else ""
        if letter:
            style += f' letter-spacing="{letter:.1f}"'
        for index, line in enumerate(lines):
            baseline = y + size * 0.82 + index * size * spacing
            self.lowest_text = max(self.lowest_text, baseline + size * 0.22)
            self.add(
                f'<text x="{ax:.1f}" y="{baseline:.1f}" font-family="{family}" font-size="{size:.1f}" '
                f'font-weight="{weight}" fill="{color}" text-anchor="{anchor}"{style}>{html.escape(line)}</text>'
            )
        return y + size * spacing * len(lines) - size * (spacing - 1)

    def fit_title(self, width, size=150, max_lines=4):
        """(tamanho, linhas) do titulo; os layouts que calculam a altura do bloco usam este tambem."""
        text = self.text.title.upper() if self.t.uppercase else self.text.title
        measure = text_measure(self.title_family, self.t.title_weight, self.t.italic, self.t.width_factor)
        return fit_text(text, width, size * self.settings.title_scale, self.t.width_factor, max_lines,
                        measure=measure)

    def title(self, x, y, width, color, size=150, max_lines=4, align="center"):
        size, lines = self.fit_title(width, size, max_lines)
        return self.text_lines(lines, x, y, width, size, color, self.title_family, self.t.title_weight,
                               self.t.italic, align, spacing=1.08)

    def subtitle(self, x, y, width, color, size=54, align="center"):
        if not self.text.subtitle:
            return y
        measure = text_measure(self.t.body_family, "400", True, 0.5)
        size, lines = fit_text(self.text.subtitle, width, size, 0.5, 2, min_size=24, measure=measure)
        return self.text_lines(lines, x, y, width, size, color, self.t.body_family, "400", True, align)

    def author(self, x, y, width, color, size=60, align="center"):
        text = self.text.author.upper() if self.t.uppercase else self.text.author
        spacing = 0.06 if self.t.uppercase else 0.0  # o letter-spacing entra na medida (antes nao entrava)
        factor = 0.6 if self.t.uppercase else 0.52
        measure = text_measure(self.t.body_family, "600", False, factor, letter_spacing=spacing)
        size, lines = fit_text(text, width, size, factor, 2, min_size=24, measure=measure)
        return self.text_lines(lines, x, y, width, size, color, self.t.body_family, "600", False, align,
                               letter=size * spacing)

    def publisher(self, x, y, width, color, size=36, align="center", mark=True):
        """Editora com um pequeno cavalo de colofao; nada se vazia."""
        if not self.text.publisher:
            return y
        text = self.text.publisher.upper()
        measure = text_measure(self.t.body_family, "600", False, 0.62, letter_spacing=0.12)
        size, lines = fit_text(text, width - size * 1.6, size, 0.62, 1, min_size=20, measure=measure)
        ax, anchor = self._anchor(x, width, align)
        label_width = measure(lines[0], size)
        if mark:
            mark_size = size * 1.3
            start = {"start": ax, "end": ax - label_width - mark_size * 1.1}.get(
                anchor, ax - (label_width + mark_size * 1.1) / 2)
            self.piece("n", start, y - mark_size * 0.08, mark_size, color, self.p.bg)
            ax, anchor = start + mark_size * 1.1, "start"
        self.lowest_text = max(self.lowest_text, y + size * 1.07)
        self.add(f'<text x="{ax:.1f}" y="{y + size * 0.85:.1f}" font-family="{self.t.body_family}" '
                 f'font-size="{size:.1f}" font-weight="600" letter-spacing="{size * 0.12:.1f}" fill="{color}" '
                 f'text-anchor="{anchor}">{html.escape(lines[0])}</text>')
        return y + size

    def show_text(self):
        return self.settings.show_text or not self.template.layout.uses_image

    def svg(self, render_width=None):
        width_attr = f' width="{render_width}" height="{round(render_width * HEIGHT / WIDTH)}"' if render_width else ""
        label = html.escape(alt_text(self.text), quote=True)
        defs = f"<defs>{''.join(self.defs)}</defs>" if self.defs else ""
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" version="1.1" '
            f'viewBox="0 0 {WIDTH} {HEIGHT}"{width_attr} role="img" aria-label="{label}">'
            f"<title>{label}</title>{defs}{''.join(self.parts)}</svg>"
        )


# ----------------------------------------------------------------- layouts

INNER = WIDTH - 2 * MARGIN


def _bottom_block(c, top, color, muted, align="center", x=MARGIN, width=INNER):
    """Autor e editora empilhados a partir de top."""
    y = c.author(x, top, width, color, align=align)
    if c.text.publisher:
        c.publisher(x, max(y + 60, HEIGHT - 170), width, muted, align=align)


def draw_classico(c):
    p = c.p
    c.bottom_limit = HEIGHT - 72 - 20  # acima da moldura interna
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    c.frame(50, 50, WIDTH - 100, HEIGHT - 100, p.accent, 6)
    c.frame(72, 72, WIDTH - 144, HEIGHT - 144, p.accent, 2)
    y = c.title(MARGIN + 40, 430, INNER - 80, p.fg)
    y = c.subtitle(MARGIN + 40, y + 40, INNER - 80, p.muted)
    c.line(WIDTH / 2 - 120, y + 70, WIDTH / 2 + 120, y + 70, p.accent, 4)
    c.rect(WIDTH / 2 - 14, y + 56, 28, 28, p.accent)
    king_y = max(y + 130, 1080 + DY)
    c.piece("k", WIDTH / 2 - 90, king_y, 180, p.accent)
    _bottom_block(c, max(1380 + DY, king_y + 230), p.fg, p.muted)


def draw_tabuleiro_topo(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    c.board(0, 0, 8, 4, WIDTH / 8)
    c.rect(0, 600, WIDTH, 12, p.accent)
    y = c.title(MARGIN, 700, INNER, p.fg, max_lines=3, align="left")  # 4 linhas empurravam o autor para fora
    y = c.subtitle(MARGIN, y + 36, INNER, p.muted, align="left")
    _bottom_block(c, max(1420 + DY, y + 80), p.fg, p.muted, align="left")


def draw_tabuleiro_canto(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    corner_x, corner_y = 880, 1460 - 560 * 2 ** 0.5  # ponta de cima do tabuleiro girado
    c.add('<g transform="translate(880,1460) rotate(45)">')
    c.board(-560, -560, 8, 8, 140)
    c.add("</g>")

    def free_width(top, height):
        """Largura livre a esquerda da borda do tabuleiro, da linha top ate top + height."""
        edge = corner_x - max(0, top + height - corner_y)
        return max(240, min(INNER, edge - 50 - MARGIN))

    y = c.title(MARGIN, 160, INNER, p.fg, max_lines=3, align="left")
    y = c.subtitle(MARGIN, y + 36, free_width(y + 36, 110), p.muted, align="left")
    y = c.author(MARGIN, y + 70, free_width(y + 70, 130), p.fg, align="left")
    if c.text.publisher:
        c.publisher(MARGIN, y + 40, free_width(y + 40, 40), p.muted, align="left")


def draw_faixa_central(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    c.board(0, 120, 8, 1, WIDTH / 8, opacity=0.9)
    c.rect(0, 540, WIDTH, 600, p.accent)
    size, lines = c.fit_title(INNER, 140, 3)
    block = size * 1.08 * len(lines)
    y = c.title(MARGIN, 540 + (600 - block) / 2 - 20, INNER, p.on_accent, max_lines=3)
    c.subtitle(MARGIN, min(y + 24, 1070), INNER, p.on_accent, size=44)
    _bottom_block(c, 1240, p.fg, p.muted)


def draw_faixa_lateral(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    c.board(0, 0, 1, 8, HEIGHT / 8)
    c.rect(HEIGHT / 8, 0, 10, HEIGHT, p.accent)
    left = HEIGHT / 8 + 90
    width = WIDTH - left - MARGIN + 20
    y = c.title(left, 320, width, p.fg, size=130, align="left")
    y = c.subtitle(left, y + 36, width, p.muted, align="left")
    _bottom_block(c, max(1400 + DY, y + 80), p.fg, p.muted, align="left", x=left, width=width)


def draw_cavalo(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    c.piece("n", 330, 760, 1050, p.accent, p.bg, opacity=0.95)
    y = c.title(MARGIN, 150, INNER, p.fg, align="left")
    y = c.subtitle(MARGIN, y + 36, INNER - 160, p.muted, align="left")
    c.author(MARGIN, y + 70, INNER - 300, p.fg, align="left")
    if c.text.publisher:
        c.publisher(MARGIN, HEIGHT - 150, 420, p.muted, align="left")


def draw_minimalista(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    c.rect(MARGIN, 220, 160, 10, p.accent)
    y = c.title(MARGIN, 290, INNER - 120, p.fg, size=110, align="left")
    c.subtitle(MARGIN, y + 30, INNER - 200, p.muted, size=46, align="left")
    c.piece("p", WIDTH - MARGIN - 90, HEIGHT - 260, 90, p.accent)
    c.author(MARGIN, HEIGHT - 330, INNER - 200, p.fg, size=50, align="left")
    if c.text.publisher:
        c.publisher(MARGIN, HEIGHT - 190, INNER - 200, p.muted, size=30, align="left")


def draw_blocos(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    c.rect(0, 0, WIDTH, 1060, p.accent)
    c.board(WIDTH - 2 * 75 - MARGIN, MARGIN, 2, 2, 75, light=p.on_accent, dark="none")
    size, lines = c.fit_title(INNER, 150, 4)
    top = 1060 - 80 - size * 1.08 * len(lines)
    if c.text.subtitle:
        top -= 120
    y = c.title(MARGIN, top, INNER, p.on_accent, align="left")
    c.subtitle(MARGIN, y + 30, INNER, p.on_accent, align="left")
    _bottom_block(c, 1170, p.fg, p.muted, align="left")


def draw_coordenadas(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    step_x, step_y = WIDTH / 8, HEIGHT / 8
    for index in range(1, 8):
        c.line(index * step_x, 0, index * step_x, HEIGHT, p.muted, 2, opacity=0.35)
        c.line(0, index * step_y, WIDTH, index * step_y, p.muted, 2, opacity=0.35)
    for index, letter in enumerate("abcdefgh"):
        c.add(f'<text x="{index * step_x + 14:.1f}" y="{HEIGHT - 16}" font-family="{c.t.body_family}" '
              f'font-size="34" fill="{p.muted}">{letter}</text>')
        c.add(f'<text x="{WIDTH - 16}" y="{index * step_y + 44:.1f}" font-family="{c.t.body_family}" '
              f'font-size="34" fill="{p.muted}" text-anchor="end">{8 - index}</text>')
    c.rect(step_x - 30, 2 * step_y - 30, 6 * step_x + 60, 3 * step_y + 60, p.bg)
    c.frame(step_x - 30, 2 * step_y - 30, 6 * step_x + 60, 3 * step_y + 60, p.accent, 6)
    y = c.title(step_x + 10, 2 * step_y + 30, 6 * step_x - 20, p.fg, size=120, max_lines=4)
    c.subtitle(step_x + 10, min(y + 24, 5 * step_y - 70), 6 * step_x - 20, p.muted, size=42)
    c.rect(step_x - 30, 6 * step_y - 10, 6 * step_x + 60, 1.5 * step_y, p.bg)
    c.author(step_x, 6 * step_y + 20, 6 * step_x, p.fg)
    if c.text.publisher:
        c.publisher(step_x, 6 * step_y + 150, 6 * step_x, p.muted)


def draw_fileira_peoes(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    c.rect(0, 1240 + DY, WIDTH, HEIGHT - 1240 - DY, p.accent)
    for index in range(8):
        c.piece("p", index * WIDTH / 8 + 7, 1100 + DY, 136, p.accent, p.bg)
    y = c.title(MARGIN, 240, INNER, p.fg)
    y = c.subtitle(MARGIN, y + 40, INNER, p.muted)
    c.line(WIDTH / 2 - 80, y + 60, WIDTH / 2 + 80, y + 60, p.accent, 5)
    y = c.author(MARGIN, 1330 + DY, INNER, p.on_accent)
    if c.text.publisher:
        c.publisher(MARGIN, max(y + 50, HEIGHT - 160), INNER, p.on_accent)


def draw_tabuleiro_fundo(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    c.board(0, (HEIGHT - WIDTH) / 2, 8, 8, WIDTH / 8, light="none", dark=p.fg, opacity=0.08)
    c.rect(0, 0, WIDTH, 26, p.accent)
    c.rect(0, HEIGHT - 26, WIDTH, 26, p.accent)
    y = c.title(MARGIN, 520, INNER, p.fg)
    y = c.subtitle(MARGIN, y + 40, INNER, p.muted)
    _bottom_block(c, max(1360 + DY, y + 80), p.fg, p.muted)


def draw_medalhao(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    c.add(f'<circle cx="{WIDTH / 2}" cy="520" r="320" fill="{p.accent}"/>')
    c.add(f'<circle cx="{WIDTH / 2}" cy="520" r="345" fill="none" stroke="{p.accent}" stroke-width="4"/>')
    c.piece("k", WIDTH / 2 - 205, 305, 410, p.on_accent, p.accent)
    y = c.title(MARGIN, 930, INNER, p.fg, size=120, max_lines=3)
    y = c.subtitle(MARGIN, y + 30, INNER, p.muted, size=46)
    _bottom_block(c, max(1440 + DY, y + 70), p.fg, p.muted)


def draw_diagonal(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    c.add(f'<path d="M0,{1180 + DY} L{WIDTH},{820 + DY} L{WIDTH},{HEIGHT} L0,{HEIGHT} Z" fill="{p.accent}"/>')
    c.add(f'<path d="M0,{1130 + DY} L{WIDTH},{770 + DY}" stroke="{p.accent}" stroke-width="8"/>')
    y = c.title(MARGIN, 180, INNER, p.fg, align="left")
    c.subtitle(MARGIN, y + 36, INNER - 100, p.muted, align="left")
    y = c.author(MARGIN, 1330 + DY, INNER, p.on_accent, align="right")
    if c.text.publisher:
        c.publisher(MARGIN, max(y + 60, HEIGHT - 170), INNER, p.on_accent, align="right")


def draw_colunas(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    for index in range(8):
        column = p.dark if index % 2 else p.light
        c.rect(index * WIDTH / 8, 0, WIDTH / 8, 760, column)
        letter = legible_on(column, (p.light, p.dark, p.fg, p.bg), minimum=3.0)
        c.add(f'<text x="{index * WIDTH / 8 + WIDTH / 16:.1f}" y="720" font-family="{c.t.body_family}" '
              f'font-size="40" text-anchor="middle" fill="{letter}">{"abcdefgh"[index]}</text>')
    c.rect(0, 760, WIDTH, 14, p.accent)
    y = c.title(MARGIN, 860, INNER, p.fg, max_lines=3)
    y = c.subtitle(MARGIN, y + 36, INNER, p.muted)
    _bottom_block(c, max(1450 + DY, y + 70), p.fg, p.muted)


def draw_rei_dama(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    c.rect(0, HEIGHT - 420, WIDTH, 420, p.accent)
    c.piece("q", 210, 900 + DY, 460, p.fg, p.bg)
    c.piece("k", 530, 880 + DY, 480, p.accent, p.bg)
    y = c.title(MARGIN, 170, INNER, p.fg)
    c.subtitle(MARGIN, y + 36, INNER, p.muted)
    y = c.author(MARGIN, HEIGHT - 330, INNER, p.on_accent)
    if c.text.publisher:
        c.publisher(MARGIN, max(y + 40, HEIGHT - 150), INNER, p.on_accent)


def _overlay(c, top, opacity):
    fill = c.gradient("sombra", [(0, "#000000", 0), (0.35, "#000000", opacity), (1, "#000000", min(0.95, opacity + 0.2))])
    c.rect(0, top, WIDTH, HEIGHT - top, fill)


def draw_foto_cheia(c):
    c.image(0, 0, WIDTH, HEIGHT)
    if not c.show_text():
        return
    _overlay(c, 820 + DY, c.settings.overlay)
    y = c.title(MARGIN, 1130 + DY, INNER, "#FFFFFF", size=130, max_lines=3, align="left")
    y = c.subtitle(MARGIN, y + 24, INNER, "#F2F2F2", size=46, align="left")
    y = c.author(MARGIN, max(y + 40, 1500 + DY), INNER, "#FFFFFF", size=54, align="left")
    if c.text.publisher:
        c.publisher(MARGIN, max(y + 40, HEIGHT - 140), INNER, "#FFFFFF", size=32, align="left")


def draw_foto_janela(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    c.image(MARGIN, MARGIN, INNER, 830)
    c.frame(MARGIN - 16, MARGIN - 16, INNER + 32, 862, p.accent, 8)
    if not c.show_text():
        return
    y = c.title(MARGIN, 1010, INNER, p.fg, size=110, max_lines=3)
    y = c.subtitle(MARGIN, y + 24, INNER, p.muted, size=42)
    y = c.author(MARGIN, max(1500 + DY, y + 50), INNER, p.fg, size=52)
    if c.text.publisher:
        c.publisher(MARGIN, max(y + 36, HEIGHT - 150), INNER, p.muted, size=32)


def draw_foto_metade(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.accent)
    c.image(0, 0, WIDTH, 1000 + DY)
    c.board(0, 1000 + DY, 8, 1, WIDTH / 8, opacity=1.0)
    if not c.show_text():
        return
    y = c.title(MARGIN, 1210 + DY, INNER, p.on_accent, size=100, max_lines=3, align="left")
    y = c.subtitle(MARGIN, y + 20, INNER, p.on_accent, size=40, align="left")
    y = c.author(MARGIN, max(1560 + DY, y + 40), INNER, p.on_accent, size=48, align="left")
    if c.text.publisher:
        c.publisher(MARGIN, max(y + 30, HEIGHT - 110), INNER, p.on_accent, size=28, align="right", mark=False)


def draw_capa_propria(c):
    c.image(0, 0, WIDTH, HEIGHT)
    if not c.settings.show_text:
        return
    c.rect(60, HEIGHT - 520, WIDTH - 120, 460, "#000000", opacity=max(c.settings.overlay, 0.35), rx=24)
    y = c.title(MARGIN, HEIGHT - 480, INNER, "#FFFFFF", size=100, max_lines=2)
    y = c.author(MARGIN, y + 30, INNER, "#FFFFFF", size=48)
    if c.text.publisher:
        c.publisher(MARGIN, max(y + 30, HEIGHT - 150), INNER, "#FFFFFF", size=28)


# ----------------------------------------------------------------- layouts novos (2026-12-02)

DIAGRAM_FEN = "r1bqkb1r/pppp1Qpp/2n2n2/4p3/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 0 4"  # mate do pastor
OPENING_MOVES = ("1. e4 e5", "2. Cf3 Cc6", "3. Bb5 a6", "4. Ba4 Cf6", "5. O-O Be7", "6. Te1 b5")


def mix(color_a, color_b, weight=0.5):
    """Cor entre color_a (weight 0) e color_b (weight 1)."""
    channels = [round(int(color_a[i:i + 2], 16) * (1 - weight) + int(color_b[i:i + 2], 16) * weight)
                for i in (1, 3, 5)]
    return "#" + "".join(f"{value:02X}" for value in channels)


def diagram_squares(p):
    """Casas de um diagrama com pecas classicas (brancas contornadas e pretas) visiveis nas duas.

    Casa clara: a cor da paleta mais clara (contraste com as pecas pretas).
    Casa escura: um tom medio, nem tao escuro que esconda a peca preta nem tao
    claro que se confunda com a casa clara."""
    light = max((p.light, p.bg, p.fg), key=lambda color: contrast(color, "#000000"))
    candidates = [p.dark, p.accent, p.muted, mix(light, p.accent), mix(light, p.dark), mix(light, "#808080")]
    candidates = [color for color in candidates if contrast(color, light) >= 1.6] or [mix(light, "#000000", 0.45)]
    dark = max(candidates, key=lambda color: min(contrast(color, "#000000"), contrast(color, "#FFFFFF")))
    return light, dark


def classic_piece(symbol, x, y, size):
    """Peca do python-chess nas cores de diagrama (branca com contorno preto, preta cheia)."""
    markup = re.sub(r'\s(id|class)="[^"]*"', "", chess.svg.PIECES[symbol])
    return f'<g transform="translate({x:.1f},{y:.1f}) scale({size / 45:.4f})">{markup}</g>'


def draw_diagrama(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    square, left, top = 90, 240, 130  # casas de 90 px: sobra lugar para titulo longo, subtitulo e autor
    light, dark = diagram_squares(p)
    c.rect(left - 22, top - 22, 8 * square + 44, 8 * square + 44, p.accent)
    c.board(left, top, 8, 8, square, light=light, dark=dark)
    board = chess.Board(DIAGRAM_FEN)
    for square_index, piece_obj in board.piece_map().items():
        col, row = chess.square_file(square_index), 7 - chess.square_rank(square_index)
        c.add(classic_piece(piece_obj.symbol(), left + col * square + 4, top + row * square + 4, square - 8))
    y = c.title(MARGIN, 940, INNER, p.fg, size=120, max_lines=3)
    y = c.subtitle(MARGIN, y + 24, INNER, p.muted, size=44)
    _bottom_block(c, max(1420 + DY, y + 60), p.fg, p.muted)


def draw_tabuleiro_inteiro(c):
    p = c.p
    square = WIDTH / 8
    c.board(0, 0, 8, int(HEIGHT // square) + 1, square)
    panel_x, panel_y, panel_w, panel_h = 110, 420, WIDTH - 220, 860
    c.rect(panel_x, panel_y, panel_w, panel_h, p.bg)
    c.frame(panel_x + 18, panel_y + 18, panel_w - 36, panel_h - 36, p.accent, 5)
    inner_x, inner_w = panel_x + 70, panel_w - 140
    y = c.title(inner_x, panel_y + 90, inner_w, p.fg, size=120, max_lines=3)
    y = c.subtitle(inner_x, y + 24, inner_w, p.muted, size=42)
    y = c.author(inner_x, max(y + 60, panel_y + panel_h - 230), inner_w, p.fg, size=50)
    if c.text.publisher:
        c.publisher(inner_x, max(y + 30, panel_y + panel_h - 110), inner_w, p.muted, size=30)


def draw_torre_faixa(c):
    p = c.p
    band = 380
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    c.rect(0, 0, band, HEIGHT, p.accent)
    c.piece("r", (band - 300) / 2, HEIGHT - 470, 300, p.on_accent, p.accent)
    for index, symbol in enumerate("pnb"):
        c.piece(symbol, (band - 120) / 2, 160 + index * 150, 120, p.on_accent, p.accent, opacity=0.55)
    left = band + 80
    width = WIDTH - left - 80
    y = c.title(left, 200, width, p.fg, size=120, align="left")
    y = c.subtitle(left, y + 30, width, p.muted, size=44, align="left")
    _bottom_block(c, max(1400 + DY, y + 80), p.fg, p.muted, align="left", x=left, width=width)


def draw_exercito(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    y = c.title(MARGIN, 170, INNER, p.fg, size=130, max_lines=3)
    y = c.subtitle(MARGIN, y + 30, INNER, p.muted, size=46)
    c.line(WIDTH / 2 - 100, y + 50, WIDTH / 2 + 100, y + 50, p.accent, 5)
    y = c.author(MARGIN, y + 100, INNER, p.fg, size=54)
    if c.text.publisher:
        y = c.publisher(MARGIN, max(y + 50, 1020 + DY), INNER, p.muted, size=30)
    size, step = 128, WIDTH / 8
    pieces_top = max(1150 + DY, y + 60)  # desce com textos longos; ate 1340, cabe acima da faixa
    for row, symbols in enumerate(("pppppppp", "rnbqkbnr")):
        for col, symbol in enumerate(symbols):
            c.piece(symbol, col * step + (step - size) / 2, pieces_top + row * 150, size, p.fg, p.bg)
    c.rect(0, HEIGHT - 70, WIDTH, 70, p.accent)


def draw_dama(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    # Cor solida ja misturada (fundo + 14% do destaque), e nao opacidade: mesmo visual, sem
    # transparencia na impressao, e a auditoria de contraste ve o fundo real sob o titulo.
    c.piece("q", 80, 330, 1040, mix(p.bg, p.accent, 0.14), p.bg)
    y = c.title(MARGIN, 560, INNER, p.fg, size=140, max_lines=4)
    y = c.subtitle(MARGIN, y + 34, INNER, p.muted, size=48)
    c.rect(WIDTH / 2 - 14, y + 50, 28, 28, p.accent)
    _bottom_block(c, max(1430 + DY, y + 130), p.fg, p.muted)


def draw_molduras(c):
    p = c.p
    c.bottom_limit = HEIGHT - (40 + 4 * 26) - 20  # acima da quinta moldura
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    for index, width in enumerate((10, 6, 4, 2, 1)):
        inset = 40 + index * 26
        c.frame(inset, inset, WIDTH - 2 * inset, HEIGHT - 2 * inset, p.accent, width)
    c.piece("n", WIDTH / 2 - 60, 330, 120, p.accent)
    y = c.title(MARGIN + 80, 500, INNER - 160, p.fg, size=120, max_lines=4)
    y = c.subtitle(MARGIN + 80, y + 30, INNER - 160, p.muted, size=44)
    y = c.author(MARGIN + 80, max(1300 + DY, y + 80), INNER - 160, p.fg, size=52)
    if c.text.publisher:
        c.publisher(MARGIN + 80, max(y + 50, HEIGHT - 250), INNER - 160, p.muted, size=30)


def draw_notacao(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    rule_x = 800
    c.rect(rule_x, 200, 8, 1150 + DY, p.accent)
    for index, move in enumerate(OPENING_MOVES):
        c.add(f'<text x="{rule_x + 40}" y="{280 + index * 95}" font-family="{c.t.body_family}" font-size="44" '
              f'fill="{p.muted}">{html.escape(move)}</text>')
    width = rule_x - MARGIN - 60
    y = c.title(MARGIN, 200, width, p.fg, size=120, max_lines=5, align="left")
    y = c.subtitle(MARGIN, y + 30, width, p.muted, size=44, align="left")
    _bottom_block(c, max(1400 + DY, y + 80), p.fg, p.muted, align="left")


def draw_ataque(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    king_x, king_y, king = 720, 1060 + DY, 400
    target = (king_x + king / 2, king_y + king * 0.55)
    for start in ((0, 1000 + DY), (0, 1380 + DY), (260, HEIGHT)):
        c.line(*start, *target, p.accent, 9)
    c.add(f'<circle cx="{target[0]:.1f}" cy="{target[1]:.1f}" r="{king * 0.62:.1f}" fill="{p.bg}" '
          f'stroke="{p.accent}" stroke-width="6"/>')
    c.piece("k", king_x, king_y, king, p.fg, p.bg)
    y = c.title(MARGIN, 170, INNER, p.fg, size=130, max_lines=3, align="left")
    y = c.subtitle(MARGIN, y + 30, INNER - 100, p.muted, size=46, align="left")
    y = c.author(MARGIN, y + 70, INNER - 200, p.fg, size=54, align="left")
    if c.text.publisher:
        c.publisher(MARGIN, y + 36, INNER - 200, p.muted, size=30, align="left")


def draw_casas_soltas(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    square = 120
    for row in range(7):
        for col in range(10):
            # Mais casas no canto de cima a direita; o padrao e fixo (mesma capa sempre).
            density = (col + 1) / 10 + (6 - row) / 12
            if (col * 37 + row * 61) % 100 / 100 < density - 0.35:
                color = p.accent if (col * 7 + row * 3) % 11 == 0 else (p.dark if (row + col) % 2 else p.light)
                c.rect(col * square, row * square, square - 6, square - 6, color)
    y = c.title(MARGIN, 940 + DY, INNER, p.fg, size=130, max_lines=3, align="left")
    y = c.subtitle(MARGIN, y + 30, INNER, p.muted, size=46, align="left")
    _bottom_block(c, max(1440 + DY, y + 60), p.fg, p.muted, align="left")


def draw_cartaz(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.accent)
    y = c.title(MARGIN, 150, INNER, p.on_accent, size=200, max_lines=4, align="left")
    c.rect(MARGIN, y + 50, INNER, 14, p.on_accent)
    y = c.subtitle(MARGIN, y + 100, INNER, p.on_accent, size=50, align="left")
    c.board(WIDTH - MARGIN - 3 * 60, HEIGHT - 120 - 3 * 60, 3, 3, 60, light=p.on_accent, dark="none")
    y = c.author(MARGIN, max(1380 + DY, y + 80), INNER - 260, p.on_accent, size=58, align="left")
    if c.text.publisher:
        c.publisher(MARGIN, max(y + 40, HEIGHT - 150), INNER - 260, p.on_accent, size=30, align="left", mark=False)


def draw_foto_medalhao(c):
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    size, left, top = 780, (WIDTH - 780) / 2, 130
    c.image(left, top, size, size)
    radius, cx, cy = size / 2, WIDTH / 2, top + size / 2
    # Mascara: quadrado com furo redondo (evenodd), na cor do fundo, sobre a foto.
    # A mascara passa 20 px da foto em cada lado: rente a borda, a foto vazava um fio no PDF.
    pad = 20
    c.add(f'<path fill="{p.bg}" fill-rule="evenodd" d="M{left - pad},{top - pad} h{size + 2 * pad} '
          f'v{size + 2 * pad} h-{size + 2 * pad} Z '
          f'M{cx - radius},{cy} a{radius},{radius} 0 1,0 {2 * radius},0 a{radius},{radius} 0 1,0 -{2 * radius},0 Z"/>')
    c.add(f'<circle cx="{cx}" cy="{cy}" r="{radius + 14}" fill="none" stroke="{p.accent}" stroke-width="8"/>')
    if not c.show_text():
        return
    y = c.title(MARGIN, 1010, INNER, p.fg, size=110, max_lines=3)
    y = c.subtitle(MARGIN, y + 24, INNER, p.muted, size=42)
    y = c.author(MARGIN, max(1470 + DY, y + 50), INNER, p.fg, size=50)
    if c.text.publisher:
        c.publisher(MARGIN, max(y + 36, HEIGHT - 150), INNER, p.muted, size=30)


def draw_foto_lateral(c):
    p = c.p
    photo = 540
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    c.image(0, 0, photo, HEIGHT)
    c.rect(photo, 0, 12, HEIGHT, p.accent)
    if not c.show_text():
        return
    left = photo + 80
    width = WIDTH - left - 70
    y = c.title(left, 200, width, p.fg, size=110, max_lines=6, align="left")
    y = c.subtitle(left, y + 30, width, p.muted, size=42, align="left")
    y = c.author(left, max(1400 + DY, y + 70), width, p.fg, size=48, align="left")
    if c.text.publisher:
        c.publisher(left, max(y + 36, HEIGHT - 150), width, p.muted, size=28, align="left")


# ------------------------------------------------------------ estilos de 2026-12-04 (+560 modelos)


def _circle(c, cx, cy, r, fill, stroke=None, width=0, opacity=1.0):
    attrs = f'cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{fill}"'
    if opacity < 1:
        attrs += f' fill-opacity="{opacity:.2f}"'
    if stroke:
        attrs += f' stroke="{stroke}" stroke-width="{width}"'
    c.add(f"<circle {attrs}/>")


def _polygon(c, points, fill, opacity=1.0):
    path = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in points) + " Z"
    extra = f' fill-opacity="{opacity:.2f}"' if opacity < 1 else ""
    c.add(f'<path d="{path}" fill="{fill}"{extra}/>')


def _rotated_piece(c, symbol, cx, cy, size, angle, fill, detail):
    """Peca girada em torno do proprio centro (o rei tombado)."""
    c.add(f'<g transform="translate({cx:.1f},{cy:.1f}) rotate({angle})">'
          f"{piece(symbol, -size / 2, -size / 2, size, fill, detail)}</g>")


def _text_below(c, top, align="center", x=MARGIN, width=INNER, min_author=1300):
    """Subtitulo, autor e editora a partir de top, todos sobre o fundo."""
    y = c.subtitle(x, top, width, c.p.muted, size=46, align=align)
    y = c.author(x, max(min_author, y + 50), width, c.p.fg, size=54, align=align)
    if c.text.publisher:
        c.publisher(x, max(y + 40, HEIGHT - 150), width, c.p.muted, size=30, align=align)


def draw_relogio(c):
    """Relogio de partida: dois mostradores, um botao baixado (a vez e do outro lado)."""
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    y = c.title(MARGIN, 150, INNER, p.fg, size=128, max_lines=3)
    y = c.subtitle(MARGIN, y + 30, INNER, p.muted, size=46)
    top = max(820, y + 120)
    left, width, height = 230, 740, 360
    c.rect(left + 120, top - 60, 150, 60, p.fg, rx=10)  # botao de cima, solto
    c.rect(WIDTH - left - 270, top - 26, 150, 26, p.fg, rx=8)  # botao baixado
    c.rect(left, top, width, height, p.accent, rx=34)
    for side in (-1, 1):
        cx, cy = WIDTH / 2 + side * 180, top + height / 2
        _circle(c, cx, cy, 140, p.bg, p.fg, 6)
        for tick in range(12):
            angle = tick * math.pi / 6
            inner = 112 if tick % 3 else 98
            c.line(cx + inner * math.sin(angle), cy - inner * math.cos(angle), cx + 128 * math.sin(angle),
                   cy - 128 * math.cos(angle), p.fg, 5 if tick % 3 == 0 else 3)
        minutes = 0.0 if side < 0 else 4.6  # o da direita marca cinco para a hora: bandeira quase caindo
        c.line(cx, cy, cx + 96 * math.sin(minutes * 1.0472), cy - 96 * math.cos(minutes * 1.0472), p.fg, 7)
        c.line(cx, cy, cx + 60 * math.sin(minutes * 0.0873 + 1.2), cy - 60 * math.cos(minutes * 0.0873 + 1.2), p.fg, 9)
        _circle(c, cx, cy, 11, p.fg)
    _polygon(c, [(WIDTH / 2 + 180 + 10, top + 46), (WIDTH / 2 + 180 + 42, top + 58), (WIDTH / 2 + 180 + 10, top + 70)],
             p.accent)  # a bandeira
    c.author(MARGIN, top + height + 90, INNER, p.fg, size=58)
    if c.text.publisher:
        c.publisher(MARGIN, max(c.lowest_text + 40, HEIGHT - 150), INNER, p.muted, size=30)


def draw_brancas_pretas(c):
    """Pagina partida ao meio: rei claro no fundo escuro e rei escuro no claro, frente a frente."""
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    c.rect(0, 0, WIDTH / 2, 760, p.fg)
    size = 380
    c.piece("k", (WIDTH / 2 - size) / 2, 200, size, p.bg, p.fg)
    c.piece("k", WIDTH / 2 + (WIDTH / 2 - size) / 2, 200, size, p.fg, p.bg)
    c.rect(0, 760, WIDTH, 12, p.accent)
    y = c.title(MARGIN, 850, INNER, p.fg, size=120, max_lines=3)
    _text_below(c, y + 30)


def draw_rei_tombado(c):
    """O fim da partida: o rei deitado no tabuleiro e a dama de pe."""
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    y = c.title(MARGIN, 150, INNER, p.fg, size=128, max_lines=3, align="left")
    c.subtitle(MARGIN, y + 30, INNER - 320, p.muted, size=46, align="left")
    board_top, square = 1010, WIDTH / 8
    c.board(0, board_top, 8, 2, square)
    c.rect(0, board_top - 8, WIDTH, 8, p.accent)
    king = 330
    c.add(f'<ellipse cx="470" cy="{board_top - 6}" rx="{king * 0.5:.1f}" ry="16" fill="{p.fg}" fill-opacity="0.18"/>')
    # Deitado, o rei ocupa ~60% da caixa na vertical: o centro a 0,3 do tamanho acima do tabuleiro.
    _rotated_piece(c, "k", 470, board_top - 8 - king * 0.3, king, -90, p.fg, p.bg)
    c.piece("q", 840, board_top - 270, 260, p.accent, p.bg)
    y = c.author(MARGIN, board_top + 2 * square + 60, INNER, p.fg, size=56, align="left")
    if c.text.publisher:
        c.publisher(MARGIN, max(y + 40, HEIGHT - 150), INNER, p.muted, size=30, align="left")


# Passeio do cavalo: casas (coluna, linha a partir de cima), cada uma a um salto da anterior.
KNIGHT_TOUR = ((0, 7), (1, 5), (2, 7), (4, 6), (6, 7), (7, 5), (6, 3), (7, 1), (5, 0), (3, 1), (1, 0), (0, 2),
               (2, 3), (4, 4))


def draw_passeio_cavalo(c):
    """Tabuleiro esmaecido com o caminho do cavalo, salto a salto, ate onde ele esta."""
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    square, left, top = 88, (WIDTH - 8 * 88) / 2, 130
    c.board(left, top, 8, 8, square, opacity=0.45)
    c.frame(left, top, 8 * square, 8 * square, p.fg, 3)
    points = [(left + (col + 0.5) * square, top + (row + 0.5) * square) for col, row in KNIGHT_TOUR]
    c.add(f'<path d="M{" L".join(f"{x:.1f},{y:.1f}" for x, y in points)}" fill="none" stroke="{p.accent}" '
          f'stroke-width="8" stroke-linejoin="round"/>')
    for index, (x, y) in enumerate(points[:-1]):
        _circle(c, x, y, 13, p.bg if index == 0 else p.accent, p.accent, 5)
    end_x, end_y = points[-1]
    _circle(c, end_x, end_y, square * 0.62, p.bg, p.accent, 6)
    c.piece("n", end_x - square * 0.5, end_y - square * 0.5, square, p.fg, p.bg)
    y = c.title(MARGIN, top + 8 * square + 80, INNER, p.fg, size=118, max_lines=3)
    _text_below(c, y + 26, min_author=1340)


MOSAIC_PIECES = "kqrbnp"


def draw_mosaico(c):
    """Faixa de ladrilhos com as seis pecas, em xadrez de duas cores."""
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    tile = WIDTH / 6
    for row in range(3):
        for col in range(6):
            on_accent = (row + col) % 2 == 0
            if on_accent:
                c.rect(col * tile, row * tile, tile, tile, p.accent)
            symbol = MOSAIC_PIECES[(col + row * 2) % 6]
            size = tile * 0.74
            c.piece(symbol, col * tile + (tile - size) / 2, row * tile + (tile - size) / 2, size,
                    p.on_accent if on_accent else p.fg, p.accent if on_accent else p.bg)
    c.rect(0, 3 * tile, WIDTH, 10, p.fg)
    y = c.title(MARGIN, 3 * tile + 90, INNER, p.fg, size=124, max_lines=3, align="left")
    _text_below(c, y + 26, align="left")


def draw_promocao(c):
    """Uma coluna do tabuleiro: o peao embaixo, a seta e a dama na oitava casa."""
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    square, left, top = 130, WIDTH - MARGIN - 130, 110
    c.board(left, top, 1, 8, square)
    c.frame(left, top, square, 8 * square, p.fg, 3)
    cx = left + square / 2
    for row, symbol in ((7, "p"), (0, "q")):
        cy = top + (row + 0.5) * square
        _circle(c, cx, cy, square * 0.47, p.bg, p.accent, 5)
        c.piece(symbol, cx - square * 0.4, cy - square * 0.42, square * 0.8, p.fg, p.bg)
    tip, tail = top + square + 18, top + 7 * square - 18
    c.line(cx, tail, cx, tip + 40, p.accent, 10)
    _polygon(c, [(cx - 30, tip + 46), (cx + 30, tip + 46), (cx, tip)], p.accent)
    width = left - MARGIN - 60
    y = c.title(MARGIN, 150, width, p.fg, size=120, max_lines=5, align="left")
    y = c.subtitle(MARGIN, y + 30, width, p.muted, size=44, align="left")
    y = c.author(MARGIN, max(top + 8 * square + 90, y + 60), INNER, p.fg, size=56, align="left")
    if c.text.publisher:
        c.publisher(MARGIN, max(y + 40, HEIGHT - 150), INNER, p.muted, size=30, align="left")


def draw_art_deco(c):
    """Sol nascente de raios, em duas intensidades da cor de destaque, com o rei num medalhao."""
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    y = c.title(MARGIN, 140, INNER, p.fg, size=124, max_lines=3)
    cx, cy, radius, rays = WIDTH / 2, max(1060, y + 470), 440, 16
    for index in range(rays):
        start, end = math.pi * index / rays, math.pi * (index + 1) / rays
        _polygon(c, [(cx, cy), (cx - radius * math.cos(start), cy - radius * math.sin(start)),
                     (cx - radius * math.cos(end), cy - radius * math.sin(end))],
                 p.accent, 1.0 if index % 2 == 0 else 0.45)
    c.rect(MARGIN, cy, INNER, 8, p.accent)
    _circle(c, cx, cy, 170, p.bg, p.accent, 10)
    c.piece("k", cx - 115, cy - 125, 230, p.fg, p.bg)
    _text_below(c, cy + 200, min_author=cy + 250)


def _perspective_board(c, top, bottom, top_width, bottom_width):
    """Tabuleiro 8 x 8 visto de frente e de cima: as fileiras de perto sao mais altas e largas."""
    p = c.p

    def edge(t):  # t de 0 (fundo) a 1 (perto): fileiras de perto mais altas
        f = t * (0.55 + 0.45 * t)
        y = top + (bottom - top) * f
        half = (top_width + (bottom_width - top_width) * f) / 2
        return y, half

    for row in range(8):
        (y0, h0), (y1, h1) = edge(row / 8), edge((row + 1) / 8)
        for col in range(8):
            a, b = col / 8, (col + 1) / 8
            quad = [(WIDTH / 2 - h0 + 2 * h0 * a, y0), (WIDTH / 2 - h0 + 2 * h0 * b, y0),
                    (WIDTH / 2 - h1 + 2 * h1 * b, y1), (WIDTH / 2 - h1 + 2 * h1 * a, y1)]
            _polygon(c, quad, p.dark if (row + col) % 2 else p.light)
    y_end, half_end = edge(1)
    c.rect(WIDTH / 2 - half_end, y_end, 2 * half_end, 22, p.accent)  # borda da frente


def draw_perspectiva(c):
    """Tabuleiro em perspectiva com o rei de pe no fundo."""
    p = c.p
    c.rect(0, 0, WIDTH, HEIGHT, p.bg)
    y = c.title(MARGIN, 140, INNER, p.fg, size=124, max_lines=3)
    top = max(860, y + 290)
    _perspective_board(c, top, top + 420, 560, 1060)
    king = 250
    c.piece("k", WIDTH / 2 - king / 2, top - king * 0.86, king, p.fg, p.bg)
    _text_below(c, top + 420 + 70, min_author=top + 420 + 150)


LAYOUTS = (
    Layout("classico", "Clássico emoldurado", draw_classico),
    Layout("tabuleiro-topo", "Tabuleiro no topo", draw_tabuleiro_topo),
    Layout("tabuleiro-canto", "Tabuleiro em diagonal", draw_tabuleiro_canto),
    Layout("faixa-central", "Faixa central", draw_faixa_central),
    Layout("faixa-lateral", "Faixa lateral", draw_faixa_lateral),
    Layout("cavalo", "Cavalo monumental", draw_cavalo),
    Layout("minimalista", "Minimalista", draw_minimalista),
    Layout("blocos", "Bloco de cor", draw_blocos),
    Layout("coordenadas", "Grade de coordenadas", draw_coordenadas),
    Layout("peoes", "Fileira de peões", draw_fileira_peoes),
    Layout("tabuleiro-fundo", "Tabuleiro ao fundo", draw_tabuleiro_fundo),
    Layout("medalhao", "Medalhão do rei", draw_medalhao),
    Layout("diagonal", "Corte diagonal", draw_diagonal),
    Layout("colunas", "Colunas a–h", draw_colunas),
    Layout("rei-dama", "Rei e dama", draw_rei_dama),
    Layout("diagrama", "Diagrama de posição", draw_diagrama),
    Layout("tabuleiro-inteiro", "Tabuleiro inteiro", draw_tabuleiro_inteiro),
    Layout("torre-faixa", "Torre na faixa", draw_torre_faixa),
    Layout("exercito", "Exército completo", draw_exercito),
    Layout("dama", "Dama em destaque", draw_dama),
    Layout("molduras", "Molduras concêntricas", draw_molduras),
    Layout("notacao", "Abertura em notação", draw_notacao),
    Layout("ataque", "Linhas de ataque", draw_ataque),
    Layout("casas-soltas", "Casas soltas", draw_casas_soltas),
    Layout("cartaz", "Cartaz", draw_cartaz),
    Layout("relogio", "Relógio de partida", draw_relogio),
    Layout("brancas-pretas", "Brancas e pretas", draw_brancas_pretas),
    Layout("rei-tombado", "Rei tombado", draw_rei_tombado),
    Layout("passeio-cavalo", "Passeio do cavalo", draw_passeio_cavalo),
    Layout("mosaico", "Mosaico de peças", draw_mosaico),
    Layout("promocao", "Promoção do peão", draw_promocao),
    Layout("art-deco", "Raios art déco", draw_art_deco),
    Layout("perspectiva", "Tabuleiro em perspectiva", draw_perspectiva),
    Layout("foto-cheia", "Foto em página inteira", draw_foto_cheia, uses_image=True),
    Layout("foto-janela", "Foto emoldurada", draw_foto_janela, uses_image=True),
    Layout("foto-metade", "Foto e faixa", draw_foto_metade, uses_image=True),
    Layout("foto-medalhao", "Foto em medalhão", draw_foto_medalhao, uses_image=True),
    Layout("foto-lateral", "Foto lateral", draw_foto_lateral, uses_image=True),
    Layout("capa-propria", "Capa própria (imagem inteira)", draw_capa_propria, uses_image=True),
)


@lru_cache(maxsize=1)
def list_templates():
    """Todos os modelos. Cada rodada passa por todos os layouts com paletas e fontes variadas."""
    n_pal, n_type = len(PALETTES), len(TYPEPAIRS)
    templates = []
    for round_index in range(n_pal * n_type):
        for layout_index, layout in enumerate(LAYOUTS):
            palette = PALETTES[(round_index + layout_index) % n_pal]
            typepair = TYPEPAIRS[(round_index // n_pal + layout_index) % n_type]
            templates.append(CoverTemplate(layout, palette, typepair))
    return tuple(templates)


@lru_cache(maxsize=1)
def _templates_by_id():
    return {template.id: template for template in list_templates()}


def get_template(template_id):
    return _templates_by_id().get(template_id or "")


def template_matches(template, query):
    """Busca da galeria: cada palavra precisa aparecer no nome do estilo, da paleta ou da tipografia."""
    haystack = _fold(f"{template.name} {template.id}")
    return all(word in haystack for word in _fold(query).split())


def filter_templates(candidates, layout_id="", palette_id="", type_id="", image_only=False, query=""):
    """Filtros da galeria: estilo, paleta e tipografia ("" = todos), so com imagem, e a busca."""
    def keep(template):
        wanted = ((layout_id, template.layout.id == layout_id), (palette_id, template.palette.id == palette_id),
                  (type_id, template.typepair.id == type_id), (image_only, template.layout.uses_image))
        return all(matches for asked, matches in wanted if asked)

    return [template for template in candidates if keep(template) and template_matches(template, query)]


def default_template_id():
    return list_templates()[0].id


SHRINK_STEP = 0.88
SHRINK_TRIES = 5


def render_cover_svg(settings, text, render_width=None):
    """SVG da capa. text: CoverText. render_width fixa width/height (sem ele, so viewBox).

    Titulo, subtitulo e autor longos podem empurrar o texto de baixo para fora da folha (a medida
    real do texto da mais linhas que a estimativa). Nesse caso a capa e refeita com o titulo menor,
    ate caber; vale para todo layout, inclusive os que vierem."""
    template = get_template(settings.template_id) or list_templates()[0]
    for _attempt in range(SHRINK_TRIES + 1):
        canvas = Canvas(template, settings, text)
        template.layout.draw(canvas)
        if canvas.lowest_text <= canvas.bottom_limit:
            break
        settings = replace(settings, title_scale=settings.title_scale * SHRINK_STEP)
    return canvas.svg(render_width)
