# -*- coding: utf-8 -*-
"""Formato da pagina (A4 ou 17 x 24 cm) no PDF, no DOCX, no HTML impresso, na janela, na CLI e no projeto."""
import io
import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import cli_options
import book_build
import book_project
import converter
import docx_export
import html_export
import page_size
import pdf_export
import preview_html
import qt_pdf
from models import BookInfo

try:
    import pgn_qt_window
except ImportError:
    pgn_qt_window = None

BOOK = '[Event "E"]\n[White "Tal"]\n[Black "Botvinnik"]\n[Result "1-0"]\n\n1. e4 {[%diag]} e5 2. Nf3 1-0\n'
POINT_MM = 25.4 / 72


def html(size, css_text=None):
    return html_export.gerar_html_final(["<p>x</p>"], info=BookInfo(page_size=size), css_text=css_text, timestamp=False)


def blank_pdf(width, height):
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width, height)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


class LivroTests(unittest.TestCase):
    def test_formato_desconhecido_e_erro(self):
        with self.assertRaisesRegex(ValueError, "17x24"):
            BookInfo(page_size="a5")

    def test_a4_nao_muda_o_html(self):
        self.assertNotIn("book-page", html("a4"))

    def test_html_imprime_no_formato(self):
        self.assertIn("size: 170mm 240mm; margin: 15mm;", html("17x24"))

    def test_trocar_o_tema_na_janela_mantem_o_formato(self):
        self.assertIn('id="book-page"', preview_html.merge_css(html("17x24"), "body{color:red}"))

    def test_regra_de_tela_estreita_nao_vale_no_papel(self):
        """Os 14 cm de texto tem menos de 600 px: sem isto o livro impresso perdia a justificacao."""
        for css in (None, "/* pgn-to-html: robustez de layout v7 */\n" + html_export._OLD_NARROW_RULE + "}"):
            with self.subTest(css=css and "salvo"):
                self.assertNotIn("@media (max-width: 600px)", html("17x24", css))
                self.assertIn("@media screen and (max-width: 600px)", html("17x24", css))

    def test_previa_da_folha_tem_o_tamanho(self):
        self.assertIn("max-width:var(--book-page-width)", preview_html.inject_helper_style(html("17x24"), "a4"))
        for text, mode in ((html("a4"), "a4"), (html("17x24"), "normal")):
            self.assertNotIn("max-width:var(--book-page-width)", preview_html.inject_helper_style(text, mode))


class PdfTests(unittest.TestCase):
    def test_o_filho_recebe_o_formato(self):
        self.assertEqual(qt_pdf.child_command("a.html", "a.pdf", "17x24")[-3:], ["a.html", "a.pdf", "17x24"])
        self.assertEqual(qt_pdf.child_command("a.html", "a.pdf", "a4")[-2:], ["a.html", "a.pdf"])

    def test_capa_no_tamanho_da_folha(self):
        from pypdf import PdfReader

        with tempfile.TemporaryDirectory() as folder:
            printed = os.path.join(folder, "p.pdf")
            with open(printed, "wb") as file_obj:
                file_obj.write(blank_pdf(482, 680))
            data = pdf_export.finished_pdf(printed, blank_pdf(595, 842), BookInfo(page_size="17x24"))
        sizes = [(round(page.mediabox.width), round(page.mediabox.height)) for page in PdfReader(io.BytesIO(data)).pages]
        self.assertEqual(sizes, [(482, 680)] * 2)

    @unittest.skipUnless(qt_pdf.available(), "Qt WebEngine indisponivel")
    def test_pdf_de_verdade(self):
        from pypdf import PdfReader

        with tempfile.TemporaryDirectory() as folder:
            result = converter.convert_pgn(BOOK, output_dir=folder)
            path = os.path.join(folder, "a.pdf")
            pdf_export.write_pdf_file(path, result, info=BookInfo(page_size="17x24"), timestamp=False)
            with PdfReader(path) as reader:
                boxes = [page.mediabox for page in reader.pages]
        for box in boxes:  # o Qt arredonda para pontos inteiros
            self.assertAlmostEqual(float(box.width) * POINT_MM, 170, delta=0.4)
            self.assertAlmostEqual(float(box.height) * POINT_MM, 240, delta=0.4)


class DocxTests(unittest.TestCase):
    def test_pagina_e_margens(self):
        from docx import Document
        from docx.shared import Inches

        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.docx")
            docx_export.write_docx_file(path, converter.convert_pgn(BOOK, output_dir=folder),
                                        info=BookInfo(page_size="17x24"))
            section = Document(path).sections[0]
        self.assertEqual([round(value.mm) for value in (section.page_width, section.page_height, section.left_margin)],
                         [170, 240, 15])
        usable = section.page_width - section.left_margin - section.right_margin
        self.assertGreater(usable, Inches(docx_export.PICTURE_WIDTH_INCHES))


class AutomacaoTests(unittest.TestCase):
    def test_linha_de_comando_chega_ao_livro(self):
        import argparse

        parser = argparse.ArgumentParser()
        cli_options.add_content_options(parser)
        project = cli_options.changes_from(parser.parse_args(["--page-size", "17x24"]))
        self.assertEqual(book_build.book_info(project).page_size, "17x24")

    def test_projeto_recusa_formato_desconhecido(self):
        with self.assertRaisesRegex(book_project.ProjectError, "page_size"):
            book_project.validate({"book": {"page_size": "17x25"}})


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class JanelaTests(unittest.TestCase):
    def setUp(self):
        import conftest

        self.conftest, self.app = conftest, conftest.shared_window()
        conftest.reset_window(self.app)
        self.addCleanup(conftest.reset_window, self.app)

    def test_escolha_vai_para_o_livro_fica_gravada_e_avisa(self):
        import settings_schema
        import ui_actions

        app = self.app
        self.assertEqual(app.get_book_info().page_size, page_size.A4)
        before = app.generation_inputs()
        app.page_size_combo.setCurrentIndex(app.page_size_combo.findData("17x24"))
        self.assertEqual(app.get_book_info().page_size, "17x24")
        self.assertEqual(ui_actions.stale_reasons(app.generation_inputs(), before), ["formato da página"])
        app.flush_user_settings()
        self.assertEqual(settings_schema.load(app.load_user_settings())["page_size"], "17x24")
        self.conftest.reset_window(app)
        app.apply_user_settings(settings_schema.load({"version": 2, "page_size": "17x24"}))
        self.assertEqual(app.get_book_info().page_size, "17x24")


if __name__ == "__main__":
    unittest.main()
