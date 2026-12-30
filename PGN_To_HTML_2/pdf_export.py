# -*- coding: utf-8 -*-
import io
import os
import shutil
import tempfile
from dataclasses import replace
from pathlib import Path

try:
    from . import book_index, chapters, chess_diagrams, qt_pdf
    from . import page_size as page_sizes
    from .html_export import build_css, gerar_html_final
    from .models import BookInfo
    from .safe_write import ensure_folder, write_bytes
except ImportError:
    import book_index
    import chapters
    import chess_diagrams
    import page_size as page_sizes
    import qt_pdf
    from html_export import build_css, gerar_html_final
    from models import BookInfo
    from safe_write import ensure_folder, write_bytes


def _copy_pdf_support_files(conversion_result, output_dir):
    chess_diagrams.copy_support_files(conversion_result.diagram_style, output_dir)

    if not conversion_result.diagram_assets:
        return

    # output_dir e uma pasta temporaria nova: Diagrams ainda nao existe.
    diagram_dir = os.path.join(output_dir, "Diagrams")
    os.makedirs(diagram_dir)
    for asset in conversion_result.diagram_assets:
        for asset_path in (asset.svg_path, asset.png_path):
            if asset_path and os.path.isfile(asset_path):
                shutil.copyfile(asset_path, os.path.join(diagram_dir, os.path.basename(asset_path)))


# Indice com numero de pagina pede folha numerada: os temas que nao numeram ganham o numero no pe.
PAGE_NUMBER_CSS = """
@page { @bottom-center { content: counter(page); font: 9pt Georgia, serif; } }
@page :first { @bottom-center { content: none; } }
"""


def _numbered_css(css_text, conversion_result):
    if css_text is None:
        css_text = build_css(diagram_style=conversion_result.diagram_style)
    return css_text if "counter(page)" in css_text else css_text + PAGE_NUMBER_CSS


def _write_book_html(html_path, conversion_result, css_text=None, info=None, timestamp=True, page_numbers=None):
    # CSS embutido e finalizado por gerar_html_final, como no HTML e no EPUB:
    # fontes de diagrama e regras de layout (sem elas o exercicio se partia).
    with open(html_path, "w", encoding="utf-8") as file_obj:
        file_obj.write(
            gerar_html_final(
                conversion_result.blocks,
                diagram_style=conversion_result.diagram_style,
                font_href=chess_diagrams.get_diagram_font_href(conversion_result.diagram_style),
                summaries=conversion_result.summaries,
                css_text=css_text,
                info=info,
                timestamp=timestamp,
                page_numbers=page_numbers,
            )
        )


def _render_pdf_with_playwright(html_path, pdf_path, page_size=page_sizes.A4):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Exportação PDF exige o PySide6 com Qt WebEngine (o mesmo da janela) "
            "ou o pacote 'playwright' ('python -m pip install playwright' e "
            "'python -m playwright install chromium')."
        ) from exc

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(Path(html_path).as_uri(), wait_until="networkidle")
            size = page_sizes.PAGE_SIZES[page_size]
            page.pdf(path=pdf_path, width=f"{size.width_mm}mm", height=f"{size.height_mm}mm", print_background=True,
                     margin=dict.fromkeys(("top", "right", "bottom", "left"), f"{size.margin_mm}mm"))
        finally:
            browser.close()


def default_pdf_renderer():
    """Qt WebEngine quando existe (já vem com a janela); senão, Playwright."""
    return qt_pdf.render_pdf_with_qt if qt_pdf.available() else _render_pdf_with_playwright


def write_pdf_file(pdf_path, conversion_result, css_text=None, renderer=None, info=None, timestamp=True,
                   cancel_event=None):
    if not conversion_result.blocks:
        raise RuntimeError("Não há conteúdo convertido para exportar em PDF.")

    # A capa ocupa a folha inteira. O Qt WebEngine ignora @page (margem
    # zero so na primeira pagina nao funciona): o livro sai do Chromium sem a
    # capa, com as margens de sempre, e a pagina da capa entra na frente.
    info = info or BookInfo()
    cover_pdf = info.cover.pdf if info.cover is not None else b""
    html_info = replace(info, cover=None) if cover_pdf else info

    with tempfile.TemporaryDirectory(prefix="pgn_pdf_") as temp_dir:
        html_path = os.path.join(temp_dir, "book.html")
        printed = os.path.join(temp_dir, "book.pdf")
        _copy_pdf_support_files(conversion_result, temp_dir)

        def print_book(page_numbers=None):
            _write_book_html(html_path, conversion_result, css_text=css_text, info=html_info, timestamp=timestamp,
                             page_numbers=page_numbers)
            _run_renderer(renderer or default_pdf_renderer(), html_path, printed, cancel_event, info.page_size)

        indexes = book_index.build_indexes(info.index, conversion_result.summaries)
        if indexes:
            css_text = _numbered_css(css_text, conversion_result)
        print_book()
        if indexes:
            # Os indices ficam no fim: por os numeros neles nao muda a pagina de nenhuma partida.
            pages = anchor_pages(printed)
            if all(summary.anchor in pages for summary in conversion_result.summaries):
                print_book(pages)
        ensure_folder(pdf_path)
        write_bytes(pdf_path, finished_pdf(printed, cover_pdf, info, page_labels=bool(indexes),
                                           outline=book_outline(conversion_result, indexes)))
    return pdf_path


def _run_renderer(pdf_renderer, html_path, printed, cancel_event, page_size=page_sizes.A4):
    if pdf_renderer is qt_pdf.render_pdf_with_qt:  # so ele sabe cancelar no meio (3.7)
        pdf_renderer(html_path, printed, cancel_event=cancel_event, page_size=page_size)
    elif pdf_renderer is _render_pdf_with_playwright:
        pdf_renderer(html_path, printed, page_size=page_size)
    else:
        pdf_renderer(html_path, printed)
    if not os.path.exists(printed):
        raise RuntimeError("A exportação PDF terminou sem criar o arquivo de saída.")


def anchor_pages(printed_path):
    """Ancora do HTML -> pagina (a partir de 1) em que ela saiu no PDF.

    O Chromium grava um destino para cada ancora que tem link, e o sumario e os indices tem todos."""
    from pypdf import PdfReader

    with PdfReader(printed_path) as reader:
        pages = {page.indirect_reference.idnum: number for number, page in enumerate(reader.pages, 1)}
        return {name.lstrip("/"): pages[target.page.idnum] for name, target in reader.named_destinations.items()}


def book_outline(conversion_result, indexes=()):
    """Marcadores do PDF: [(titulo, ancora, [(titulo, ancora)])] dos capitulos, das partidas e dos indices."""
    outline = []
    for part in chapters.parts(conversion_result.blocks, conversion_result.summaries):
        games = [(summary.title, summary.anchor, []) for summary in part.games if summary.anchor]
        outline += [(part.title, part.anchor, games)] if part.anchor else games
    return outline + [(index.title, index.id, []) for index in indexes]


def _add_outline(writer, book, outline, first_page):
    """O leitor de PDF mostra o sumario ao lado; cada marcador abre no ponto da pagina em que o titulo esta."""
    from pypdf.generic import Fit

    numbers = {page.indirect_reference.idnum: number for number, page in enumerate(book.pages, first_page)}
    places = {name.lstrip("/"): target for name, target in book.named_destinations.items()}

    def add(items, parent=None):
        for title, anchor, children in items:
            place = places.get(anchor)
            node = parent if place is None else writer.add_outline_item(
                title, numbers[place.page.idnum], parent, fit=Fit.xyz(top=place.top), is_open=False)
            add(children, node)

    add(outline)


def finished_pdf(printed_path, cover_pdf, info, page_labels=False, outline=()):
    """Bytes do livro impresso com a pagina da capa (se houver) na frente, titulo e autor nos
    metadados; os links internos ficam. page_labels: o leitor de PDF numera as paginas como o
    livro impresso, sem contar a capa."""
    from pypdf import PdfReader, PdfWriter

    book = PdfReader(printed_path)
    writer = PdfWriter()
    if cover_pdf:
        writer.append(PdfReader(io.BytesIO(cover_pdf)))
        if info.page_size != page_sizes.A4:  # a capa vem em A4, quase na mesma proporcao
            for page in writer.pages:
                page.scale_to(float(book.pages[0].mediabox.width), float(book.pages[0].mediabox.height))
    first_page = len(writer.pages)
    writer.append(book)
    _add_outline(writer, book, outline, first_page)
    if page_labels and cover_pdf:
        writer.set_page_label(0, 0, prefix="Capa")
        writer.set_page_label(1, len(writer.pages) - 1, style="/D")
    metadata = {key: value for key, value in (book.metadata or {}).items() if isinstance(value, str)}
    metadata["/Title"] = info.title
    if info.author:
        metadata["/Author"] = info.author
    writer.add_metadata(metadata)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()
