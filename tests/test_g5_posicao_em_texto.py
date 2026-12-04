# -*- coding: utf-8 -*-
"""G5 5.7 (UI-RF-24, B07; R2-12): o diagrama descrito em texto, para quem nao ve o tabuleiro."""
import os
import re
import tempfile
import unittest

import chess_diagrams
import PGN_para_Livro_PERFEITO8 as app

INITIAL = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
MATE = "r1bqkb1r/pppp1Qpp/2n2n2/4p3/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 0 4"  # mate do pastor
ENDING = "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"


class PositionTextTests(unittest.TestCase):
    def test_initial_position(self):
        self.assertEqual(
            chess_diagrams.position_text(INITIAL),
            "Brancas: rei e1; dama d1; torres a1 e h1; bispos c1 e f1; cavalos b1 e g1; "
            "peões a2, b2, c2, d2, e2, f2, g2 e h2. "
            "Pretas: rei e8; dama d8; torres a8 e h8; bispos c8 e f8; cavalos b8 e g8; "
            "peões a7, b7, c7, d7, e7, f7, g7 e h7.",
        )

    def test_middle_game_lists_only_what_is_on_the_board(self):
        self.assertEqual(
            chess_diagrams.position_text(MATE),
            "Brancas: rei e1; dama f7; torres a1 e h1; bispos c1 e c4; cavalos b1 e g1; "
            "peões a2, b2, c2, d2, e4, f2, g2 e h2. "
            "Pretas: rei e8; dama d8; torres a8 e h8; bispos c8 e f8; cavalos c6 e f6; "
            "peões a7, b7, c7, d7, e5, g7 e h7.",
        )

    def test_singular_piece_names(self):
        self.assertEqual(chess_diagrams.position_text(ENDING), "Brancas: rei e1; peão e2. Pretas: rei e5.")

    def test_long_label_is_the_short_label_and_the_position(self):
        label = chess_diagrams.diagram_long_label(ENDING, "Brancas jogam", "1. Kd2")
        self.assertTrue(label.startswith(chess_diagrams.diagram_label(ENDING, "Brancas jogam", "1. Kd2")))
        self.assertTrue(label.endswith("Brancas: rei e1; peão e2. Pretas: rei e5."))


def first_figure(pgn, **options):
    with tempfile.TemporaryDirectory() as directory:
        block = app.convert_pgn(pgn, output_dir=directory, **options).blocks[0]
    # A posicao em texto vem logo depois da figura (EPUB valido no epubcheck; test_g5_epub_valido).
    return re.search(r'<figure class="diagram[^"]*">.*?</figure>(?:<details class="diagram-text">.*?</details>)?',
                     block, re.S).group(0)


FEN_GAME = f'[Event "E"]\n[SetUp "1"]\n[FEN "{ENDING}"]\n\n1. Kd2 *'


class FigureHtmlTests(unittest.TestCase):
    def test_classic_diagram_is_a_figure_with_caption_and_position_text(self):
        figure = first_figure(FEN_GAME)
        self.assertRegex(figure, r'^<figure class="diagram"><img [^>]*alt="Diagrama da posição\. Brancas jogam\."')
        self.assertIn('<figcaption class="diagram-caption">Brancas jogam</figcaption>', figure)
        self.assertIn('<details class="diagram-text"><summary>Posição em texto</summary>'
                      "<p>Brancas: rei e1; peão e2. Pretas: rei e5.</p></details>", figure)

    def test_merida_diagram_too(self):
        figure = first_figure(FEN_GAME, diagram_style="merida")
        self.assertTrue(figure.startswith('<figure class="diagram diagram--merida"><pre class="chess-merida-diagram"'))
        self.assertIn("<summary>Posição em texto</summary>", figure)

    def test_position_text_is_hidden_when_printing(self):
        import html_export

        css = html_export.ensure_layout_css("")
        self.assertRegex(css, r"@media print\s*\{[^}]*\.diagram-text\s*\{\s*display:\s*none")


@unittest.skipUnless(app.HAS_DOCX, "python-docx indisponivel")
class DocxDescriptionTests(unittest.TestCase):
    def test_picture_description_has_the_position(self):
        with tempfile.TemporaryDirectory() as directory:
            result = app.convert_pgn(FEN_GAME, output_dir=directory)
            path = os.path.join(directory, "livro.docx")
            app.write_docx_file(path, result)
            shape = app.Document(path).inline_shapes[0]
        self.assertTrue(shape._inline.docPr.get("descr").endswith("Brancas: rei e1; peão e2. Pretas: rei e5."))

    def test_font_diagram_table_has_alt_text(self):
        # Estilo Merida: o diagrama e texto na fonte de xadrez, sem imagem. Vai numa tabela 1x1
        # porque paragrafo nao tem texto alternativo no Word, e tabela tem.
        w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        with tempfile.TemporaryDirectory() as directory:
            result = app.convert_pgn(FEN_GAME, output_dir=directory, diagram_style="merida")
            path = os.path.join(directory, "livro.docx")
            app.write_docx_file(path, result)
            document = app.Document(path)
        self.assertEqual(len(document.inline_shapes), 0)
        (table,) = document.tables
        tbl_pr = table._tbl.tblPr
        caption = tbl_pr.find(w + "tblCaption").get(w + "val")
        description = tbl_pr.find(w + "tblDescription").get(w + "val")
        self.assertTrue(caption.startswith("Diagrama "))
        self.assertTrue(description.startswith(caption))
        self.assertTrue(description.endswith("Brancas: rei e1; peão e2. Pretas: rei e5."))
        # Ordem do esquema: tblCaption e tblDescription sao os ultimos filhos de w:tblPr.
        self.assertEqual([child.tag for child in tbl_pr][-2:], [w + "tblCaption", w + "tblDescription"])
        self.assertEqual(table.cell(0, 0).paragraphs[0].runs[0].font.name, "ChessCuernavaca")


if __name__ == "__main__":
    unittest.main()
