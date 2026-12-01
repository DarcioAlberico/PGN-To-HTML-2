# -*- coding: utf-8 -*-
"""F6: apresentacao para o leitor (cabecalho completo, diagramas, comentarios)."""
import html as html_module
import os
import re
import tempfile
import unittest

import PGN_para_Livro_PERFEITO8 as app
from game_html import format_pgn_date


def heading_lines(pgn):
    block = app.convert_pgn(pgn).blocks[0]
    header = re.search(r'<div class="headers">(.*?)</div></div>', block, re.S).group(0)
    return [html_module.unescape(t) for t in re.findall(r"<div(?: class=\"info\")?>([^<]*)</div>", header)]


class HeadingTests(unittest.TestCase):
    def test_full_header_shows_ratings_round_opening_and_annotator(self):
        pgn = (
            '[Event "Torneio"]\n[Site "Rio"]\n[Date "1999.03.??"]\n[Round "3"]\n[White "Ana"]\n[Black "Bia"]\n'
            '[WhiteElo "2400"]\n[BlackElo "2350"]\n[ECO "C20"]\n[Opening "Abertura do Peao do Rei"]\n'
            '[Annotator "Corpus"]\n\n1. e4 *'
        )
        self.assertEqual(
            heading_lines(pgn),
            [
                "(1) Ana (2400) – Bia (2350) [C20]",
                "Torneio • Rio • Rodada 3 • 03/1999",
                "Abertura do Peao do Rei • Anotador: Corpus",
            ],
        )

    def test_unknown_values_are_left_out(self):
        pgn = '[Event "?"]\n[Round "-"]\n[White "Ana"]\n[WhiteElo "0"]\n[Black "?"]\n[Date "????.??.??"]\n\n1. e4 *'
        self.assertEqual(heading_lines(pgn), ["(1) Ana"])

    def test_pgn_dates_are_written_for_people(self):
        cases = {
            "2026.03.23": "23/03/2026",
            "1999.03.??": "03/1999",
            "1858.??.??": "1858",
            "????.??.??": "",
            "1999": "1999",
            "data livre": "data livre",
        }
        for raw, expected in cases.items():
            with self.subTest(data=raw):
                self.assertEqual(format_pgn_date(raw), expected)


END = "8/8/8/4k3/8/8/4P3/4K3 {side} - - 0 1"


class DiagramCaptionTests(unittest.TestCase):
    def test_initial_diagram_appears_without_setup_tag(self):
        block = app.convert_pgn(f'[Event "D"]\n[FEN "{END.format(side="w")}"]\n\n1. Kd2 *').blocks[0]
        self.assertIn("<img", block)

    def test_caption_says_who_is_to_move(self):
        for side, caption in (("w", "Brancas jogam"), ("b", "Pretas jogam")):
            with self.subTest(lado=side):
                pgn = f'[Event "D"]\n[SetUp "1"]\n[FEN "{END.format(side=side)}"]\n\n*'
                block = app.convert_pgn(pgn).blocks[0]
                self.assertRegex(block, rf'(?s)<div class="diagram[^"]*">.*<p class="diagram-caption">{caption}</p></div>')

    def test_marker_diagram_after_white_move_says_black_to_move(self):
        block = app.convert_pgn('[Event "D"]\n\n1. e4 {#diagram} e5 *').blocks[0]
        self.assertIn('<p class="diagram-caption">Pretas jogam</p>', block)

    def test_merida_diagram_has_caption_too(self):
        block = app.convert_pgn('[Event "D"]\n\n1. e4 {#diagram} e5 *', diagram_style="merida").blocks[0]
        self.assertRegex(block, r'(?s)chess-merida-diagram.*</pre><p class="diagram-caption">Pretas jogam</p></div>')

    def test_caption_style_is_in_every_preset(self):
        import html_export

        for _label, preset in html_export.get_css_preset_options():
            with self.subTest(preset=preset):
                self.assertIn(".diagram-caption", html_export.build_css(preset=preset))

    @unittest.skipUnless(app.HAS_DOCX, "python-docx indisponivel")
    def test_docx_caption_follows_the_diagram(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "livro.docx")
            result = app.convert_pgn('[Event "D"]\n\n1. e4 {#diagram} e5 *', output_dir=directory)
            app.write_docx_file(path, result)
            paragraphs = app.Document(path).paragraphs
        picture = next(i for i, p in enumerate(paragraphs) if p._element.findall(
            ".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}drawing"))
        self.assertEqual(paragraphs[picture + 1].text, "Pretas jogam")
        self.assertTrue(paragraphs[picture + 1].runs[0].italic)


@unittest.skipUnless(app.HAS_DOCX, "python-docx indisponivel")
class DocxHeadingTests(unittest.TestCase):
    def test_docx_has_the_extra_header_line(self):
        pgn = '[White "Ana"]\n[Black "Bia"]\n[Opening "Siciliana"]\n[Annotator "Kasparov"]\n\n1. e4 c5 *'
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "livro.docx")
            app.write_docx_file(path, app.convert_pgn(pgn, output_dir=directory))
            texts = [p.text for p in app.Document(path).paragraphs]
        self.assertIn("Siciliana • Anotador: Kasparov", texts)


if __name__ == "__main__":
    unittest.main()
