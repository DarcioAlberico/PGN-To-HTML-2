# -*- coding: utf-8 -*-
"""DOCX gerado dos elementos (docx_export.py): o que o leitor ve no documento."""
import os
import tempfile
import unittest

import PGN_para_Livro_PERFEITO8 as app


def docx_paragraphs(pgn, **options):
    with tempfile.TemporaryDirectory() as directory:
        result = app.convert_pgn(pgn, output_dir=directory, **options)
        path = os.path.join(directory, "livro.docx")
        app.write_docx_file(path, result)
        return [p.text for p in app.Document(path).paragraphs]


@unittest.skipUnless(app.HAS_DOCX, "python-docx indisponivel")
class DocxExerciseTests(unittest.TestCase):
    PGN = '[Event "E"]\n\n1. e4 e5 2. Qh5 {#exercise Como defender?} 2... Nc6 *'

    def test_exercise_has_its_title_question_and_labelled_solution(self):
        paragraphs = docx_paragraphs(self.PGN, exercise_mode="exercises")
        title = paragraphs.index("Exercicio 1")
        # titulo, imagem (paragrafo sem texto), legenda, pergunta, solucao
        self.assertEqual(paragraphs[title + 1:title + 5], ["", "Pretas jogam", "Como defender?", "Solucao: Nc6"])


@unittest.skipUnless(app.HAS_DOCX, "python-docx indisponivel")
class DocxLinksTests(unittest.TestCase):
    def test_analysis_links_are_separated_by_a_single_bar(self):
        pgn = '[Event "D"]\n[SetUp "1"]\n[FEN "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"]\n\n1. Kd2 *'
        links = next(p for p in docx_paragraphs(pgn) if p.startswith("Lichess:"))
        self.assertRegex(links, r"^Lichess: https://lichess\.org/\S+ \| Chess\.com: https://www\.chess\.com/\S+$")

    def test_both_links_are_underlined(self):
        pgn = '[Event "D"]\n[SetUp "1"]\n[FEN "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"]\n\n1. Kd2 *'
        with tempfile.TemporaryDirectory() as directory:
            result = app.convert_pgn(pgn, output_dir=directory)
            path = os.path.join(directory, "livro.docx")
            app.write_docx_file(path, result)
            runs = next(p.runs for p in app.Document(path).paragraphs if p.text.startswith("Lichess:"))
        underlined = {run.text.split(":")[0] for run in runs if run.underline}
        self.assertEqual(underlined, {"Lichess", "Chess.com"})


if __name__ == "__main__":
    unittest.main()
