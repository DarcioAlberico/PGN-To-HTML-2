# -*- coding: utf-8 -*-
"""DOCX a partir dos elementos de página (page.py).

Substitui o DocxBlockParser, que relia o HTML. Cada elemento vira os mesmos
parágrafos, com a mesma formatação que o parser antigo aplicava por classe
CSS (o golden DOCX de F2 prova a equivalência).
"""
import io
import os
import re
import tempfile

try:
    from . import book_index, chapters, chess_diagrams, docx_fonts
    from .html_export import footer_lines, title_page_lines, toc_meta_parts
    from .models import BookInfo
    from .page_size import PAGE_SIZES
    from .reproducible import freeze_zip_timestamps
    from .safe_write import ensure_folder, replacing
    from .page import (
        AnalysisLinks,
        ChapterPage,
        Comment,
        Exercise,
        Figure,
        Heading,
        InlineComment,
        Moves,
        Notice,
        Result,
        Source,
        VarComment,
        Variation,
        VarNested,
        analysis_urls,
        badge_label,
        space_before,
    )
    from .figurines import figurine_parts
except ImportError:
    import book_index
    import chapters
    import chess_diagrams
    import docx_fonts
    from html_export import footer_lines, title_page_lines, toc_meta_parts
    from models import BookInfo
    from page_size import PAGE_SIZES
    from reproducible import freeze_zip_timestamps
    from safe_write import ensure_folder, replacing
    from page import (
        AnalysisLinks,
        ChapterPage,
        Comment,
        Exercise,
        Figure,
        Heading,
        InlineComment,
        Moves,
        Notice,
        Result,
        Source,
        VarComment,
        Variation,
        VarNested,
        analysis_urls,
        badge_label,
        space_before,
    )
    from figurines import figurine_parts

try:
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.opc.constants import RELATIONSHIP_TYPE
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.oxml.shape import CT_Inline
    from docx.enum.section import WD_SECTION
    from docx.shared import Inches, Mm, Pt
    from docx.text.paragraph import Paragraph

    HAS_DOCX = True
except ImportError:
    HAS_DOCX = False

PICTURE_WIDTH_INCHES = 4.6
DIAGRAM_FONT_SIZE_PT = 28  # diagrama em fonte no DOCX: 10 casas de 28 pt, quase a largura da imagem


# Fonte do Windows com os figurinos Unicode (U+2654-U+2659); outros sistemas trocam por uma equivalente.
FIGURINE_FONT = "Segoe UI Symbol"


def _flat(text):
    """Espaços e quebras de linha viram um espaço, como no texto de um parágrafo HTML."""
    return re.sub(r"\s+", " ", text or "").lstrip()


def _set_outline_level(paragraph, level):
    """Nivel no Painel de Navegacao do Word, sem os estilos Titulo 1 e 2 (azuis, em outra fonte)."""
    properties = paragraph._p.get_or_add_pPr()
    outline = OxmlElement("w:outlineLvl")
    outline.set(qn("w:val"), str(level))
    properties.insert_element_before(outline, "w:divId", "w:cnfStyle", "w:rPr", "w:sectPr", "w:pPrChange")


class DocxWriter:
    """Escreve elementos num python-docx Document."""

    def __init__(self, document, diagram_style, temp_dir):
        self.document = document
        self.temp_dir = temp_dir
        self.diagram_font = chess_diagrams.get_diagram_font_spec(diagram_style)
        self._png_index = 0
        self._next_picture_id = document.part.next_id
        self._writers = {
            Heading: self._write_heading,
            ChapterPage: self._write_chapter,
            Figure: self._write_figure,
            AnalysisLinks: self._write_analysislinks,
            Notice: self._write_notice,
            Comment: self._write_comment,
            Moves: self._write_moves,
            Variation: self._write_variation,
            Result: self._write_result,
            Source: self._write_source,
            Exercise: self._write_exercise,
        }

    # ------------------------------------------------------------ parágrafos

    def _paragraph(self, kind="body"):
        paragraph = self.document.add_paragraph()
        fmt = paragraph.paragraph_format
        if kind == "header_title":
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            fmt.space_before = Pt(18)
            fmt.space_after = Pt(2)
        elif kind == "header_info":
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            fmt.space_after = Pt(10)
        elif kind == "comment":
            fmt.left_indent = Inches(0.25)
            fmt.space_before = Pt(6)
            fmt.space_after = Pt(6)
        elif kind == "variant":
            fmt.left_indent = Inches(0.35)
            fmt.space_before = Pt(4)
            fmt.space_after = Pt(4)
        elif kind == "links":
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            fmt.space_after = Pt(10)
        elif kind == "caption":
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            fmt.space_after = Pt(8)
        elif kind == "notice":
            fmt.left_indent = Inches(0.15)
            fmt.space_before = Pt(4)
            fmt.space_after = Pt(6)
        else:
            fmt.space_after = Pt(4)
        return paragraph

    def _text(self, kind, text, italic=False, bold=False):
        paragraph = self._paragraph(kind)
        flat = _flat(text)
        if flat:
            run = paragraph.add_run(flat)
            if italic:
                run.italic = True
            if bold:
                run.bold = True
        return paragraph

    def _picture(self, png_path, description=""):
        paragraph = self.document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        # run.add_picture procura um id livre no documento inteiro a cada imagem (mil diagramas: 40 s).
        rel_id, image = self.document.part.get_or_add_image(png_path)
        width, height = image.scaled_dimensions(Inches(PICTURE_WIDTH_INCHES), None)
        inline = CT_Inline.new_pic_inline(self._next_picture_id, rel_id, image.filename, width, height)
        self._next_picture_id += 1
        paragraph.add_run()._r.add_drawing(inline)
        if description:  # texto alternativo do Word (wp:docPr/@descr), lido pelo leitor de tela
            inline.docPr.set("descr", description)

    @staticmethod
    def _set_run_font(run, font_name, size_pt):
        run.font.name = font_name
        run.font.size = Pt(size_pt)
        run.font.bold = False
        r_fonts = run._element.get_or_add_rPr().get_or_add_rFonts()
        for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            r_fonts.set(qn(attr), font_name)

    @staticmethod
    def _add_san(paragraph, text, italic=False):
        """Lance em SAN com as pecas em figurino Unicode (o Word acha o simbolo em Segoe UI Symbol)."""
        for chunk, is_figurine in figurine_parts(text):
            run = paragraph.add_run(chunk)
            if italic:
                run.italic = True
            if is_figurine:
                run.font.name = FIGURINE_FONT
                r_fonts = run._element.get_or_add_rPr().get_or_add_rFonts()
                for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
                    r_fonts.set(qn(attr), FIGURINE_FONT)

    def _add_variation_items(self, paragraph, items):
        for position, item in enumerate(items):
            if position and space_before(item):
                paragraph.add_run(" ").italic = True
            if isinstance(item, VarComment):
                paragraph.add_run(_flat(item.text)).italic = True
            elif isinstance(item, VarNested):
                paragraph.add_run("(").italic = True
                self._add_variation_items(paragraph, item.items)
                paragraph.add_run(")").italic = True
            else:
                self._add_san(paragraph, item.text, italic=True)

    # ------------------------------------------------------------ elementos

    def write(self, element):
        self._writers[type(element)](element)

    def _write_heading(self, heading):
        _set_outline_level(self._text("header_title", heading.title, bold=True), 1)
        for line in (heading.info, heading.extra):
            if line:
                self._text("header_info", line)

    def _write_chapter(self, chapter):
        title = self._text("header_title", chapter.title, bold=True)
        title.paragraph_format.page_break_before = True
        title.runs[0].font.size = Pt(20)
        _set_outline_level(title, 0)
        if chapter.subtitle:
            self._text("header_info", chapter.subtitle, italic=True)
        for text in chapter.paragraphs:
            self._text("body", text).alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    def _write_figure(self, figure):
        description = chess_diagrams.diagram_long_label(figure.fen, figure.caption, figure.move, figure.flipped)
        if figure.png_path:
            if not os.path.isfile(figure.png_path):
                return
            self._picture(figure.png_path, description)
        elif figure.text:
            self._font_diagram(figure.text, chess_diagrams.diagram_label(figure.fen, figure.caption, figure.move,
                                                                         figure.flipped),
                               description)
        else:
            return
        if figure.caption:
            self._text("caption", figure.caption, italic=True)

    def _font_diagram(self, diagram_text, title, description):
        # Figura em texto so existe em estilo de fonte, que sempre tem especificacao.
        # Paragrafo nao tem texto alternativo no Word; tabela tem (tblCaption e tblDescription,
        # Propriedades da tabela > Texto Alt). Sem ela, o leitor de tela soletraria os
        # caracteres da fonte de xadrez ("!""""""""#$ + + +...").
        font = self.diagram_font
        try:
            table = self.document.add_table(rows=1, cols=1)
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            _set_table_alt_text(table, title, description)
            paragraph = table.cell(0, 0).paragraphs[0]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            fmt = paragraph.paragraph_format
            fmt.space_before = Pt(6)
            fmt.space_after = Pt(6)
            # Entrelinha simples: a linha tem a altura que a fonte declara (um em, a casa do
            # tabuleiro; o espaco entre linhas da fonte foi zerado, veja THIRD_PARTY_NOTICES).
            # A marca de paragrafo tambem leva a fonte: com a Georgia nela, a linha ficava
            # mais alta e as fileiras se separavam.
            fmt.line_spacing = 1.0
            self._set_run_font(paragraph.add_run(diagram_text), font["font_family"], DIAGRAM_FONT_SIZE_PT)
            _set_paragraph_mark_font(paragraph, font["font_family"], DIAGRAM_FONT_SIZE_PT)
        except Exception:
            self._font_diagram_as_picture(diagram_text, font["font_path"], description)

    def _font_diagram_as_picture(self, diagram_text, font_path, description):
        try:
            png_path = os.path.join(self.temp_dir, f"merida_docx_{self._png_index}.png")
            self._png_index += 1
            chess_diagrams.render_merida_diagram_png(diagram_text, png_path, font_path=font_path)
            self._picture(png_path, description)
        except Exception:
            paragraph = self.document.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            self._set_run_font(paragraph.add_run(diagram_text), "Courier New", 11)

    def _write_analysislinks(self, links):
        # Como os botoes do HTML: so o nome do site, com o link por tras (antes, a URL inteira).
        paragraph = self._paragraph("links")
        lichess_url, chesscom_url = analysis_urls(links.fen)
        _add_hyperlink(paragraph, lichess_url, "Lichess")
        paragraph.add_run("   ·   ")
        _add_hyperlink(paragraph, chesscom_url, "Chess.com")

    def _write_notice(self, notice):
        self._text("notice", notice.text)

    def _write_comment(self, comment):
        self._text("comment", comment.text, italic=True)

    def _write_moves(self, moves):
        paragraph = self._paragraph("mainline")
        for position, token in enumerate(moves.tokens):
            if position and space_before(token):
                paragraph.add_run(" ")
            if isinstance(token, InlineComment):
                paragraph.add_run(_flat(token.text)).italic = True
            else:
                label = badge_label(token.analysis)
                self._add_san(paragraph, token.text)
                if label:
                    paragraph.add_run(f" {label}")

    def _write_variation(self, variation):
        paragraph = self._paragraph("variant")
        paragraph.add_run("(").italic = True
        self._add_variation_items(paragraph, variation.items)
        paragraph.add_run(")").italic = True

    def _write_result(self, result):
        self._text("mainline", result.text)

    def _write_source(self, source):
        paragraph = self._paragraph("source")
        paragraph.add_run(source.text.strip("\n"))

    def _write_exercise(self, exercise):
        # No HTML a solucao fica num <details> fechado; no papel, vem rotulada.
        self._text("header_title", f"Exercício {exercise.number}", bold=True)
        self.write(exercise.figure)
        self._text("body", exercise.question)
        paragraph = self._paragraph("body")
        paragraph.add_run("Solução: ")
        self._add_san(paragraph, exercise.solution)


def _bookmark_name(anchor):
    """Nome de indicador do Word (letras, algarismos e "_"): "game-3" -> "game_3"."""
    return anchor.replace("-", "_")


def _add_bookmark(paragraph, anchor, bookmark_id):
    """Indicador no comeco do paragrafo: o destino dos links dos indices."""
    for position, tag in enumerate(("w:bookmarkStart", "w:bookmarkEnd")):
        mark = OxmlElement(tag)
        mark.set(qn("w:id"), str(bookmark_id))
        if tag == "w:bookmarkStart":
            mark.set(qn("w:name"), _bookmark_name(anchor))
        paragraph._p.insert(position + (paragraph._p.pPr is not None), mark)


def _add_hyperlink(paragraph, url, text):
    """Link clicavel no Word, azul e sublinhado: site (relacao externa) ou "#ancora" do livro (indicador)."""
    link = OxmlElement("w:hyperlink")
    if url.startswith("#"):
        link.set(qn("w:anchor"), _bookmark_name(url[1:]))
    else:
        link.set(qn("r:id"), paragraph.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True))
    run = OxmlElement("w:r")
    props = OxmlElement("w:rPr")
    for tag, value in (("w:color", "0563C1"), ("w:u", "single")):
        element = OxmlElement(tag)
        element.set(qn("w:val"), value)
        props.append(element)
    run.append(props)
    label = OxmlElement("w:t")
    label.text = text
    run.append(label)
    link.append(run)
    paragraph._p.append(link)


def _set_paragraph_mark_font(paragraph, font_name, size_pt):
    """Fonte da marca de paragrafo (w:pPr/w:rPr). O Word mede a altura da linha por
    todas as fontes dela, inclusive a da marca: com a Georgia (1,14 em), as fileiras do
    tabuleiro ficavam separadas."""
    p_pr = paragraph._p.get_or_add_pPr()
    r_pr = OxmlElement("w:rPr")
    r_fonts = OxmlElement("w:rFonts")
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        r_fonts.set(qn(attr), font_name)
    r_pr.append(r_fonts)
    for tag in ("w:sz", "w:szCs"):
        size = OxmlElement(tag)
        size.set(qn("w:val"), str(int(size_pt * 2)))  # meios-pontos
        r_pr.append(size)
    p_pr.append(r_pr)


def _set_table_alt_text(table, title, description):
    """Texto alternativo da tabela (w:tblCaption e w:tblDescription, no fim de w:tblPr, a ordem
    do esquema). E o que o Word mostra em Propriedades da tabela > Texto Alt."""
    tbl_pr = table._tbl.tblPr
    for tag, value in (("w:tblCaption", title), ("w:tblDescription", description)):
        element = OxmlElement(tag)
        element.set(qn("w:val"), value)
        tbl_pr.append(element)


def _print_png(cover):
    """PNG de 300 dpi na folha A4, feito na exportacao (thread de fundo); sem Qt, o PNG de e-book."""
    if cover.print_png:
        return cover.print_png
    try:
        try:
            from .cover_raster import PRINT_WIDTH_PX, svg_to_png_bytes
        except ImportError:
            from cover_raster import PRINT_WIDTH_PX, svg_to_png_bytes
        return svg_to_png_bytes(cover.svg, PRINT_WIDTH_PX)
    except ImportError:  # PySide6 ausente
        return cover.png


def _write_cover(document, cover):
    """Capa na folha inteira: primeira secao sem margens; o livro segue numa secao nova
    com o tamanho de pagina e as margens de antes."""
    if cover is None or not cover.png:
        return
    first = document.sections[0]
    page = {name: getattr(first, name) for name in (
        "page_width", "page_height", "top_margin", "bottom_margin", "left_margin", "right_margin",
        "header_distance", "footer_distance")}
    for name in ("top_margin", "bottom_margin", "left_margin", "right_margin", "header_distance", "footer_distance"):
        setattr(first, name, Mm(0))
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = paragraph.paragraph_format.space_after = Pt(0)
    # Um fio abaixo da folha: imagem do tamanho exato pode empurrar o paragrafo para uma pagina em branco.
    # A imagem de impressao (300 dpi na folha A4); a de e-book borrava na impressao (~145 dpi).
    shape = paragraph.add_run().add_picture(io.BytesIO(_print_png(cover)), height=page["page_height"] - Mm(0.5))
    if cover.alt:
        shape._inline.docPr.set("descr", cover.alt)
    body = document.add_section(WD_SECTION.NEW_PAGE)
    for name, value in page.items():
        setattr(body, name, value)


TITLE_PAGE_STYLE = {  # classe da folha de rosto do HTML -> (tamanho em pt, italico)
    "book-subtitle": (16, True),
    "book-author": (16, False),
    "book-meta": (11, False),
    "book-publisher": (11, False),
}


def _write_title_page(document, info, game_count):
    """Folha de rosto, como no HTML (D5): titulo, subtitulo, autor, partidas e editora; depois, pagina nova."""
    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_before = Pt(120)
    run = title.add_run(info.title)
    run.bold = True
    run.font.size = Pt(28)
    for css_class, text in title_page_lines(info, game_count):
        size, italic = TITLE_PAGE_STYLE[css_class]
        paragraph = document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        line = paragraph.add_run(text)
        line.italic = italic
        line.font.size = Pt(size)
    document.add_page_break()


def _write_table_of_contents(document, summaries, indexes=(), blocks=()):
    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_run = title.add_run("Sumário")
    title_run.bold = True
    title_run.font.size = Pt(14)
    for part in chapters.parts(blocks, summaries):
        if part.title:
            chapter = document.add_paragraph()
            chapter.paragraph_format.space_before = Pt(8)
            chapter.add_run(part.title).bold = True
        for summary in part.games:
            meta = " • ".join(toc_meta_parts(summary))
            document.add_paragraph().add_run(f"{summary.index}. {summary.title}" + (f" | {meta}" if meta else ""))
    for index in indexes:
        _add_hyperlink(document.add_paragraph(), f"#{index.id}", index.title)
    document.add_paragraph()


def _new_document(info):
    document = Document()
    # As propriedades do Word param em 255 caracteres; a folha de rosto traz o texto inteiro.
    document.core_properties.title = info.title[:255]
    document.core_properties.author = info.author[:255]
    document.core_properties.subject = info.subtitle[:255]
    # Pagina e margens do PDF (o modelo do python-docx vem em Carta, com margens de 25 e 32 mm).
    section = document.sections[0]
    size = PAGE_SIZES[info.page_size]
    section.page_width, section.page_height = Mm(size.width_mm), Mm(size.height_mm)
    for side in ("top", "bottom", "left", "right"):
        setattr(section, f"{side}_margin", Mm(size.margin_mm))
    style = document.styles["Normal"]
    style.font.name = "Georgia"
    style.font.size = Pt(round(11 * size.scale))
    return document


def _write_games(document, conversion_result, temp_dir, with_bookmarks=False):
    writer = DocxWriter(document, conversion_result.diagram_style, temp_dir)
    last = len(conversion_result.block_elements) - 1
    anchors = book_index.block_anchors(conversion_result.blocks) if with_bookmarks else {}
    block_anchor = {position: anchor for anchor, position in anchors.items()}
    for index, elements in enumerate(conversion_result.block_elements):
        before = document.element.body[-2]  # o ultimo e o w:sectPr; a folha de rosto vem antes de tudo
        for element in elements:
            writer.write(element)
        if index in block_anchor:
            # No primeiro paragrafo do bloco: o titulo da partida ou do exercicio.
            first = next(before.itersiblings(qn("w:p")))
            _add_bookmark(Paragraph(first, document), block_anchor[index], index)
        if index != last:
            document.add_paragraph()


def _set_columns(section, count):
    section._sectPr.find(qn("w:cols")).set(qn("w:num"), str(count))  # o modelo do python-docx traz o w:cols


def _write_indexes(document, indexes, first_bookmark_id):
    """Indices em duas colunas, em pagina nova; o numero e o da partida, com link para ela.

    Sem numero de pagina: so o Word sabe em que pagina cada partida cai."""
    _set_columns(document.add_section(WD_SECTION.NEW_PAGE), 2)
    for position, index in enumerate(indexes):
        title = document.add_paragraph()
        title.paragraph_format.space_before = Pt(18 if position else 0)
        title.paragraph_format.keep_with_next = True
        run = title.add_run(index.title)
        run.bold = True
        run.font.size = Pt(14)
        _add_bookmark(title, index.id, first_bookmark_id + position)
        note = document.add_paragraph()
        note.paragraph_format.keep_with_next = True
        note.add_run(book_index.GAME_NOTE).italic = True
        for entry in index.entries:
            _write_index_entry(document.add_paragraph(), entry)
    _set_columns(document.add_section(WD_SECTION.CONTINUOUS), 1)


def _write_index_entry(paragraph, entry):
    fmt = paragraph.paragraph_format
    fmt.left_indent, fmt.first_line_indent, fmt.space_after = Inches(0.2), Inches(-0.2), Pt(3)
    paragraph.add_run(entry.name + " ")
    for position, reference in enumerate(book_index.references(entry)):
        if position:
            paragraph.add_run(", ")
        _add_hyperlink(paragraph, f"#{reference.anchor}", reference.text)


def _write_footer(document, lines):
    """Rodape do usuario e data de geracao, como no HTML (footer_lines)."""
    for line in lines:
        footer = document.add_paragraph(line)
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        footer.runs[0].italic = True


def _embed_diagram_font(docx_path, conversion_result):
    """Diagrama em fonte: a fonte vai dentro do DOCX, para o tabuleiro aparecer num
    computador que nao a tem instalada (docx_fonts)."""
    font = chess_diagrams.get_diagram_font_spec(conversion_result.diagram_style)
    has_font_diagram = any(isinstance(element, Figure) and element.text and not element.png_path
                           for elements in conversion_result.block_elements for element in elements)
    if font and has_font_diagram:
        docx_fonts.embed_font(docx_path, font["font_path"], font["font_family"])


def write_docx_file(docx_path, conversion_result, timestamp=True, info=None):
    """DOCX do livro. timestamp=False omite a data e fixa as datas do zip (RNF-05)."""
    if not HAS_DOCX:
        raise RuntimeError("Exportação DOCX indisponível: instale 'python-docx'.")
    if len(conversion_result.block_elements) != len(conversion_result.blocks):
        raise ValueError("ConversionResult sem elementos de pagina para todos os blocos.")

    info = info or BookInfo()
    indexes = book_index.build_indexes(info.index, conversion_result.summaries)
    document = _new_document(info)
    ensure_folder(docx_path)
    with replacing(docx_path) as draft, tempfile.TemporaryDirectory(prefix="pgn_docx_") as temp_dir:
        _write_cover(document, info.cover)
        _write_title_page(document, info, len(conversion_result.summaries))
        if conversion_result.summaries:
            _write_table_of_contents(document, conversion_result.summaries, indexes, conversion_result.blocks)
        _write_games(document, conversion_result, temp_dir, with_bookmarks=bool(indexes))
        if indexes:
            _write_indexes(document, indexes, len(conversion_result.blocks))
        _write_footer(document, footer_lines(info, timestamp))
        content = io.BytesIO()  # como no EPUB: no erro o python-docx deixaria o arquivo aberto
        document.save(content)
        with open(draft, "wb") as file_obj:
            file_obj.write(content.getvalue())
        _embed_diagram_font(draft, conversion_result)
        if not timestamp:
            freeze_zip_timestamps(draft)
