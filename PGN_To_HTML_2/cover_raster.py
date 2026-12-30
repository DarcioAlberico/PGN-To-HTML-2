# -*- coding: utf-8 -*-
"""SVG da capa -> PNG ou PDF, com o QtSvg (ja vem com o PySide6 da janela).

Na linha de comando nao ha QApplication: cria-se um offscreen
(o texto precisa do banco de fontes do Qt). Chamar na thread principal.

O QtSvg le font-family como UM nome: "Georgia, serif" ou "serif" nao casam com
nada e o texto sai na fonte padrao, que pode ser uma fonte de xadrez (glifos de
pecas no lugar das letras). qt_font_families troca cada lista pela primeira
familia instalada; o SVG gravado no livro continua com a lista (navegadores).
"""
import html
import os
import re
from functools import lru_cache

try:
    from .cover import HEIGHT, WIDTH, CoverText, alt_text, cover_errors, render_cover_svg, set_text_measurer
    from .models import BookCover
    from .safe_write import write_bytes, write_text
except ImportError:
    from cover import HEIGHT, WIDTH, CoverText, alt_text, cover_errors, render_cover_svg, set_text_measurer
    from models import BookCover
    from safe_write import write_bytes, write_text

_app = None  # QGuiApplication criado aqui (fora da janela); mantido vivo
GENERIC_FAMILIES = {
    "serif": ("Georgia", "Times New Roman", "DejaVu Serif", "Liberation Serif"),
    "sans-serif": ("Segoe UI", "Arial", "Helvetica", "DejaVu Sans", "Liberation Sans"),
}
LAST_RESORT = ("Segoe UI", "Arial", "Helvetica", "DejaVu Sans", "Liberation Sans")


def _ensure_gui_app():
    global _app
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QApplication

    # QApplication (e nao QGuiApplication): se depois, no mesmo processo, uma
    # janela for aberta, ela encontra uma aplicacao que aceita widgets.
    if QCoreApplication.instance() is None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"))
        _app = QApplication([])


_MEASURE_PX = 100  # mede neste tamanho e escala: o Qt arredonda o tamanho em pixels


@lru_cache(maxsize=1)
def _installed_families_cached():
    return _installed_families()


@lru_cache(maxsize=8192)
def _width_at_100px(text, family_list, weight, italic):
    from PySide6.QtGui import QFont, QFontMetricsF

    font = QFont(pick_family(family_list, _installed_families_cached()))
    font.setPixelSize(_MEASURE_PX)
    font.setWeight(QFont.Weight(int(weight or 400)))
    font.setItalic(bool(italic))
    return QFontMetricsF(font).horizontalAdvance(text)


def qt_text_width(text, family_list, size, weight="400", italic=False):
    """Largura do texto na fonte que desenha a capa (a mesma escolha de pick_family)."""
    _ensure_gui_app()
    return _width_at_100px(text, html.unescape(family_list), str(weight), bool(italic)) * size / _MEASURE_PX


def _installed_families():
    from PySide6.QtGui import QFontDatabase

    return {family.lower(): family for family in QFontDatabase.families()}


def pick_family(family_list, installed):
    """Primeira familia instalada de uma lista CSS; genericas viram uma familia concreta."""
    candidates = []
    for name in family_list.split(","):
        name = name.strip().strip("'\"")
        candidates.extend(GENERIC_FAMILIES.get(name.lower(), (name,)))
    for name in (*candidates, *LAST_RESORT):
        if name.lower() in installed:
            return installed[name.lower()]
    return next(iter(installed.values()), "")


def qt_font_families(svg_text):
    _ensure_gui_app()
    installed = _installed_families()
    cache = {}

    def replace(match):
        value = html.unescape(match.group(1))
        if value not in cache:
            cache[value] = pick_family(value, installed)
        return f'font-family="{cache[value]}"'

    return re.sub(r'font-family="([^"]*)"', replace, svg_text)



def _renderer(svg_text):
    from PySide6.QtCore import QByteArray
    from PySide6.QtSvg import QSvgRenderer

    _ensure_gui_app()
    renderer = QSvgRenderer(QByteArray(qt_font_families(svg_text).encode("utf-8")))
    if not renderer.isValid():
        raise ValueError("SVG da capa inválido.")
    return renderer


def svg_to_image(svg_text, width=WIDTH):
    """QImage da capa com a largura pedida, na proporcao do viewBox (A4 na capa; a capa completa
    para grafica e mais larga)."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter

    renderer = _renderer(svg_text)
    box = renderer.viewBoxF()
    height = round(width * (box.height() / box.width() if box.width() > 0 else HEIGHT / WIDTH))
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.white)
    painter = QPainter(image)
    painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
                           | QPainter.RenderHint.SmoothPixmapTransform)
    renderer.render(painter)
    painter.end()
    return image


def svg_to_png_bytes(svg_text, width=WIDTH):
    return image_to_png_bytes(svg_to_image(svg_text, width))


def image_to_png_bytes(image):
    """PNG de uma QImage."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice

    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise RuntimeError("Não foi possível gerar o PNG da capa.")
    buffer.close()
    return bytes(data.data())


PDF_DPI = 300
A4_WIDTH_MM = 210
EBOOK_WIDTH_PX = 1600  # capa de EPUB: o que as lojas de e-book pedem
PRINT_WIDTH_PX = round(A4_WIDTH_MM / 25.4 * PDF_DPI)  # 2480 px: 300 dpi na folha A4


def has_alpha_gradient(svg_text):
    """Degrade com transparencia (stop-opacity < 1), que o QPdfWriter pinta de preto solido."""
    return any(float(value) < 1 for value in re.findall(r'stop-opacity="([0-9.]+)"', svg_text))


def _paint_pdf(svg_text, target, title, page_mm=None):
    """Uma pagina inteira, sem margem (target: QIODevice): A4 ou page_mm (largura, altura).

    Em vetor; com degrade transparente (so nos modelos com foto), como imagem
    de 300 dpi, porque o motor de PDF do Qt nao desenha esse degrade."""
    from PySide6.QtCore import QMarginsF, QRectF, QSizeF
    from PySide6.QtGui import QPageLayout, QPageSize, QPainter, QPdfWriter

    raster = has_alpha_gradient(svg_text)
    width_mm = page_mm[0] if page_mm else A4_WIDTH_MM
    source = svg_to_image(svg_text, round(width_mm / 25.4 * PDF_DPI)) if raster else _renderer(svg_text)
    writer = QPdfWriter(target)
    writer.setTitle(title)
    writer.setCreator("PGN To HTML 2")
    writer.setResolution(PDF_DPI)
    writer.setPageSize(QPageSize(QSizeF(*page_mm), QPageSize.Unit.Millimeter) if page_mm
                       else QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter)
    painter = QPainter(writer)
    if raster:
        painter.drawImage(QRectF(0, 0, writer.width(), writer.height()), source)
    else:
        source.render(painter)
    painter.end()


def write_cover_pdf(svg_text, pdf_path, title="", page_mm=None):
    # Pintar direto no arquivo nao acusa erro quando ele esta aberto em outro programa.
    write_bytes(pdf_path, svg_to_pdf_bytes(svg_text, title, page_mm))


def svg_to_pdf_bytes(svg_text, title="", page_mm=None):
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice

    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    _paint_pdf(svg_text, buffer, title, page_mm)
    buffer.close()
    return bytes(data.data())


def write_cover_file(svg_text, path, title="", page_mm=None):
    """Grava a capa avulsa conforme a extensao: .svg, .png (2480 px: 300 dpi na folha A4) ou
    .pdf (A4 ou page_mm)."""
    extension = os.path.splitext(path)[1].lower()
    if extension == ".svg":
        write_text(path, '<?xml version="1.0" encoding="UTF-8"?>\n' + svg_text)
    elif extension == ".png":
        write_bytes(path, svg_to_png_bytes(svg_text, PRINT_WIDTH_PX))
    elif extension == ".pdf":
        write_cover_pdf(svg_text, path, title, page_mm)
    else:
        raise ValueError(f"Formato de capa não suportado: {extension} (use .png, .svg ou .pdf)")


def build_book_cover(settings, info, png_width=EBOOK_WIDTH_PX):
    """BookCover para os exportadores. Titulo e autor sao obrigatorios (ValueError)."""
    text = CoverText.from_info(info)
    errors = cover_errors(text.title, text.author)
    if errors:
        raise ValueError(" ".join(errors.values()))
    return book_cover_from_svg(render_cover_svg(settings, text), text, png_width)


def book_cover_from_svg(svg, text, png_width=EBOOK_WIDTH_PX):
    """BookCover de um SVG pronto: o do catalogo ou o desenhado pelo usuario (cover_svg)."""
    # O PNG de impressao (300 dpi, ~0,4 s) nao e feito aqui, na thread da janela: o DOCX o gera ao
    # exportar, na thread de fundo (docx_export._print_png).
    return BookCover(svg=svg, png=svg_to_png_bytes(svg, png_width), alt=alt_text(text),
                     pdf=svg_to_pdf_bytes(svg, text.title), html_svg=outline_text(svg))


# ---------------------------------------------------------------- textos em contornos (HTML)

_TEXT_TAG = re.compile(r"<text\b([^>]*)>([^<]*)</text>")
_ATTRIBUTE = re.compile(r'([\w:-]+)="([^"]*)"')
_FONT_ATTRIBUTES = {"x", "y", "font-family", "font-size", "font-weight", "font-style", "letter-spacing",
                    "text-anchor"}


@lru_cache(maxsize=4096)
def _glyph_path_at_100px(text, family, weight, italic, spacing):
    """Contorno do texto (linha de base em y=0) e o avanco, com a fonte a 100 px."""
    from PySide6.QtGui import QFont, QFontMetricsF, QPainterPath

    font = QFont(family)
    font.setPixelSize(_MEASURE_PX)
    font.setWeight(QFont.Weight(weight))
    font.setItalic(italic)
    if spacing:
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    path = QPainterPath()
    path.addText(0, 0, font, text)
    elements = tuple((path.elementAt(i).type.value, path.elementAt(i).x, path.elementAt(i).y)
                     for i in range(path.elementCount()))
    return elements, QFontMetricsF(font).horizontalAdvance(text)


def _path_data(elements, scale, dx, dy):
    parts = []
    curve = []
    for kind, x, y in elements:
        point = f"{x * scale + dx:.1f} {y * scale + dy:.1f}"
        if kind == 0:  # MoveTo
            parts.append("M" + point)
        elif kind == 1:  # LineTo
            parts.append("L" + point)
        elif kind == 2:  # CurveTo: 1o ponto de controle; os dois seguintes sao CurveToData
            curve = [point]
        else:
            curve.append(point)
            if len(curve) == 3:
                parts.append("C" + " ".join(curve))
    return "".join(parts)


def outline_text(svg_text):
    """O SVG com cada <text> trocado pelo contorno das letras, na fonte que desenha o PNG e o PDF.

    O HTML levava os textos com nomes de fonte (Georgia, Palatino...): aberto num computador sem
    essas fontes, o navegador trocava a fonte do titulo. Em contornos, a capa e igual em qualquer
    lugar; o texto continua no aria-label e no <title> do SVG, para leitores de tela. Um <text> que
    nao der para converter (fonte sem contorno) fica como estava."""
    _ensure_gui_app()
    installed = _installed_families_cached()

    def replace(match):
        attributes = dict(_ATTRIBUTE.findall(match.group(1)))
        content = html.unescape(match.group(2))
        try:
            size = float(attributes["font-size"])
            spacing = float(attributes.get("letter-spacing", 0)) * _MEASURE_PX / size
            family = pick_family(html.unescape(attributes.get("font-family", "")), installed)
            elements, advance = _glyph_path_at_100px(
                content, family, int(attributes.get("font-weight", 400)),
                attributes.get("font-style") == "italic", round(spacing, 2))
            scale = size / _MEASURE_PX
            x, y = float(attributes.get("x", 0)), float(attributes.get("y", 0))
        except (KeyError, ValueError):
            return match.group(0)
        if not elements:
            return match.group(0) if content.strip() else ""
        anchor = {"middle": 0.5, "end": 1.0}.get(attributes.get("text-anchor"), 0.0)
        data = _path_data(elements, scale, x - advance * scale * anchor, y)
        rest = "".join(f' {name}="{value}"' for name, value in attributes.items() if name not in _FONT_ATTRIBUTES)
        return f'<path d="{data}"{rest}/>'

    return _TEXT_TAG.sub(replace, svg_text)


# A quebra de linha das capas passa a medir com a fonte de verdade (antes: estimativa por
# caractere, que deixava nomes longos em maiusculas passarem da margem).
set_text_measurer(qt_text_width)


# ---------------------------------------------------------------- contraste real dos textos

_TEXT_ELEMENT = re.compile(r"<text\b[^>]*>.*?</text>", re.S)
_TEXT_PARTS = re.compile(
    r'<text x="([\d.]+)" y="([\d.]+)" font-family="([^"]*)" font-size="([\d.]+)"(?: font-weight="(\d+)")?'
    r' fill="(#[0-9A-Fa-f]{6})" text-anchor="(\w+)"([^>]*)>([^<]*)</text>')
LARGE_TEXT = 36  # 18 pt na folha A4 (1 unidade = 0,175 mm): texto grande da WCAG, minimo 3:1
SAMPLE_WIDTH = 600


def _luminance(red, green, blue):
    def channel(value):
        value /= 255
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
    return 0.2126 * channel(red) + 0.7152 * channel(green) + 0.0722 * channel(blue)


def text_contrasts(svg_text):
    """[(texto, contraste, minimo)] de cada texto, medido sobre o que esta desenhado atras dele.

    A capa e desenhada sem os textos; sob cada texto, o contraste e o do pixel de fundo no 10o
    percentil (pior caso, sem se deixar levar por um ou outro pixel de borda). Minimo da WCAG:
    3:1 para texto grande, 4,5:1 para o resto."""
    background = svg_to_image(_TEXT_ELEMENT.sub("", svg_text), SAMPLE_WIDTH)
    scale = SAMPLE_WIDTH / WIDTH
    results = []
    for x, y, family, size, weight, fill, anchor, rest, content in _TEXT_PARTS.findall(svg_text):
        content = html.unescape(content).strip()
        if not content:
            continue
        size, x, y = float(size), float(x), float(y)
        spacing = re.search(r'letter-spacing="([\d.]+)"', rest)
        width = qt_text_width(content, family, size, weight or "400", "italic" in rest)
        width += float(spacing.group(1)) * len(content) if spacing else 0
        left = {"start": x, "middle": x - width / 2, "end": x - width}.get(anchor, x)
        text_luminance = _luminance(*(int(fill[i:i + 2], 16) for i in (1, 3, 5)))
        ratios = []
        for px in range(max(0, int(left * scale)), min(background.width(), int((left + width) * scale)), 2):
            for py in range(max(0, int((y - size * 0.7) * scale)), min(background.height(), int(y * scale)), 2):
                color = background.pixelColor(px, py)
                bg_luminance = _luminance(color.red(), color.green(), color.blue())
                high, low = max(text_luminance, bg_luminance), min(text_luminance, bg_luminance)
                ratios.append((high + 0.05) / (low + 0.05))
        if ratios:
            ratios.sort()
            results.append((content, round(ratios[len(ratios) // 10], 2), 3.0 if size >= LARGE_TEXT else 4.5))
    return results



# ---------------------------------------------------------------- capa completa para grafica

def dominant_color(svg_text, sample_width=48):
    """A cor que mais aparece na capa ("#RRGGBB"), numa versao pequena."""
    from collections import Counter

    image = svg_to_image(svg_text, sample_width)
    counts = Counter(image.pixelColor(x, y).name().upper()
                     for y in range(image.height()) for x in range(image.width()))
    return counts.most_common(1)[0][0]


def build_spread(settings, text, guides=False, front_svg="", page_size="a4"):
    """cover_spread.Spread com a cor da contracapa resolvida (em automatico, pela cor da frente).

    front_svg: a frente desenhada pelo usuario (cover_svg); vazio = a do modelo. page_size: o
    formato do livro (page_size.PAGE_SIZES)."""
    try:
        from . import cover_spread
    except ImportError:
        import cover_spread

    dominant = "" if settings.back_color else dominant_color(front_svg or render_cover_svg(settings, text))
    return cover_spread.render_spread_svg(settings, text, guides, cover_spread.back_choice(settings, dominant),
                                          front_svg, page_size)


def write_spread_pdf(spread, path, title=""):
    """PDF RGB da capa completa no tamanho final com a sangria (spread.width_mm x spread.height_mm)."""
    write_cover_pdf(spread.svg, path, title, (spread.width_mm, spread.height_mm))
