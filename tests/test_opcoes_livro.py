# -*- coding: utf-8 -*-
"""Opções do livro (6.6, M39): título, autor e rodapé em todos os formatos; limite do comentário em linha."""
from pypdf import PdfWriter
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile

import PGN_para_Livro_PERFEITO8 as app
from conftest import SCRATCH_DIR
from models import BookInfo

PGN = '[Event "O"]\n\n1. e4 {Centro} e5 {#diagram} *'
INFO = BookInfo(title="Finais <básicos>", author="Ana & Bia", footer="© Ana 2026")
REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def result_in(directory, **options):
    return app.convert_pgn(PGN, output_dir=directory, **options)


class BookInfoTests(unittest.TestCase):
    def test_defaults_are_the_old_title_and_nothing_else(self):
        self.assertEqual(BookInfo(), BookInfo(title="Livro de Xadrez", author="", footer=""))

    def test_html_has_title_author_and_footer(self):
        page = app.gerar_html_final(result_in(SCRATCH_DIR).blocks, info=INFO, timestamp=False)
        self.assertIn("<title>Finais &lt;básicos&gt;</title>", page)
        self.assertIn('<meta name="author" content="Ana &amp; Bia">', page)
        self.assertIn("<footer><p>© Ana 2026</p></footer>", page)

    def test_footer_text_comes_before_the_generation_date(self):
        page = app.gerar_html_final([], info=INFO, timestamp=True)
        footer = re.search(r"<footer>(.*?)</footer>", page).group(1)
        self.assertRegex(footer, r"^<p>© Ana 2026</p><p>Gerado em \d\d/\d\d/\d{4}")

    def test_without_footer_or_date_there_is_no_footer_element(self):
        page = app.gerar_html_final([], info=BookInfo(), timestamp=False)
        self.assertNotIn("<footer>", page)
        self.assertNotIn('name="author"', page)

    @unittest.skipUnless(app.HAS_EPUB, "ebooklib indisponivel")
    def test_epub_metadata_has_title_and_author(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "livro.epub")
            app.write_epub_file(path, result_in(directory), info=INFO, timestamp=False)
            with zipfile.ZipFile(path) as archive:
                opf = archive.read(next(n for n in archive.namelist() if n.endswith(".opf"))).decode("utf-8")
        self.assertIn("<dc:title>Finais &lt;básicos&gt;</dc:title>", opf)
        self.assertRegex(opf, r"<dc:creator[^>]*>Ana &amp; Bia</dc:creator>")

    @unittest.skipUnless(app.HAS_DOCX, "python-docx indisponivel")
    def test_docx_has_properties_and_footer(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "livro.docx")
            app.write_docx_file(path, result_in(directory), info=INFO, timestamp=False)
            document = app.Document(path)
        self.assertEqual((document.core_properties.title, document.core_properties.author),
                         ("Finais <básicos>", "Ana & Bia"))
        self.assertEqual(document.paragraphs[-1].text, "© Ana 2026")

    def test_pdf_page_has_title_author_and_footer(self):
        seen = {}

        def renderer(html_path, pdf_path):
            with open(html_path, encoding="utf-8") as page:
                seen["html"] = page.read()
            writer = PdfWriter()
            writer.add_blank_page(100, 100)
            writer.write(pdf_path)

        with tempfile.TemporaryDirectory() as directory:
            app.write_pdf_file(os.path.join(directory, "livro.pdf"), result_in(directory), renderer=renderer, info=INFO)
        self.assertIn("<title>Finais &lt;básicos&gt;</title>", seen["html"])
        self.assertIn('<meta name="author" content="Ana &amp; Bia">', seen["html"])
        self.assertIn("<p>© Ana 2026</p>", seen["html"])


class PdfDateTests(unittest.TestCase):
    def page(self, **options):
        seen = {}

        def renderer(html_path, pdf_path):
            with open(html_path, encoding="utf-8") as page:
                seen["html"] = page.read()
            writer = PdfWriter()
            writer.add_blank_page(100, 100)
            writer.write(pdf_path)

        with tempfile.TemporaryDirectory() as directory:
            app.write_pdf_file(os.path.join(directory, "livro.pdf"), result_in(directory), renderer=renderer, **options)
        return seen["html"]

    def test_pdf_has_the_generation_date_unless_asked_not_to(self):
        self.assertIn("Gerado em", self.page())
        self.assertNotIn("Gerado em", self.page(timestamp=False))


class InlineLimitTests(unittest.TestCase):
    def test_limit_decides_which_comments_stay_in_the_move_paragraph(self):
        inline = result_in(SCRATCH_DIR).blocks[0]
        apart = result_in(SCRATCH_DIR, inline_comment_max=5).blocks[0]  # "Centro" tem 6 caracteres
        self.assertIn('<span class="cmt">Centro</span>', inline)
        self.assertIn('<p class="comment">Centro</p>', apart)

    def test_zero_puts_every_comment_in_its_own_paragraph(self):
        self.assertNotIn('class="cmt"', result_in(SCRATCH_DIR, inline_comment_max=0).blocks[0])


class CommandLineOptionsTests(unittest.TestCase):
    def test_author_footer_and_inline_limit_from_the_command_line(self):
        with tempfile.TemporaryDirectory() as directory:
            source = os.path.join(directory, "p.pgn")
            with open(source, "w", encoding="utf-8") as out:
                out.write(PGN)
            target = os.path.join(directory, "livro.html")
            done = subprocess.run(
                [sys.executable, os.path.join(REPO_DIR, "PGN_To_HTML_2", "cli.py"), source, "-o", target,
                 "--title", "Meu livro", "--author", "Ana", "--footer", "Fim", "--inline-limit", "0", "--no-timestamp"],
                capture_output=True, text=True, timeout=120)
            with open(target, encoding="utf-8") as page:
                html = page.read()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("<title>Meu livro</title>", html)
        self.assertIn('<meta name="author" content="Ana">', html)
        self.assertIn("<footer><p>Fim</p></footer>", html)
        self.assertIn('<p class="comment">Centro</p>', html)


if __name__ == "__main__":
    unittest.main()
