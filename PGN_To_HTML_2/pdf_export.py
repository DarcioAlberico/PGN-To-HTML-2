# -*- coding: utf-8 -*-
import io
import os
import shutil
import tempfile
from dataclasses import replace
from pathlib import Path

try:
    from . import chess_diagrams, qt_pdf
    from .html_export import gerar_html_final
    from .models import BookInfo
    from .safe_write import ensure_folder, write_bytes
except ImportError:
    import chess_diagrams
    import qt_pdf
    from html_export import gerar_html_final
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


def _write_pdf_html_bundle(html_path, conversion_result, css_text=None, info=None, timestamp=True):
    output_dir = os.path.dirname(html_path)
    os.makedirs(output_dir, exist_ok=True)
    _copy_pdf_support_files(conversion_result, output_dir)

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
            )
        )


def _render_pdf_with_playwright(html_path, pdf_path):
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
            page.pdf(path=pdf_path, format="A4", print_background=True)
        finally:
            browser.close()


def default_pdf_renderer():
    """Qt WebEngine quando existe (já vem com a janela); senão, Playwright."""
    return qt_pdf.render_pdf_with_qt if qt_pdf.available() else _render_pdf_with_playwright


def write_pdf_file(pdf_path, conversion_result, css_text=None, renderer=None, info=None, timestamp=True,
                   cancel_event=None):
    if not conversion_result.blocks:
        raise RuntimeError("Não há conteúdo convertido para exportar em PDF.")

    # A capa ocupa a folha A4 inteira. O Qt WebEngine ignora @page (margem
    # zero so na primeira pagina nao funciona): o livro sai do Chromium sem a
    # capa, com as margens de sempre, e a pagina A4 da capa entra na frente.
    info = info or BookInfo()
    cover_pdf = info.cover.pdf if info.cover is not None else b""
    html_info = replace(info, cover=None) if cover_pdf else info

    with tempfile.TemporaryDirectory(prefix="pgn_pdf_") as temp_dir:
        html_path = os.path.join(temp_dir, "book.html")
        printed = os.path.join(temp_dir, "book.pdf")
        _write_pdf_html_bundle(html_path, conversion_result, css_text=css_text, info=html_info, timestamp=timestamp)

        pdf_renderer = renderer or default_pdf_renderer()
        if pdf_renderer is qt_pdf.render_pdf_with_qt:  # so ele sabe cancelar no meio (3.7)
            pdf_renderer(html_path, printed, cancel_event=cancel_event)
        else:
            pdf_renderer(html_path, printed)
        if not os.path.exists(printed):
            raise RuntimeError("A exportação PDF terminou sem criar o arquivo de saída.")
        ensure_folder(pdf_path)
        write_bytes(pdf_path, finished_pdf(printed, cover_pdf, info))
    return pdf_path


def finished_pdf(printed_path, cover_pdf, info):
    """Bytes do livro impresso com a pagina da capa (se houver) na frente, titulo e autor nos
    metadados; os links internos ficam."""
    from pypdf import PdfReader, PdfWriter

    book = PdfReader(printed_path)
    writer = PdfWriter()
    if cover_pdf:
        writer.append(PdfReader(io.BytesIO(cover_pdf)))
    writer.append(book)
    metadata = {key: value for key, value in (book.metadata or {}).items() if isinstance(value, str)}
    metadata["/Title"] = info.title
    if info.author:
        metadata["/Author"] = info.author
    writer.add_metadata(metadata)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()
