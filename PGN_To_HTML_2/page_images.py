# -*- coding: utf-8 -*-
"""Imagens para conferir o resultado: paginas de um PDF e folha com varias capas lado a lado.

As paginas saem do Qt PDF (vem com o PySide6): nada mais para instalar. Chamar na thread principal.
"""
import io
import math

try:
    from . import cover_raster
except ImportError:
    import cover_raster


def pdf_pages(pdf_path, wanted=None, width=900):
    """([(numero, PNG)], total de paginas). wanted: numeros a partir de 1 (None: todas)."""
    from PySide6.QtCore import QSize, Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtPdf import QPdfDocument

    cover_raster._ensure_gui_app()
    document = QPdfDocument()
    if document.load(pdf_path) != QPdfDocument.Error.None_:
        raise RuntimeError(f"Não foi possível ler o PDF: {pdf_path}")
    try:
        total = document.pageCount()
        images = []
        for number in wanted or range(1, total + 1):
            if number > total:
                continue
            points = document.pagePointSize(number - 1)
            size = QSize(width, round(width * points.height() / points.width()))
            page = QImage(size, QImage.Format.Format_RGB32)
            page.fill(Qt.GlobalColor.white)  # a pagina vem com fundo transparente
            painter = QPainter(page)
            painter.drawImage(0, 0, document.render(number - 1, size))
            painter.end()
            images.append((number, cover_raster.image_to_png_bytes(page)))
    finally:
        document.close()
    return images, total


GAP, LABEL_HEIGHT = 24, 34


def contact_sheet(items, columns=0, width=360):
    """PNG com as imagens [(rotulo, PNG)] em grade, cada uma com o rotulo embaixo."""
    from PIL import Image, ImageDraw, ImageFont

    columns = columns or min(4, math.ceil(math.sqrt(len(items))))
    pictures = []
    for label, data in items:
        with Image.open(io.BytesIO(data)) as picture:
            picture = picture.convert("RGB")
            pictures.append((label, picture.resize((width, round(width * picture.height / picture.width)))))
    cell = max(picture.height for _label, picture in pictures) + LABEL_HEIGHT
    rows = math.ceil(len(pictures) / columns)
    sheet = Image.new("RGB", (GAP + columns * (width + GAP), GAP + rows * (cell + GAP)), "#D9DCE1")
    draw, font = ImageDraw.Draw(sheet), ImageFont.load_default(size=17)
    for index, (label, picture) in enumerate(pictures):
        x, y = GAP + index % columns * (width + GAP), GAP + index // columns * (cell + GAP)
        sheet.paste(picture, (x, y))
        draw.text((x, y + picture.height + 8), label, fill="#111111", font=font)
    buffer = io.BytesIO()
    sheet.save(buffer, "PNG", optimize=True)
    return buffer.getvalue()
