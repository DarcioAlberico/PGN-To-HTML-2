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
        title = paragraphs.index("Exercício 1")
        # titulo, imagem (paragrafo sem texto), legenda, pergunta, solucao
        self.assertEqual(paragraphs[title + 1:title + 5], ["", "Pretas jogam", "Como defender?", "Solução: ♘c6"])  # figurino Unicode no DOCX


@unittest.skipUnless(app.HAS_DOCX, "python-docx indisponivel")
class DocxLinksTests(unittest.TestCase):
    def test_analysis_links_show_only_the_site_names(self):
        # Como os botoes do HTML: "Lichess · Chess.com", sem as URLs inteiras no texto.
        pgn = '[Event "D"]\n[SetUp "1"]\n[FEN "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"]\n\n1. Kd2 *'
        links = next(p for p in docx_paragraphs(pgn) if p.startswith("Lichess"))
        self.assertEqual(links, "Lichess   ·   Chess.com")

    def test_both_names_are_clickable_links_to_the_position(self):
        from docx.opc.constants import RELATIONSHIP_TYPE

        pgn = '[Event "D"]\n[SetUp "1"]\n[FEN "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"]\n\n1. Kd2 *'
        with tempfile.TemporaryDirectory() as directory:
            result = app.convert_pgn(pgn, output_dir=directory)
            path = os.path.join(directory, "livro.docx")
            app.write_docx_file(path, result)
            document = app.Document(path)
        paragraph = next(p for p in document.paragraphs if p.text.startswith("Lichess"))
        w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        r = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
        links = paragraph._p.findall(f"{w}hyperlink")
        targets = {}
        for link in links:
            rel = document.part.rels[link.get(f"{r}id")]
            self.assertEqual((rel.reltype, rel.is_external), (RELATIONSHIP_TYPE.HYPERLINK, True))
            targets["".join(t.text for t in link.iter(f"{w}t"))] = rel.target_ref
            self.assertIsNotNone(link.find(f".//{w}u"))  # sublinhado, como link
        self.assertEqual(set(targets), {"Lichess", "Chess.com"})
        self.assertTrue(targets["Lichess"].startswith("https://lichess.org/analysis/standard/8/8/8/4k3/"))
        self.assertTrue(targets["Chess.com"].startswith("https://www.chess.com/analysis?fen=8/8/8/4k3/"))

if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(app.HAS_DOCX, "python-docx indisponivel")
class DocxPageTests(unittest.TestCase):
    def test_every_page_is_a4_with_room_for_the_diagrams(self):
        # O python-docx comeca em Carta (216 x 279 mm); o livro e impresso em A4, como o PDF.
        from docx.shared import Length

        import docx_export

        pgn = '[Event "D"]\n[SetUp "1"]\n[FEN "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"]\n\n1. Kd2 *'
        with tempfile.TemporaryDirectory() as directory:
            result = app.convert_pgn(pgn, output_dir=directory)
            path = os.path.join(directory, "livro.docx")
            app.write_docx_file(path, result)
            document = app.Document(path)
        for section in document.sections:
            self.assertEqual((round(Length(section.page_width).mm), round(Length(section.page_height).mm)), (210, 297))
            usable = Length(section.page_width - section.left_margin - section.right_margin)
            self.assertGreater(usable.inches, docx_export.PICTURE_WIDTH_INCHES)

    def test_margins_are_the_same_as_the_pdf(self):
        from docx.shared import Length

        import page_size

        with tempfile.TemporaryDirectory() as directory:
            result = app.convert_pgn('[Event "M"]\n\n1. e4 e5 *', output_dir=directory)
            path = os.path.join(directory, "livro.docx")
            app.write_docx_file(path, result)
            section = app.Document(path).sections[0]
        margins = [round(Length(getattr(section, f"{side}_margin")).mm, 1)
                   for side in ("top", "bottom", "left", "right")]
        self.assertEqual(margins, [page_size.PAGE_SIZES["a4"].margin_mm] * 4)
