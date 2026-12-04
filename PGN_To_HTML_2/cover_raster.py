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
except ImportError:
    from cover import HEIGHT, WIDTH, CoverText, alt_text, cover_errors, render_cover_svg, set_text_measurer
    from models import BookCover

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
    """QImage da capa com a largura pedida (altura 3/2)."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter

    renderer = _renderer(svg_text)
    height = round(width * HEIGHT / WIDTH)
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.white)
    painter = QPainter(image)
    painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
                           | QPainter.RenderHint.SmoothPixmapTransform)
    renderer.render(painter)
    painter.end()
    return image


def svg_to_png_bytes(svg_text, width=WIDTH):
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice

    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not svg_to_image(svg_text, width).save(buffer, "PNG"):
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


def _paint_pdf(svg_text, target, title):
    """Uma folha A4 inteira, sem margem (target: caminho ou QIODevice).

    Em vetor; com degrade transparente (so nos modelos com foto), como imagem
    de 300 dpi, porque o motor de PDF do Qt nao desenha esse degrade."""
    from PySide6.QtCore import QMarginsF, QRectF
    from PySide6.QtGui import QPageLayout, QPageSize, QPainter, QPdfWriter

    raster = has_alpha_gradient(svg_text)
    source = svg_to_image(svg_text, round(A4_WIDTH_MM / 25.4 * PDF_DPI)) if raster else _renderer(svg_text)
    writer = QPdfWriter(target)
    writer.setTitle(title)
    writer.setCreator("PGN To HTML 2")
    writer.setResolution(PDF_DPI)
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter)
    painter = QPainter(writer)
    if raster:
        painter.drawImage(QRectF(0, 0, writer.width(), writer.height()), source)
    else:
        source.render(painter)
    painter.end()


def write_cover_pdf(svg_text, pdf_path, title=""):
    _paint_pdf(svg_text, pdf_path, title)
    if not os.path.isfile(pdf_path):
        raise RuntimeError("A exportação da capa em PDF terminou sem criar o arquivo.")


def svg_to_pdf_bytes(svg_text, title=""):
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice

    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    _paint_pdf(svg_text, buffer, title)
    buffer.close()
    return bytes(data.data())


def write_cover_file(svg_text, path, title=""):
    """Grava a capa avulsa conforme a extensao: .svg, .png (2480 px: 300 dpi na folha A4) ou .pdf (A4)."""
    extension = os.path.splitext(path)[1].lower()
    if extension == ".svg":
        with open(path, "w", encoding="utf-8") as file_obj:
            file_obj.write('<?xml version="1.0" encoding="UTF-8"?>\n' + svg_text)
    elif extension == ".png":
        with open(path, "wb") as file_obj:
            file_obj.write(svg_to_png_bytes(svg_text, PRINT_WIDTH_PX))
    elif extension == ".pdf":
        write_cover_pdf(svg_text, path, title)
    else:
        raise ValueError(f"Formato de capa não suportado: {extension} (use .png, .svg ou .pdf)")


def build_book_cover(settings, info, png_width=EBOOK_WIDTH_PX):
    """BookCover para os exportadores. Titulo e autor sao obrigatorios (ValueError)."""
    text = CoverText.from_info(info)
    errors = cover_errors(text.title, text.author)
    if errors:
        raise ValueError(" ".join(errors.values()))
    svg = render_cover_svg(settings, text)
    # O PNG de impressao (300 dpi, ~0,4 s) nao e feito aqui, na thread da janela: o DOCX o gera ao
    # exportar, na thread de fundo (docx_export._print_png).
    return BookCover(svg=svg, png=svg_to_png_bytes(svg, png_width), alt=alt_text(text),
                     pdf=svg_to_pdf_bytes(svg, text.title))


# A quebra de linha das capas passa a medir com a fonte de verdade (antes: estimativa por
# caractere, que deixava nomes longos em maiusculas passarem da margem).
set_text_measurer(qt_text_width)
