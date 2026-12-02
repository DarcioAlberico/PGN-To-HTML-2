# -*- coding: utf-8 -*-
"""Figurinos nos lances (fonte SkakNew) e maiúscula no início dos parágrafos."""
import os
import shutil
import tempfile
import unittest
from unittest import mock

import PGN_para_Livro_PERFEITO8 as app
import chess_diagrams
import html_export
from figurines import (
    FIGURINE_CSS_MARKER,
    FIGURINE_FONT_FILENAME,
    capitalize_paragraph,
    figurine_html,
    figurine_parts,
    strip_figurine_tags,
)
from conftest import SCRATCH_DIR


class FigurineHtmlTests(unittest.TestCase):
    def test_piece_letters_get_the_figurine_span(self):
        self.assertEqual(figurine_html("12. Nf3"), '12. <span class="fig">N</span>f3')
        self.assertEqual(figurine_html("8... Bxe5+"), '8... <span class="fig">B</span>xe5+')
        self.assertEqual(figurine_html("Rae1"), '<span class="fig">R</span>ae1')
        self.assertEqual(figurine_html("e8=Q#"), 'e8=<span class="fig">Q</span>#')

    def test_pawn_moves_castling_and_nags_are_untouched(self):
        for san in ("e4", "exd5", "O-O", "O-O-O", "1. e4!?", "Z0"):
            self.assertEqual(figurine_html(san), san)

    def test_strip_gives_back_the_san(self):
        for san in ("12. Nf3", "e8=Q#", "(Bb5 a6) 3... Kxh7"):
            self.assertEqual(strip_figurine_tags(figurine_html(san)), san)

    def test_docx_parts_use_unicode_figurines(self):
        self.assertEqual(figurine_parts("2. Nf3"), [("2. ", False), ("♘", True), ("f3", False)])
        self.assertEqual(figurine_parts("e4"), [("e4", False)])


class FigurineBookTests(unittest.TestCase):
    PGN = '[Event "F"]\n\n1. e4 e5 2. Nf3 (2. Bc4 Nf6) 2... Nc6 3. Bb5 *'

    def test_moves_and_variations_carry_figurines_and_css(self):
        result = app.convert_pgn(self.PGN, output_dir=SCRATCH_DIR)
        block = result.blocks[0]
        self.assertIn('2. <span class="fig">N</span>f3', block)
        self.assertIn('(2. <span class="fig">B</span>c4', block)
        document = html_export.gerar_html_final(result.blocks)
        self.assertIn(FIGURINE_CSS_MARKER, document)
        self.assertIn(f'url("{chess_diagrams.get_figurine_font_href()}")', document)

    def test_user_css_without_figurines_gets_them(self):
        css = html_export.finalize_css("body { color: red; }", chess_diagrams.CLASSIC_DIAGRAM_STYLE)
        self.assertEqual(css.count(FIGURINE_CSS_MARKER), 1)
        self.assertEqual(html_export.finalize_css(css, chess_diagrams.CLASSIC_DIAGRAM_STYLE).count(FIGURINE_CSS_MARKER), 1)

    def test_figurine_font_is_copied_with_classic_diagrams(self):
        with tempfile.TemporaryDirectory() as folder:
            chess_diagrams.copy_support_files(chess_diagrams.CLASSIC_DIAGRAM_STYLE, folder)
            self.assertTrue(os.path.isfile(os.path.join(folder, "Fonts", FIGURINE_FONT_FILENAME)))
            for path in chess_diagrams.get_figurine_font_paths():  # a SemFig tambem, se estiver aqui
                self.assertTrue(os.path.isfile(os.path.join(folder, "Fonts", os.path.basename(path))))

    def fonts_dir_with(self, *names):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        for name in names:
            with open(os.path.join(folder, name), "wb") as file_obj:
                file_obj.write(b"fonte")
        return folder

    def test_semfig_is_preferred_when_present(self):
        folder = self.fonts_dir_with("SkakNew.otf", "SemFign.TTF")
        with mock.patch.object(chess_diagrams, "font_dir", return_value=folder):
            self.assertEqual(chess_diagrams.get_figurine_font_href(), "Fonts/SemFign.TTF")
            css = chess_diagrams.get_figurine_css()
        self.assertIn('format("truetype")', css)
        self.assertIn("font-size: 1em;", css)

    def test_skaknew_is_the_fallback_of_the_repository(self):
        folder = self.fonts_dir_with("SkakNew.otf")
        with mock.patch.object(chess_diagrams, "font_dir", return_value=folder):
            self.assertEqual(chess_diagrams.get_figurine_font_href(), "Fonts/SkakNew.otf")
            self.assertIn("font-size: 1.12em;", chess_diagrams.get_figurine_css())

    def test_css_saved_with_the_old_marker_gets_the_new_font_face(self):
        old = '/* pgn-to-html: figurinos v1 */\n@font-face { font-family: "PGN Figurine"; }'
        css = html_export.finalize_css(old, chess_diagrams.CLASSIC_DIAGRAM_STYLE)
        self.assertLess(css.index("figurinos v1"), css.index(FIGURINE_CSS_MARKER))

    def test_figurine_font_is_not_a_diagram_font(self):
        names = [spec["font_filename"] for spec in chess_diagrams.get_diagram_font_specs()]
        self.assertNotIn(FIGURINE_FONT_FILENAME, names)

    def test_cursor_fen_still_counts_moves_with_figurines(self):
        block = app.convert_pgn(self.PGN, output_dir=SCRATCH_DIR).blocks[0]
        offset = block.index(figurine_html("3. Bb5")) + len(figurine_html("3. Bb5"))
        fen = app.infer_fen_from_html_cursor(self.PGN, block, offset)
        self.assertTrue(fen.startswith("r1bqkbnr/pppp1ppp/2n5/1B2p3/4P3/5N2"))


class CapitalizeTests(unittest.TestCase):
    def test_first_letter_becomes_uppercase(self):
        self.assertEqual(capitalize_paragraph("a ideia é atacar"), "A ideia é atacar")
        self.assertEqual(capitalize_paragraph("ótimo lance"), "Ótimo lance")
        self.assertEqual(capitalize_paragraph('"bom" lance'), '"Bom" lance')
        self.assertEqual(capitalize_paragraph("(com ideia)"), "(Com ideia)")
        self.assertEqual(capitalize_paragraph("exemplo"), "Exemplo")

    def test_pawn_move_digit_and_empty_are_kept(self):
        for text in ("e4 era melhor", "exd5 era melhor", "1. e4", "", "Já"):
            self.assertEqual(capitalize_paragraph(text), text)

    def test_comment_paragraphs_start_uppercase_in_the_book(self):
        pgn = ('[Event "C"]\n\n{abertura italiana} 1. e4 {bom lance} e5 2. Nf3 '
               '{uma explicacao longa ' + "x" * 130 + '} (2. Bc4 {outra ideia} Nf6) 2... Nc6 *')
        block = app.convert_pgn(pgn, output_dir=SCRATCH_DIR).blocks[0]
        self.assertIn('<p class="comment">Abertura italiana</p>', block)
        self.assertIn('<p class="comment">Uma explicacao longa', block)
        self.assertIn("bom lance", block)  # no meio do paragrafo de lances, fica como esta
        self.assertIn("outra ideia", block)  # comentario depois de lance na variante, idem


if __name__ == "__main__":
    unittest.main()
