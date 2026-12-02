# -*- coding: utf-8 -*-
"""Acentos na leitura do PGN (sumário com "PrefÃ¡cio" e "IntroduÃ§Ã£o").

Dois jeitos de o texto chegar estragado:
1. Arquivo UTF-8 com algumas linhas em Windows-1252 (coleções montadas de
   várias fontes): a leitura antiga decodificava o arquivo INTEIRO como
   Windows-1252, e as linhas corretas viravam "PrefÃ¡cio".
2. Texto já gravado com dupla codificação pelo programa que exportou o PGN.
"""
import os
import tempfile
import unittest

import PGN_para_Livro_PERFEITO8 as app
from conftest import SCRATCH_DIR

UTF8_CHAPTERS = '[Event "Prefácio"]\n\n*\n\n[Event "Introdução"]\n\n*\n\n'


def write_bytes(directory, data):
    path = os.path.join(directory, "livro.pgn")
    with open(path, "wb") as out:
        out.write(data)
    return path


class MixedEncodingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = folder.name

    def test_utf8_lines_survive_a_few_windows_1252_lines(self):
        data = UTF8_CHAPTERS.encode("utf-8") + '[Event "Grünfeld"]\n\n1. d4 Nf6 *\n'.encode("cp1252")
        text, warning = app.read_pgn_file(write_bytes(self.dir, data))
        self.assertIn('[Event "Prefácio"]', text)
        self.assertIn('[Event "Introdução"]', text)
        self.assertIn('[Event "Grünfeld"]', text)
        self.assertNotIn("Ã", text)
        self.assertIn("1 linha", warning)
        self.assertIn("Windows-1252", warning)

    def test_whole_windows_1252_file_still_works(self):
        data = '[Event "Introdução"]\n[White "Müller"]\n\n1. e4 *\n'.encode("cp1252")
        text, warning = app.read_pgn_file(write_bytes(self.dir, data))
        self.assertIn('"Introdução"', text)
        self.assertIn('"Müller"', text)
        self.assertIn("Windows-1252", warning)

    def test_clean_utf8_has_no_warning(self):
        text, warning = app.read_pgn_file(write_bytes(self.dir, ("﻿" + UTF8_CHAPTERS).encode("utf-8")))
        self.assertTrue(text.startswith('[Event "Prefácio"]'))
        self.assertIsNone(warning)


class DoubleEncodingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = folder.name

    def test_double_encoded_text_is_repaired(self):
        broken = UTF8_CHAPTERS.encode("utf-8").decode("cp1252")  # "PrefÃ¡cio", "IntroduÃ§Ã£o"
        self.assertIn("PrefÃ¡cio", broken)
        text, warning = app.read_pgn_file(write_bytes(self.dir, broken.encode("utf-8")))
        self.assertIn('[Event "Prefácio"]', text)
        self.assertIn('[Event "Introdução"]', text)
        self.assertIn("2 palavras", warning)

    def test_real_accents_are_left_alone(self):
        real = '[Event "SÃO PAULO"]\n[Site "Ålesund"]\n[White "Ñandú, Ægir"]\n{Ã© preciso ver}\n\n*\n'
        text, warning = app.read_pgn_file(write_bytes(self.dir, real.encode("utf-8")))
        self.assertEqual(text, real.replace("{Ã© preciso ver}", "{é preciso ver}"))
        self.assertIn("1 palavra", warning)

    def test_table_of_contents_shows_the_accents(self):
        broken = UTF8_CHAPTERS.encode("utf-8").decode("cp1252")
        text, _warning = app.read_pgn_file(write_bytes(self.dir, broken.encode("utf-8")))
        result = app.convert_pgn(text, output_dir=SCRATCH_DIR)
        page = app.gerar_html_final(result.blocks, summaries=result.summaries, timestamp=False)
        self.assertIn("Prefácio", page)
        self.assertIn("Introdução", page)
        self.assertNotIn("Ã", page)


if __name__ == "__main__":
    unittest.main()
