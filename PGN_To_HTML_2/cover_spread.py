# -*- coding: utf-8 -*-
"""Capa completa para grafica: contracapa, lombada e capa num arquivo so.

Para o livro impresso a grafica pede as tres partes juntas, com sangria. A
largura da lombada depende do numero de paginas e do papel (estimativa por
pagina, que o usuario pode corrigir com o valor da grafica). A contracapa leva
o titulo, a sinopse, a editora e, se houver ISBN, o codigo de barras EAN-13.

Medidas: a capa da frente tem a largura da pagina do livro (1200 unidades = 210 mm no
A4, 170 mm em 17 x 24 cm); a capa completa usa a mesma unidade. Puro (sem Qt): a medida do texto vem do medidor
registrado em cover (o do Qt, quando cover_raster foi importado).
"""
import html
import math
import re
from dataclasses import dataclass, replace

try:
    from . import page_size as page_sizes
    from . import plain_text
    from .cover import (
        HEIGHT,
        WIDTH,
        Canvas,
        alt_text,
        fit_text,
        get_template,
        list_templates,
        render_cover_svg,
        resolve_palette,
        text_measure,
        wrap_measured,
    )
    from .cover_textures import texture_markup
except ImportError:
    import page_size as page_sizes
    import plain_text
    from cover import (
        HEIGHT,
        WIDTH,
        Canvas,
        alt_text,
        fit_text,
        get_template,
        list_templates,
        render_cover_svg,
        resolve_palette,
        text_measure,
        wrap_measured,
    )
    from cover_textures import texture_markup

BLEED_MM = 3.0
SAFE_MM = 15.0  # nada importante a menos disto da borda de corte
MIN_SPINE_TEXT_MM = 6.0  # lombada mais fina que isto fica sem texto (a dobra pode cair em cima)
MAX_SPINE_MM = 80.0
MIN_SYNOPSIS_MM = 3.2  # corpo 9: na pagina menor a letra da sinopse encolhe junto, ate aqui
POINT_MM = 25.4 / 72  # o PDF do Qt so tem paginas em pontos inteiros


def units_per_mm(page_size=page_sizes.A4):
    return WIDTH / page_sizes.PAGE_SIZES[page_size].width_mm


@dataclass(frozen=True)
class Paper:
    id: str
    name: str
    mm_per_page: float  # metade da espessura da folha (cada folha tem duas paginas)


# Estimativas comuns; a grafica informa o valor exato do papel que vai usar.
PAPERS = (
    Paper("offset75", "Offset 75 g/m²", 0.050),
    Paper("offset90", "Offset 90 g/m²", 0.055),
    Paper("polen80", "Pólen 80 g/m²", 0.060),
    Paper("couche115", "Couchê fosco 115 g/m²", 0.048),
)
DEFAULT_PAPER = PAPERS[0].id
DEFAULT_PAGES = 120


def paper_by_id(paper_id):
    return next((paper for paper in PAPERS if paper.id == paper_id), PAPERS[0])


def spine_width_mm(pages, paper_id):
    """Largura estimada da lombada, em mm (uma casa)."""
    return round(max(0, int(pages)) * paper_by_id(paper_id).mm_per_page, 1)


# ----------------------------------------------------------------- ISBN e EAN-13

def _isbn13_check(first12):
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(first12))
    return str((10 - total % 10) % 10)


def normalize_isbn(text):
    """(isbn13, erro). Aceita ISBN-13 (978/979) ou ISBN-10, com ou sem hifens; vazio nao e erro."""
    raw = re.sub(r"[\s\-]", "", text or "").upper()
    if raw.startswith("ISBN"):
        raw = raw[4:].lstrip(":")
    if not raw:
        return "", ""
    if re.fullmatch(r"\d{9}[\dX]", raw):
        return _isbn10_to_13(raw)
    return _checked_isbn13(raw)


_ISBN_BAD_CHECK = "ISBN inválido: o dígito verificador não confere."


def _isbn10_to_13(raw):
    """ISBN-10 (pesos 10..1, modulo 11; X vale 10) convertido para 978 + 9 digitos + verificador."""
    total = sum((10 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(raw))
    if total % 11:
        return "", _ISBN_BAD_CHECK
    first12 = "978" + raw[:9]
    return first12 + _isbn13_check(first12), ""


def _checked_isbn13(raw):
    if not re.fullmatch(r"\d{13}", raw):
        return "", "ISBN inválido: use os 13 dígitos (ou os 10 do ISBN antigo)."
    if raw[:3] not in ("978", "979"):
        return "", "ISBN inválido: o ISBN-13 começa com 978 ou 979."
    if _isbn13_check(raw[:12]) != raw[12]:
        return "", _ISBN_BAD_CHECK
    return raw, ""


_L = ("0001101", "0011001", "0010011", "0111101", "0100011", "0110001", "0101111", "0111011", "0110111", "0001011")
_G = tuple("".join("1" if b == "0" else "0" for b in reversed(code)) for code in _L)
_R = tuple("".join("1" if b == "0" else "0" for b in code) for code in _L)
_PARITY = ("LLLLLL", "LLGLGG", "LLGGLG", "LLGGGL", "LGLLGG", "LGGLLG", "LGGGLL", "LGLGLG", "LGLGGL", "LGGLGL")


def ean13_modules(digits):
    """Os 95 modulos (1 = barra) do EAN-13 de 13 digitos."""
    parity = _PARITY[int(digits[0])]
    left = "".join((_L if kind == "L" else _G)[int(d)] for kind, d in zip(parity, digits[1:7], strict=True))
    right = "".join(_R[int(d)] for d in digits[7:])
    return "101" + left + "01010" + right + "101"


BARCODE_MODULE_MM = 0.33 * 0.85  # 85% do tamanho nominal, comum em livros
BARCODE_BAR_MM = 18.0


def isbn_label(typed, isbn13):
    """"ISBN 978-85-..." como o usuario digitou, se ja era o ISBN-13; senao, os 13 digitos."""
    typed = re.sub(r"^\s*ISBN[:\s]*", "", typed or "", flags=re.I).strip()
    return "ISBN " + (typed if re.sub(r"[\s\-]", "", typed) == isbn13 else isbn13)


def barcode_markup(isbn13, x, y, font_family, unit, label=""):
    """Codigo de barras sobre fundo branco, com o canto superior esquerdo em (x, y), em unidades.

    unit: unidades por mm (o codigo tem o mesmo tamanho em qualquer formato). Devolve (markup, largura, altura) em unidades."""
    module = BARCODE_MODULE_MM * unit
    quiet_left, quiet_right = 11 * module, 7 * module
    bars_h = BARCODE_BAR_MM * unit
    digit_size = module * 9
    label_size = module * 8
    pad = 2.5 * unit
    width = quiet_left + 95 * module + quiet_right + 2 * pad
    top = y + pad + label_size * 1.2
    height = (top - y) + bars_h + digit_size * 0.9 + pad
    parts = [f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}" fill="#FFFFFF"/>']
    label = label or "ISBN " + isbn13
    parts.append(f'<text x="{x + width / 2:.1f}" y="{y + pad + label_size:.1f}" font-family="{font_family}" '
                 f'font-size="{label_size:.1f}" font-weight="400" fill="#000000" text-anchor="middle">'
                 f"{html.escape(label)}</text>")
    start = x + pad + quiet_left
    modules = ean13_modules(isbn13)
    guards = {0, 1, 2, 45, 46, 47, 48, 49, 92, 93, 94}
    index = 0
    while index < 95:  # barras vizinhas viram um retangulo so (menos costura no PDF)
        if modules[index] == "1":
            end = index
            while end + 1 < 95 and modules[end + 1] == "1" and (end + 1 in guards) == (index in guards):
                end += 1
            long_bar = index in guards
            h = bars_h + (digit_size * 0.5 if long_bar else 0)
            parts.append(f'<rect x="{start + index * module:.2f}" y="{top:.1f}" width="{(end - index + 1) * module:.2f}" '
                         f'height="{h:.1f}" fill="#000000"/>')
            index = end + 1
        else:
            index += 1
    baseline = top + bars_h + digit_size * 0.8
    for text, center in ((isbn13[0], start - quiet_left / 2), (isbn13[1:7], start + 24 * module),
                         (isbn13[7:], start + 71 * module)):
        parts.append(f'<text x="{center:.1f}" y="{baseline:.1f}" font-family="{font_family}" '
                     f'font-size="{digit_size:.1f}" font-weight="400" fill="#000000" text-anchor="middle">'
                     f"{text}</text>")
    return "".join(parts), width, height


# ----------------------------------------------------------------- capa completa

@dataclass(frozen=True)
class Spread:
    svg: str
    width_mm: float  # com a sangria (a da direita e a de baixo arredondam para pontos inteiros)
    height_mm: float
    spine_mm: float
    overflow: bool  # a sinopse nao coube inteira
    trim_mm: tuple = (0.0, 0.0)  # tamanho de corte: contracapa + lombada + capa, sem a sangria


def spread_spine_mm(settings):
    """A lombada escolhida (spine_mm) ou, sem ela, a estimada pelas paginas e o papel."""
    if settings.spine_mm > 0:
        return min(settings.spine_mm, MAX_SPINE_MM)
    return spine_width_mm(settings.pages or DEFAULT_PAGES, settings.paper)


def _front_inner(settings, text, front_svg=""):
    svg = front_svg or render_cover_svg(settings, text)
    inner = re.search(r"<svg\b[^>]*>(.*)</svg>\s*$", svg, re.S).group(1)
    return re.sub(r"<title>.*?</title>", "", inner, count=1, flags=re.S)


def _synopsis(c, paragraphs, x, top, width, bottom, unit):
    """Sinopse em paragrafos, do maior tamanho que couber entre top e bottom; (y final, cortou?)."""
    family = c.t.body_family
    measure = text_measure(family, "400", False, 0.5)
    for size in (size for size in (27, 25, 23, 21, 19) if size >= MIN_SYNOPSIS_MM * unit):
        lines = []
        for paragraph in paragraphs:
            lines.extend(wrap_measured(paragraph, width, size, measure) + [""])
        lines = lines[:-1]
        if top + len(lines) * size * 1.45 <= bottom:
            break
    room = max(0, int((bottom - top) // (size * 1.45)))
    overflow = len(lines) > room
    if overflow:
        lines = lines[:room]
        if lines:
            lines[-1] = lines[-1].rstrip(" .,;:") + "…"
    y = top
    for line in lines:
        if line:
            c.text_lines([line], x, y, width, size, c.p.fg, family, "400", False, "left", spacing=1.0)
        y += size * 1.45
    return y, overflow


def _spine_text(c, x0, spine, height, title, author, unit):
    """Titulo (do alto) e autor (de baixo) ao longo da lombada, lidos de cima para baixo."""
    if spine < MIN_SPINE_TEXT_MM * unit:
        return ""
    safe = (BLEED_MM + SAFE_MM) * unit
    length = height - 2 * safe
    size = min(spine * 0.5, 64.0)
    title_measure = text_measure(c.title_family, c.t.title_weight, c.t.italic, c.t.width_factor)
    author_measure = text_measure(c.t.body_family, "600", False, 0.52)
    gap = 10 * unit
    # O autor encolhe (ou perde o fim) antes de tomar os 40% que o titulo tem garantidos.
    author_size, lines = fit_text(author, length * 0.6 - gap, size * 0.8, 0.52, 1, min_size=size * 0.48,
                                  measure=author_measure)
    author = lines[0] if lines else ""
    author_width = author_measure(author, author_size)
    room = max(length - author_width - gap, length * 0.4)
    title_size, lines = fit_text(title, room, size, c.t.width_factor, 1, min_size=size * 0.6, measure=title_measure)
    line = lines[0] if lines else ""
    color = c.p.on_accent
    center = x0 + spine / 2
    parts = [f'<g transform="translate({center:.1f},0) rotate(90)">']
    style = ' font-style="italic"' if c.t.italic else ""
    parts.append(f'<text x="{safe:.1f}" y="{title_size * 0.35:.1f}" font-family="{html.escape(c.title_family)}" '
                 f'font-size="{title_size:.1f}" font-weight="{c.t.title_weight}" fill="{color}" '
                 f'text-anchor="start"{style}>{html.escape(line)}</text>')
    parts.append(f'<text x="{height - safe:.1f}" y="{author_size * 0.35:.1f}" '
                 f'font-family="{html.escape(c.t.body_family)}" font-size="{author_size:.1f}" font-weight="600" '
                 f'fill="{color}" text-anchor="end">{html.escape(author)}</text>')
    parts.append("</g>")
    return "".join(parts)


def back_choice(settings, dominant=""):
    """Cor da contracapa: a escolhida ou, em automatico, a da paleta mais perto da cor que domina a
    frente (dominant, "#RRGGBB"; vazio = a cor de fundo). Assim a capa "cartaz", de fundo em cor de
    destaque, nao ganha uma contracapa clara que parece de outro livro."""
    if settings.back_color in ("bg", "accent"):
        return settings.back_color
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", dominant or ""):
        return "bg"
    template = get_template(settings.template_id) or list_templates()[0]
    palette = resolve_palette(template, settings)

    def distance(color):
        return sum((int(color[i:i + 2], 16) - int(dominant[i:i + 2], 16)) ** 2 for i in (1, 3, 5))

    return "accent" if distance(palette.accent) < distance(palette.bg) else "bg"


def _draw_back(back, settings, face_w, face_h, unit):
    """Contracapa em coordenadas da face (a sangria fica fora), com margem de seguranca em
    volta: titulo, fio, sinopse, editora e codigo de barras. Devolve se a sinopse transbordou."""
    p = back.p
    margin = (SAFE_MM + 5) * unit
    inner = face_w - 2 * margin
    y = back.title(margin, margin, inner, p.fg, size=78, max_lines=2, align="left")
    back.rect(margin, y + 40, 110, 8, p.accent)
    isbn13, _error = normalize_isbn(settings.isbn)
    code_w = code_h = 0.0
    if isbn13:
        _code, code_w, code_h = barcode_markup(isbn13, 0, 0, back.t.body_family, unit)  # so o tamanho
    bottom_band = max(code_h, 60.0)
    text_bottom = face_h - margin - bottom_band - 60
    paragraphs = [" ".join(block.split()) for block in re.split(r"\n\s*\n|\n", plain_text.clean(settings.back_text))
                  if block.strip()]
    overflow = False
    if paragraphs:
        _y, overflow = _synopsis(back, paragraphs, margin, y + 110, inner, text_bottom, unit)
    if back.text.publisher:
        back.publisher(margin, face_h - margin - 40, inner - code_w - 40, p.muted, align="left")
    if isbn13:
        code, code_w, code_h = barcode_markup(isbn13, face_w - margin - code_w, face_h - margin - code_h,
                                              back.t.body_family, unit, isbn_label(settings.isbn, isbn13))
        back.add(code)
    return overflow


def _guide_lines(bleed, spine_x, spine, total_w, total_h):
    """Linhas de corte e de dobra da previa, tracejadas."""
    dash = ' stroke-dasharray="12 8"'
    lines = [f'<line x1="{x:.1f}" y1="0" x2="{x:.1f}" y2="{total_h:.1f}" stroke="#E0218A" '
             f'stroke-width="2"{dash}/>' for x in (bleed, spine_x, spine_x + spine, total_w - bleed)]
    lines += [f'<line x1="0" y1="{yy:.1f}" x2="{total_w:.1f}" y2="{yy:.1f}" stroke="#E0218A" '
              f'stroke-width="2"{dash}/>' for yy in (bleed, total_h - bleed)]
    return lines


def render_spread_svg(settings, text, guides=False, back_color="bg", front_svg="",
                      page_size=page_sizes.A4):
    """Spread com contracapa, lombada e capa, com sangria. guides: linhas de corte e dobra (previa).
    back_color: "bg" ou "accent", a cor da contracapa (back_choice). page_size: o formato do livro
    (page_size.PAGE_SIZES), tamanho de corte de cada face."""
    template = get_template(settings.template_id) or list_templates()[0]
    unit = units_per_mm(page_size)
    trim_w, trim_h = page_sizes.PAGE_SIZES[page_size].width_mm, page_sizes.PAGE_SIZES[page_size].height_mm
    spine_mm = spread_spine_mm(settings)
    trim = (2 * trim_w + spine_mm, trim_h)
    # Arredondado para cima em pontos: a sobra vai para a sangria da direita e de baixo, que e cortada.
    width_mm = math.ceil(round((trim[0] + 2 * BLEED_MM) / POINT_MM, 6)) * POINT_MM
    height_mm = math.ceil(round((trim[1] + 2 * BLEED_MM) / POINT_MM, 6)) * POINT_MM
    total_w, total_h = width_mm * unit, height_mm * unit
    bleed, face_w, face_h = BLEED_MM * unit, trim_w * unit, trim_h * unit
    spine = spine_mm * unit
    spine_x = bleed + face_w

    back = Canvas(template, replace(settings, align="left"), text)
    spine_fill = back.p.accent
    if back_color == "accent":  # contracapa na cor de destaque: o texto passa a ser o legivel sobre ela
        back.p = replace(back.p, bg=back.p.accent, fg=back.p.on_accent, muted=back.p.on_accent,
                         accent=back.p.on_accent)
    p = back.p
    parts = [f'<rect x="0" y="0" width="{spine_x:.1f}" height="{total_h:.1f}" fill="{p.bg}"/>',
             f'<g transform="scale({total_h / HEIGHT:.5f})">'
             f"{texture_markup(settings.texture, p.bg, (p.fg, p.muted))}</g>"]

    overflow = _draw_back(back, settings, face_w, face_h, unit)
    defs = "".join(back.defs)
    parts.append(f'<g transform="translate({bleed:.1f},{bleed:.1f})">{defs}{"".join(back.parts)}</g>')

    # Frente: a capa de sempre, ampliada para cobrir a sangria de cima, de baixo e da direita
    # (o que passa da borda direita fica fora da pagina). Encostada na lombada.
    scale = total_h / HEIGHT
    parts.append(f'<g transform="translate({spine_x + spine:.1f},0) scale({scale:.5f})">'
                 f"{_front_inner(settings, text, front_svg)}</g>")

    # A lombada por ultimo: cobre a ponta das linhas de textura das duas faces.
    parts.append(f'<rect x="{spine_x:.1f}" y="0" width="{spine:.1f}" height="{total_h:.1f}" fill="{spine_fill}"/>')
    parts.append(_spine_text(back, spine_x, spine, total_h, back.text.title, back.text.author, unit))

    if guides:
        parts += _guide_lines(bleed, spine_x, spine, total_w, total_h)

    label = html.escape("Capa completa (contracapa, lombada e capa). " + alt_text(back.text), quote=True)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" version="1.1" '
           f'viewBox="0 0 {total_w:.1f} {total_h:.1f}" role="img" aria-label="{label}"><title>{label}</title>'
           f'{"".join(parts)}</svg>')
    return Spread(svg, width_mm, height_mm, spine_mm, overflow, trim)

