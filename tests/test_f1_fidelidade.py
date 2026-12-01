# -*- coding: utf-8 -*-
"""Testes de comportamento da fase F1 (docs/engenharia/03-roadmap.md).

Cada teste usa um PGN minimo e verifica o que o leitor ve no livro: o texto
renderizado, sem as tags.
"""
import os
import re
import tempfile
import unittest
import zipfile
from unittest import mock

import PGN_para_Livro_PERFEITO8 as app
import chess_diagrams
import html_export
from models import MoveAnalysis


def visible_text(html_text):
    """Texto que o leitor ve: sem tags, com entidades resolvidas e espacos normalizados."""
    import html as html_module

    text = re.sub(r"<[^>]+>", " ", html_text)
    text = re.sub(r"\s+", " ", html_module.unescape(text)).strip()
    return text.replace("( ", "(").replace(" )", ")")


def book_text(pgn):
    result = app.convert_pgn(pgn)
    return result, [visible_text(block) for block in result.blocks]


class EscapeTests(unittest.TestCase):
    def test_result_header_is_escaped(self):
        result = app.convert_pgn('[Event "x"]\n[Result "<b>X</b>"]\n\n1. e4 *')
        self.assertNotIn("<b>", result.blocks[0])
        self.assertIn("&lt;b&gt;X&lt;/b&gt;", result.blocks[0])

    def test_engine_badge_attribute_cannot_be_broken(self):
        analysis = MoveAnalysis(game_index=1, ply=1, san="e4", fen="", best_move='e4" onmouseover="x')
        badge = app._render_move_analysis_badge(analysis)
        self.assertNotIn('" onmouseover="', badge)


class NotationOrderTests(unittest.TestCase):
    def test_variation_follows_the_move_it_replaces(self):
        _, texts = book_text('[Event "V"]\n\n1. e4 (1. d4 d5) e5 *')
        self.assertIn("1. e4 (1. d4 d5) 1... e5", texts[0])

    def test_move_comment_comes_before_its_variations(self):
        _, texts = book_text('[Event "V"]\n\n1. e4 {bom lance} (1. d4 d5) 1... e5 *')
        self.assertIn("1. e4 bom lance (1. d4 d5) 1... e5", texts[0])

    def test_variation_starting_comment_is_kept_and_black_gets_number(self):
        _, texts = book_text('[Event "V"]\n\n1. e4 e5 ( {idea} 1... c5) 2. Nf3 *')
        self.assertIn("(idea 1... c5)", texts[0])

    def test_nested_variation_follows_the_move_it_replaces(self):
        _, texts = book_text('[Event "V"]\n\n1. e4 (1. d4 d5 (1... Nf6) 2. c4) e5 *')
        self.assertIn("(1. d4 d5 (1... Nf6) 2. c4)", texts[0])

    def test_black_move_after_subvariation_gets_number(self):
        _, texts = book_text('[Event "V"]\n\n1. e4 (1. d4 d5 2. c4 (2. Nf3 Nf6) 2... e6) e5 *')
        self.assertIn("(2. Nf3 Nf6) 2... e6", texts[0])

    def test_black_move_after_comment_in_variation_gets_number(self):
        _, texts = book_text('[Event "V"]\n\n1. e4 (1. d4 {ideia} d5) e5 *')
        self.assertIn("(1. d4 ideia 1... d5)", texts[0])


class AnnotationTests(unittest.TestCase):
    def test_common_nags_have_symbols(self):
        _, texts = book_text('[Event "N"]\n\n1. e4 $13 e5 $10 *')
        self.assertIn("1. e4∞ e5=", texts[0])

    def test_unknown_nag_is_shown_not_dropped(self):
        _, texts = book_text('[Event "N"]\n\n1. e4 $250 e5 *')
        self.assertIn("1. e4$250 e5", texts[0])

    def test_clock_and_eval_commands_are_hidden(self):
        _, texts = book_text('[Event "C"]\n\n1. e4 { [%clk 0:05:00] [%eval 0.3] bom } e5 *')
        self.assertIn("bom", texts[0])
        self.assertNotIn("%clk", texts[0])
        self.assertNotIn("%eval", texts[0])

    def test_unknown_command_is_kept(self):
        _, texts = book_text('[Event "C"]\n\n1. e4 { [%foo bar] nota } e5 *')
        self.assertIn("[%foo bar] nota", texts[0])


class InvalidGameTests(unittest.TestCase):
    PGN = '[Event "Bad"]\n\n1. e4 e5 2. Bh6 Nf6 3. d4 *\n\n[Event "Good"]\n\n1. d4 d5 *'

    def test_invalid_game_keeps_original_text_and_warns(self):
        result, texts = book_text(self.PGN)
        self.assertEqual(len(result.blocks), 2)
        self.assertIn("2. Bh6 Nf6 3. d4", texts[0])
        self.assertTrue(any("Partida 1" in warning for warning in result.warnings))

    def test_following_game_is_converted(self):
        _, texts = book_text(self.PGN)
        self.assertIn("1. d4 d5", texts[1])

    def test_original_text_reaches_docx(self):
        if not app.HAS_DOCX:
            self.skipTest("python-docx indisponivel")
        result = app.convert_pgn(self.PGN)
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "livro.docx")
            app.write_docx_file(path, result)
            document_text = " ".join(paragraph.text for paragraph in app.Document(path).paragraphs)
        self.assertIn("2. Bh6 Nf6 3. d4", document_text)


class HtmlDocumentTests(unittest.TestCase):
    def test_document_declares_language_and_viewport(self):
        document = html_export.gerar_html_final(["x"])
        self.assertIn('<html lang="pt-BR">', document)
        self.assertIn('name="viewport"', document)

    def test_preformatted_text_wraps_in_every_preset(self):
        for _label, preset in html_export.get_css_preset_options():
            with self.subTest(preset=preset):
                document = html_export.gerar_html_final(["x"], css_preset=preset)
                self.assertRegex(document, r"pre\s*\{[^}]*white-space:\s*pre-wrap")

    def test_custom_css_also_gets_wrapping_rule(self):
        document = html_export.gerar_html_final(["x"], css_text="body { color: red; }")
        self.assertRegex(document, r"pre\s*\{[^}]*white-space:\s*pre-wrap")


if __name__ == "__main__":
    unittest.main()
