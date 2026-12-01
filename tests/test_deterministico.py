# -*- coding: utf-8 -*-
"""Saida reproduzivel (RNF-05): sem data, a mesma entrada gera os mesmos bytes.

As exportacoes rodam em "relogios" diferentes (time.time do zipfile
substituido) para que qualquer data embutida apareca como diferenca.
"""
import os
import tempfile
import unittest
import zipfile
from unittest import mock

import converter
import docx_export
import epub_export
import html_export

PGN = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "corpus", "19_opera_comentada.pgn"),
           encoding="utf-8").read()
MOMENTS = (1_700_000_000, 1_800_000_000)


def export_twice(writer, suffix, **options):
    outputs = []
    with tempfile.TemporaryDirectory() as directory:
        result = converter.convert_pgn(PGN, output_dir=directory)
        for moment in MOMENTS:
            path = os.path.join(directory, f"livro_{moment}{suffix}")
            with mock.patch.object(zipfile.time, "time", return_value=moment):
                writer(path, result, **options)
            with open(path, "rb") as file_obj:
                outputs.append(file_obj.read())
    return outputs


class ReproducibleOutputTests(unittest.TestCase):
    def test_html_without_timestamp_has_no_date_and_same_bytes(self):
        first, second = export_twice(html_export.write_html_bundle, ".html", timestamp=False)
        self.assertNotIn(b"Gerado em", first)
        self.assertEqual(first, second)

    @unittest.skipUnless(docx_export.HAS_DOCX, "python-docx indisponivel")
    def test_docx_without_timestamp_has_same_bytes(self):
        first, second = export_twice(docx_export.write_docx_file, ".docx", timestamp=False)
        self.assertEqual(first, second)

    @unittest.skipUnless(epub_export.HAS_EPUB, "ebooklib indisponivel")
    def test_epub_without_timestamp_has_same_bytes(self):
        first, second = export_twice(epub_export.write_epub_file, ".epub", timestamp=False)
        self.assertEqual(first, second)

    def test_default_html_keeps_the_generation_date(self):
        first, _ = export_twice(html_export.write_html_bundle, ".html")
        self.assertIn("Gerado em".encode("utf-8"), first)


@unittest.skipUnless(epub_export.HAS_EPUB, "ebooklib indisponivel")
class EpubIdentifierTests(unittest.TestCase):
    def _identifier(self, pgn):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "livro.epub")
            epub_export.write_epub_file(path, converter.convert_pgn(pgn, output_dir=directory))
            with zipfile.ZipFile(path) as archive:
                opf = archive.read(next(n for n in archive.namelist() if n.endswith(".opf"))).decode("utf-8")
        import re

        return re.search(r"<dc:identifier[^>]*>([^<]+)</dc:identifier>", opf).group(1)

    def test_same_book_keeps_the_same_identifier(self):
        self.assertEqual(self._identifier(PGN), self._identifier(PGN))
        self.assertTrue(self._identifier(PGN).startswith("urn:sha1:"))

    def test_different_book_gets_another_identifier(self):
        self.assertNotEqual(self._identifier(PGN), self._identifier('[Event "Outra"]\n\n1. d4 *'))


if __name__ == "__main__":
    unittest.main()
