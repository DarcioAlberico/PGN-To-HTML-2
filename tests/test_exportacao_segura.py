# -*- coding: utf-8 -*-
"""Exportadores: ou o arquivo sai inteiro, ou ha erro e o anterior fica (revisao ub-mode de 2026-12-30)."""
import io
import os
import re
import sys
import tempfile
import time
import unittest
import zipfile
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from pypdf import PdfReader, PdfWriter

import cli
import converter
import cover
import cover_raster
import cover_spread
import css_vars
import docx_export
import epub_export
import pdf_export
import qt_pdf
from models import BookInfo

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import build_exe  # noqa: E402
import build_installer  # noqa: E402

PGN = '[White "Ana"]\n[Black "Bia"]\n\n1. e4 {#diagram} e5 *'


def blank_pdf(_html_path, pdf_path):
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    writer.write(pdf_path)


class FolderCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.result = converter.convert_pgn(PGN, output_dir=self.folder)

    def path(self, name):
        return os.path.join(self.folder, name)

    def read(self, name):
        with open(self.path(name), "rb") as file_obj:
            return file_obj.read()

    def text_of(self, name):
        with zipfile.ZipFile(self.path(name)) as archive:
            return "".join(archive.read(n).decode("utf-8") for n in archive.namelist() if n.endswith(("xml", "xhtml", "opf")))


class WholeFileOrErrorTests(FolderCase):
    WRITERS = (("a.epub", epub_export.write_epub_file), ("a.docx", docx_export.write_docx_file))

    def test_failure_is_an_error_and_keeps_the_previous_book(self):
        for name, write in self.WRITERS:
            write(self.path(name), self.result)
            before = self.read(name)
            real, calls = zipfile.ZipFile.writestr, []

            def full_disk(archive, *args, real=real, calls=calls, **kwargs):
                calls.append(1)
                if len(calls) > 5:
                    raise OSError(28, "disco cheio")
                return real(archive, *args, **kwargs)

            with self.subTest(name=name), mock.patch.object(zipfile.ZipFile, "writestr", full_disk):
                with self.assertRaises(OSError):
                    write(self.path(name), self.result)
            self.assertEqual(self.read(name), before)
            self.assertEqual([n for n in os.listdir(self.folder) if n.startswith(".")], [])

    def test_missing_folder_is_created(self):
        for name, write in self.WRITERS:
            with self.subTest(name=name):
                write(self.path(os.path.join("nova", name)), self.result)
                self.assertTrue(zipfile.is_zipfile(self.path(os.path.join("nova", name))))

    def test_cover_file_in_use_is_an_error(self):
        path = self.path("capa.pdf")
        with open(path, "wb") as file_obj:
            file_obj.write(b"antigo")
        svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="5" height="5"/></svg>'
        error = PermissionError("em uso")
        with mock.patch("os.replace", side_effect=error), mock.patch("shutil.copyfile", side_effect=error):
            with self.assertRaises(PermissionError):
                cover_raster.write_cover_file(svg, path)
        self.assertEqual(self.read("capa.pdf"), b"antigo")
        cover_raster.write_cover_file(svg, path)
        self.assertEqual(len(PdfReader(path).pages), 1)


class BookInfoTests(FolderCase):
    def test_footer_is_in_the_epub(self):
        epub_export.write_epub_file(self.path("a.epub"), self.result, info=BookInfo(footer="Fim & <obrigado>"))
        self.assertIn("Fim &amp; &lt;obrigado&gt;", self.text_of("a.epub"))

    def test_every_field_loses_what_no_format_accepts(self):
        info = BookInfo(title="A\x01B\ufffe", author=" Zé\x00 ", footer="\x02x", subtitle="\ud800s", publisher="\x01 \x01")
        self.assertEqual((info.title, info.author, info.footer, info.subtitle, info.publisher), ("AB", "Zé", "x", "s", ""))
        self.assertEqual(BookInfo(title="  ").title, BookInfo.title)

    def test_long_fields_fit_in_the_docx_properties(self):
        info = BookInfo(title="T" * 300, author="A" * 300, subtitle="S" * 300)
        docx_export.write_docx_file(self.path("a.docx"), self.result, info=info)
        self.assertIn("T" * 300, self.text_of("a.docx"))  # a folha de rosto traz o titulo inteiro

    def test_pdf_without_cover_has_title_and_author(self):
        pdf_export.write_pdf_file(self.path("a.pdf"), self.result, renderer=blank_pdf,
                                  info=BookInfo(title="A & B", author="Zé"))
        metadata = PdfReader(self.path("a.pdf")).metadata
        self.assertEqual((metadata.title, metadata.author), ("A & B", "Zé"))


class PdfTimeTests(FolderCase):
    def test_time_limit_grows_with_the_book(self):
        with open(self.path("p.html"), "wb") as file_obj:
            file_obj.write(b"x" * 1000)
        small = qt_pdf.time_limit(self.path("p.html"))
        with open(self.path("p.html"), "wb") as file_obj:
            file_obj.write(b"x" * 8_000_000)
        self.assertEqual(small, qt_pdf.TIMEOUT_S)
        self.assertGreater(qt_pdf.time_limit(self.path("p.html")), 600)

    def test_timeout_is_told_in_words(self):
        with open(self.path("p.html"), "wb") as file_obj:
            file_obj.write(b"x")
        with mock.patch.object(qt_pdf, "time_limit", return_value=0), \
                mock.patch.object(qt_pdf, "child_command", return_value=[sys.executable, "-c", "import time; time.sleep(30)"]):
            with self.assertRaisesRegex(RuntimeError, "demorou"):
                qt_pdf.render_pdf_with_qt(self.path("p.html"), self.path("a.pdf"))


class DocxPictureTests(FolderCase):
    def test_picture_ids_are_unique(self):
        result = converter.convert_pgn("1. e4 {#diagram} e5 {#diagram} 2. d4 {#diagram} *", output_dir=self.folder)
        docx_export.write_docx_file(self.path("a.docx"), result)
        ids = re.findall(r'<wp:docPr id="(\d+)"', self.text_of("a.docx"))
        self.assertEqual((len(ids), len(set(ids))), (3, 3))

    def test_time_does_not_grow_with_the_square_of_the_diagrams(self):
        def seconds(count):
            result = converter.convert_pgn(PGN, output_dir=self.folder)
            result.block_elements = result.block_elements * count
            result.blocks = result.blocks * count
            start = time.perf_counter()
            docx_export.write_docx_file(self.path("a.docx"), result)
            return time.perf_counter() - start

        self.assertLess(seconds(1500), 8 * seconds(300))  # linear: 5; quadratico: 25


class CoverTests(FolderCase):
    def save(self, name, image, cut=None):
        image.save(self.path(name))
        if cut:
            data = self.read(name)
            with open(self.path(name), "wb") as file_obj:
                file_obj.write(data[:int(len(data) * cut)])
        return self.path(name)

    def test_cut_photo_is_refused(self):
        noise = Image.effect_noise((400, 400), 80).convert("RGB")
        self.assertIn("abrir a imagem", cover.check_image(self.save("a.jpg", noise, cut=0.5)))
        self.assertEqual(cover.check_image(self.save("b.jpg", noise)), "")

    def test_huge_photo_has_its_own_message(self):
        path = self.save("a.png", Image.new("L", (300, 300)))
        with mock.patch.object(Image, "MAX_IMAGE_PIXELS", 1000):
            self.assertIn("grande demais", cover.check_image(path))
            self.assertEqual(cover.image_data_uri(path, 10, 10), "")

    def test_damaged_png_does_not_raise(self):
        path = self.save("a.png", Image.effect_noise((200, 200), 80))
        data = bytearray(self.read("a.png"))
        data[60:90] = b"\0" * 30
        with open(path, "wb") as file_obj:
            file_obj.write(data)
        self.assertNotEqual(cover.check_image(path), "")
        self.assertEqual(cover.image_data_uri(path, 10, 10), "")

    def test_sixteen_bit_gray_photo_is_not_white(self):
        import base64

        path = self.save("a.png", Image.new("I;16", (50, 50), 20000))
        data = base64.b64decode(cover.image_data_uri(path, 11, 13).split(",")[1])
        self.assertAlmostEqual(Image.open(io.BytesIO(data)).convert("L").getpixel((5, 5)), 20000 // 256, delta=3)

    def test_title_that_does_not_fit_says_so_and_stays_inside(self):
        def measure(line, size):
            return len(line) * size

        size, lines = cover.fit_text("um dois tres quatro cinco seis", 100, 28, 1, 2, measure=measure)
        self.assertTrue(lines[-1].endswith("…"), lines)
        _size, lines = cover.fit_text("palavraenorme xadrez", 200, 28, 1, 2, measure=measure)
        self.assertTrue(all(measure(line, size) <= 200 for line in lines), lines)

    def test_spine_keeps_title_and_author_apart(self):
        text = cover.CoverText("Um título de livro comprido " * 3, "Primeiro Autor da Silva, Segundo Autor de Souza, "
                               "Terceira Autora de Oliveira e Mais Uma Pessoa Convidada", "", "")
        spread = cover_spread.render_spread_svg(cover.CoverSettings(pages=400), text)
        group = re.search(r'<g transform="translate\([^)]*\) rotate\(90\)">(.*?)</g>', spread.svg, re.DOTALL).group(1)
        title, author = re.findall(r'<text x="([\d.-]+)"[^>]*font-family="([^"]*)" font-size="([\d.]+)"[^>]*>([^<]*)<', group)
        title_end = float(title[0]) + cover_raster.qt_text_width(title[3], title[1], float(title[2]), "700", False)
        author_start = float(author[0]) - cover_raster.qt_text_width(author[3], author[1], float(author[2]), "600", False)
        self.assertLess(title_end, author_start)

    def test_control_characters_in_the_synopsis(self):
        spread = cover_spread.render_spread_svg(cover.CoverSettings(back_text="a\x01b\ufffe"), cover.CoverText("T", "A", "", "\x01 "))
        self.assertIsNone(re.search("[\x01\ufffe]", spread.svg))


class CommandLineTests(FolderCase):
    def test_cut_cover_image_stops_the_command(self):
        with open(self.path("a.pgn"), "w", encoding="utf-8") as file_obj:
            file_obj.write(PGN)
        Image.effect_noise((400, 400), 80).convert("RGB").save(self.path("a.jpg"))
        data = self.read("a.jpg")
        with open(self.path("a.jpg"), "wb") as file_obj:
            file_obj.write(data[:len(data) // 2])
        with mock.patch("sys.stderr", io.StringIO()) as err:
            code = cli.main([self.path("a.pgn"), "-o", self.path("a.html"), "--title", "T", "--author", "A",
                             "--cover-image", self.path("a.jpg")])
        self.assertEqual(code, 1)
        self.assertIn("imagem", err.getvalue())


class CssTests(unittest.TestCase):
    def test_import_before_root_does_not_hide_the_variables(self):
        css = '@import url("fonte.css");\n:root { --book-bg: #fff; }\nbody { color: var(--book-bg); }'
        self.assertIn("color: #fff", css_vars.resolve(css))


class BuildToolsTests(FolderCase):
    def test_old_version_comes_back_when_the_new_one_cannot_enter(self):
        target, staged = self.path("app"), self.path("novo")
        for folder, text in ((target, "velho"), (staged, "novo")):
            os.makedirs(folder)
            with open(os.path.join(folder, "v.txt"), "w", encoding="utf-8") as file_obj:
                file_obj.write(text)
        real = os.rename

        def rename(source, destination):
            if source == staged:
                raise PermissionError("em uso")
            real(source, destination)

        with mock.patch("os.rename", rename), self.assertRaises(build_exe.AppInUseError):
            build_exe.swap_in(staged, target)
        self.assertEqual(self.read(os.path.join("app", "v.txt")), b"velho")
        self.assertTrue(os.path.isdir(staged))

    def test_installer_explains_that_the_program_is_open(self):
        with mock.patch.object(build_installer, "build", side_effect=build_exe.AppInUseError("Feche o programa")), \
                mock.patch("sys.stderr", io.StringIO()) as err:
            self.assertEqual(build_installer.main([]), 1)
        self.assertIn("Feche o programa", err.getvalue())


if __name__ == "__main__":
    unittest.main()
