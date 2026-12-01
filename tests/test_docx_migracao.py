# -*- coding: utf-8 -*-
"""Migracao F4: DOCX a partir dos elementos == DOCX relendo o HTML (DocxBlockParser).

Teste temporario: sai junto com o DocxBlockParser. Depois disso, o golden
DOCX continua guardando a mesma saida.
"""
import glob
import os
import tempfile
import unittest

from hypothesis import given

import PGN_para_Livro_PERFEITO8 as app
import docx_export
from test_golden import describe_paragraph
from test_propriedades import PROPERTY_SETTINGS, games

CORPUS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corpus")


def dump(writer, result, directory, name):
    path = os.path.join(directory, name)
    writer(path, result)
    return [describe_paragraph(p) for p in app.Document(path).paragraphs if not p.text.startswith("Gerado em")]


def old_and_new(text, style="classic", mode="both"):
    with tempfile.TemporaryDirectory() as directory:
        result = app.convert_pgn(text, output_dir=directory, diagram_style=style, exercise_mode=mode)
        return (
            dump(app.write_docx_file, result, directory, "antigo.docx"),
            dump(docx_export.write_docx_file, result, directory, "novo.docx"),
        )


class DocxMigrationTests(unittest.TestCase):
    maxDiff = None

    def test_corpus_gives_the_same_document(self):
        for path in sorted(glob.glob(os.path.join(CORPUS, "*.pgn"))):
            text, _ = app.read_pgn_file(path)
            for style in ("classic", "merida"):
                with self.subTest(arquivo=os.path.basename(path), estilo=style):
                    old, new = old_and_new(text, style)
                    self.assertEqual(new, old)

    @PROPERTY_SETTINGS
    @given(games())
    def test_random_games_give_the_same_document(self, game):
        old, new = old_and_new(str(game))
        self.assertEqual(new, old)


if __name__ == "__main__":
    unittest.main()
