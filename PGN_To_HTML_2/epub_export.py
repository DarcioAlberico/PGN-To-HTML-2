# -*- coding: utf-8 -*-
"""Exportação EPUB a partir do ConversionResult (blocos HTML e ativos)."""
import hashlib
import html
import io
import os
import re

try:
    from . import book_index, chapters, chess_diagrams, css_vars
    from .html_export import build_css, finalize_css, strip_dark_adapt, title_page_html
    from .models import BookInfo
    from .reproducible import FIXED_DATETIME, freeze_zip_timestamps
    from .safe_write import ensure_folder, replacing
except ImportError:
    import book_index
    import chapters
    import chess_diagrams
    import css_vars
    from html_export import build_css, finalize_css, strip_dark_adapt, title_page_html
    from models import BookInfo
    from reproducible import FIXED_DATETIME, freeze_zip_timestamps
    from safe_write import ensure_folder, replacing

try:
    from ebooklib import epub

    HAS_EPUB = True
except ImportError:
    HAS_EPUB = False


def content_identifier(title, css_text, blocks):
    """urn:sha1 do titulo, do CSS e dos blocos: mesmo livro, mesmo identificador."""
    digest = hashlib.sha1()
    for part in (title, css_text, *blocks):
        digest.update(part.encode("utf-8"))
        digest.update(b"\0")
    return "urn:sha1:" + digest.hexdigest()


def write_epub_file(epub_path, conversion_result, css_text=None, info=None, timestamp=True):
    """Grava o EPUB do livro. Usada pela janela e pela linha de comando.

    Cada capitulo liga style/style.css por add_link: o ebooklib descarta o
    <head> que vem no conteudo, e sem o link o livro abria sem CSS (no estilo
    Merida, os diagramas viravam letras soltas).

    O identificador vem do conteudo: o mesmo livro mantem o mesmo id nos
    leitores. timestamp=False fixa a data de modificacao e as datas do zip
    (RNF-05).
    """
    if not HAS_EPUB:
        raise RuntimeError("Exportação EPUB indisponível: instale 'ebooklib'.")

    diagram_style = conversion_result.diagram_style
    if css_text is None:
        css_text = build_css(diagram_style=diagram_style)

    info = info or BookInfo()
    # Leitores de EPUB nem sempre entendem var(): o CSS vai com as variaveis resolvidas (UI-RF-22).
    # O bloco do modo escuro do leitor sai: resolvido, ele poria texto claro sobre o fundo claro.
    final_css = css_vars.resolve(strip_dark_adapt(finalize_css(css_text, diagram_style)))
    index_pages = _index_pages(conversion_result, info)
    if index_pages:
        final_css += "\n" + book_index.INDEX_CSS
    if any(map(chapters.is_chapter, conversion_result.blocks)):
        final_css += "\n" + chapters.CHAPTER_CSS
    book = epub.EpubBook()
    book.set_identifier(content_identifier(
        info.title, final_css, conversion_result.blocks + [body for _index, body in index_pages]))
    _set_book_metadata(book, info)
    has_cover = _add_epub_cover(book, info.cover)
    book.add_item(
        epub.EpubItem(
            uid="style",
            file_name="style/style.css",
            media_type="text/css",
            content=final_css.encode("utf-8"),
        )
    )
    _add_epub_font_items(book, diagram_style)

    pages = _add_chapters(book, conversion_result)
    _add_epub_diagram_items(book, conversion_result.diagram_assets)

    index_items = [_add_page(book, index.id, index.title, body) for index, body in index_pages]
    book.toc = _nested_toc(pages, conversion_result.blocks) + index_items
    title_page = _add_title_page(book, info, len(conversion_result.summaries))
    footer = [_add_page(book, "rodape", "Rodapé", f"<footer><p>{html.escape(info.footer)}</p></footer>")] if info.footer else []
    book.spine = (["cover"] if has_cover else []) + [title_page, "nav"] + pages + index_items + footer
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    # Sem raise_exceptions o ebooklib engole o erro de gravacao e o livro "sai" sem existir.
    options = {"raise_exceptions": True, **({} if timestamp else {"mtime": FIXED_DATETIME})}
    # Em memoria: no erro o ebooklib larga o zip aberto, e o Windows nao apaga arquivo aberto.
    content = io.BytesIO()
    epub.write_epub(content, book, options)
    ensure_folder(epub_path)
    with replacing(epub_path) as draft:
        with open(draft, "wb") as file_obj:
            file_obj.write(content.getvalue())
        if not timestamp:
            freeze_zip_timestamps(draft)


def _index_pages(conversion_result, info):
    """(indice, HTML) de cada indice pedido; os links vao para o capitulo de cada partida."""
    anchors = book_index.block_anchors(conversion_result.blocks)
    return [(index, book_index.index_html(index, href=lambda anchor: f"{_chapter_file(anchors[anchor])}#{anchor}"))
            for index in book_index.build_indexes(info.index, conversion_result.summaries)]


def _chapter_file(position):
    return f"p{position + 1}.xhtml"


def _set_book_metadata(book, info):
    """Titulo, autor, editora, subtitulo, idioma e metadados de acessibilidade."""
    book.set_title(info.title)
    if info.author:
        book.add_author(info.author)
    if info.publisher:
        book.add_metadata("DC", "publisher", info.publisher)
    if info.subtitle:
        book.add_metadata("DC", "description", info.subtitle)
    book.set_language(LANGUAGE)
    _add_accessibility_metadata(book)


def _add_chapters(book, conversion_result):
    """Um arquivo por partida (ou capitulo), com o titulo do sumario e o link para o CSS."""
    pages = []
    titles = conversion_result.block_titles
    for index, content in enumerate(conversion_result.blocks, 1):
        chapter_title = titles[index - 1] if index - 1 < len(titles) else f"Partida {index}"
        chapter = epub.EpubHtml(title=chapter_title, file_name=_chapter_file(index - 1), lang=LANGUAGE)
        chapter.content = f"<html><head></head><body>{content}</body></html>".encode("utf-8")
        chapter.add_link(href="style/style.css", rel="stylesheet", type="text/css")
        book.add_item(chapter)
        pages.append(chapter)
    return pages


def _nested_toc(pages, blocks):
    """As partidas dentro do capitulo delas. Capitulo sem partida entra sozinho: lista vazia e EPUB invalido."""
    groups = [(None, [])]
    for page, block in zip(pages, blocks, strict=True):
        if chapters.is_chapter(block):
            groups.append((page, []))
        else:
            groups[-1][1].append(page)
    nested = groups[0][1]
    return nested + [(chapter, inside) if inside else chapter for chapter, inside in groups[1:]]


LANGUAGE = "pt-BR"
# Metadados de acessibilidade do EPUB (UI-RF-20, B13; EPUB Accessibility 1.1).
ACCESSIBILITY_METADATA = (
    ("schema:accessMode", "textual"),
    ("schema:accessMode", "visual"),
    ("schema:accessModeSufficient", "textual"),
    ("schema:accessibilityFeature", "alternativeText"),
    ("schema:accessibilityFeature", "tableOfContents"),
    ("schema:accessibilityFeature", "readingOrder"),
    ("schema:accessibilityHazard", "none"),
    ("schema:accessibilitySummary",
     "Livro de partidas de xadrez. Cada diagrama tem texto alternativo com o lance e quem joga; "
     "o sumário e a ordem de leitura seguem as partidas."),
)


def _add_accessibility_metadata(book):
    for prop, value in ACCESSIBILITY_METADATA:
        book.add_metadata(None, "meta", value, {"property": prop})


def _add_title_page(book, info, game_count):
    """Folha de rosto como primeira pagina de leitura (D5)."""
    return _add_page(book, "folha-de-rosto", "Folha de rosto", title_page_html(info, game_count))


def _add_page(book, uid, title, body):
    """Pagina que nao e partida (folha de rosto, indices, rodape), com o CSS do livro."""
    page = epub.EpubHtml(uid=uid, title=title, file_name=f"{uid}.xhtml", lang=LANGUAGE)
    page.content = f"<html><head></head><body>{body}</body></html>".encode("utf-8")
    page.add_link(href="style/style.css", rel="stylesheet", type="text/css")
    book.add_item(page)
    return page


def _add_epub_cover(book, cover):
    """Capa em PNG (a imagem de capa do EPUB) e a pagina de capa no inicio da leitura."""
    if cover is None or not cover.png:
        return False
    book.set_cover("cover.png", cover.png, create_page=True)
    # A pagina da capa entra na leitura (primeira pagina): fora dela (linear="no", o padrao do
    # ebooklib) o epubcheck pede um link para ela (OPF-096).
    for item in book.get_items():
        if isinstance(item, epub.EpubCoverHtml):
            item.is_linear = True
    return True


def _add_epub_font_items(book, diagram_style):
    for file_name, file_bytes in chess_diagrams.get_support_file_bytes(diagram_style).items():
        book.add_item(
            epub.EpubItem(
                uid=f"style_{file_name}",
                file_name=f"style/Fonts/{file_name}",
                media_type=chess_diagrams.get_support_file_media_type(file_name),
                content=file_bytes,
            )
        )


def _item_id(file_name):
    """id do manifesto: nome XML (sem "/"; epubcheck RSC-005). "Diagrams/d.png" -> "Diagrams_d.png"."""
    item_id = re.sub(r"[^A-Za-z0-9_.-]", "_", file_name)
    return item_id if re.match(r"[A-Za-z_]", item_id) else "_" + item_id


def _add_epub_diagram_items(book, diagram_assets):
    added = set()
    for asset in diagram_assets:
        for asset_path, media_type in ((asset.svg_path, "image/svg+xml"), (asset.png_path, "image/png")):
            file_name = "Diagrams/" + os.path.basename(asset_path)
            if file_name in added or not os.path.isfile(asset_path):
                continue
            added.add(file_name)
            with open(asset_path, "rb") as file_obj:
                book.add_item(
                    epub.EpubItem(uid=_item_id(file_name), file_name=file_name, media_type=media_type,
                                  content=file_obj.read())
                )
