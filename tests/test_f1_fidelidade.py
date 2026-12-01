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

    def test_comment_only_variation_is_kept_in_mainline(self):
        # B14: o python-chess guarda estes comentarios como starting_comment de e5,
        # que nao abre variante; o renderizador os descartava.
        _, texts = book_text('[Event "V"]\n\n1. e4 ({so comentario}) {depois} 1... e5 *')
        self.assertIn("1. e4 so comentario depois 1... e5", texts[0])

    def test_comment_only_subvariation_is_kept_in_variation(self):
        _, texts = book_text('[Event "V"]\n\n1. e4 (1. d4 d5 ({x}) {y} 2. c4) e5 *')
        self.assertIn("(1. d4 d5 x y 2. c4)", texts[0])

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


class EpubTests(unittest.TestCase):
    PGN = '[Event "Fen"]\n[SetUp "1"]\n[FEN "8/8/8/8/8/8/8/K6k w - - 0 1"]\n\n1. Ka2 *'

    def test_every_chapter_links_the_stylesheet(self):
        for style in ("classic", "merida"):
            with self.subTest(style=style), tempfile.TemporaryDirectory() as directory:
                result = app.convert_pgn(self.PGN + "\n\n" + self.PGN, output_dir=directory, diagram_style=style)
                path = os.path.join(directory, "livro.epub")
                app.write_epub_file(path, result, css_text=html_export.build_css(diagram_style=style))
                with zipfile.ZipFile(path) as archive:
                    chapters = [name for name in archive.namelist() if re.search(r"/p\d+\.xhtml$", name)]
                    self.assertEqual(len(chapters), 2)
                    for name in chapters:
                        chapter = archive.read(name).decode("utf-8")
                        self.assertRegex(chapter, r'<link[^>]+href="style/style\.css"')

    def _write(self, directory, pgn, **options):
        result = app.convert_pgn(pgn, output_dir=directory, **options)
        path = os.path.join(directory, "livro.epub")
        app.write_epub_file(path, result)
        return result, zipfile.ZipFile(path)

    def test_chapter_titles_name_the_players_in_order(self):
        pgn = '[White "Ana"]\n[Black "Bia"]\n\n1. e4 *\n\n[White "Caio"]\n[Black "Duda"]\n\n1. d4 *'
        with tempfile.TemporaryDirectory() as directory:
            _, archive = self._write(directory, pgn)
            with archive:
                nav = archive.read(next(n for n in archive.namelist() if n.endswith("nav.xhtml"))).decode("utf-8")
        self.assertLess(nav.index("Ana - Bia"), nav.index("Caio - Duda"))

    def test_extra_chapters_without_summary_get_numbered_titles(self):
        pgn = '[White "Ana"]\n[Black "Bia"]\n\n1. e4 {#exercise Qual o plano?} e5 *'
        with tempfile.TemporaryDirectory() as directory:
            result, archive = self._write(directory, pgn, exercise_mode="both")
            with archive:
                nav = archive.read(next(n for n in archive.namelist() if n.endswith("nav.xhtml"))).decode("utf-8")
        self.assertGreater(len(result.blocks), len(result.summaries))
        self.assertIn(f"Partida {len(result.blocks)}", nav)

    def test_classic_diagram_image_is_inside_the_book_once(self):
        with tempfile.TemporaryDirectory() as directory:
            result = app.convert_pgn(self.PGN, output_dir=directory, diagram_style="classic")
            result.diagram_assets.append(result.diagram_assets[0])  # mesmo ativo listado duas vezes
            path = os.path.join(directory, "livro.epub")
            app.write_epub_file(path, result)
            with zipfile.ZipFile(path) as archive:
                names = archive.namelist()
                chapter = archive.read(next(n for n in names if n.endswith("/p1.xhtml"))).decode("utf-8")
        image_src = re.search(r'<img[^>]+src="([^"]+)"', chapter).group(1)
        self.assertEqual(sum(name.endswith("/" + image_src) for name in names), 1)
        self.assertEqual(len(names), len(set(names)))

    def test_merida_font_referenced_by_css_is_inside_the_book(self):
        with tempfile.TemporaryDirectory() as directory:
            result = app.convert_pgn(self.PGN, output_dir=directory, diagram_style="merida")
            path = os.path.join(directory, "livro.epub")
            app.write_epub_file(path, result)
            with zipfile.ZipFile(path) as archive:
                names = archive.namelist()
                css_name = next(name for name in names if name.endswith("style/style.css"))
                css = archive.read(css_name).decode("utf-8")
        font_urls = re.findall(r'url\("([^"]+\.ttf)"\)', css)
        self.assertTrue(font_urls)
        css_dir = os.path.dirname(css_name)
        for url in font_urls:
            self.assertIn(os.path.normpath(os.path.join(css_dir, url)).replace("\\", "/"), names)


class ReadPgnFileTests(unittest.TestCase):
    def _read(self, data):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "x.pgn")
            with open(path, "wb") as file_obj:
                file_obj.write(data)
            return app.read_pgn_file(path)

    def test_utf8_with_bom_reads_without_warning(self):
        text, warning = self._read("﻿[White \"Ló\"]".encode("utf-8"))
        self.assertEqual(text, '[White "Ló"]')
        self.assertIsNone(warning)

    def test_windows_line_endings_become_newlines(self):
        text, _ = self._read(b'[Event "x"]\r\n\r\n1. e4 *\r\n')
        self.assertEqual(text, '[Event "x"]\n\n1. e4 *\n')

    def test_invalid_game_from_crlf_file_has_single_line_breaks_in_docx(self):
        if not app.HAS_DOCX:
            self.skipTest("python-docx indisponivel")
        text, _ = self._read(b'[Event "Bad"]\r\n\r\n1. e4 e5 2. Bh6 *\r\n')
        result = app.convert_pgn(text)
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "livro.docx")
            app.write_docx_file(path, result)
            source = next(p.text for p in app.Document(path).paragraphs if "Bh6" in p.text)
        self.assertNotIn("\n\n\n", source)

    def test_windows_1252_is_decoded_with_warning(self):
        text, warning = self._read('[White "Ló"]'.encode("cp1252"))
        self.assertEqual(text, '[White "Ló"]')
        self.assertIn("Windows-1252", warning)


class DocxExportTests(unittest.TestCase):
    PGN = '[Event "Fen"]\n[SetUp "1"]\n[FEN "8/8/8/8/8/8/8/K6k w - - 0 1"]\n\n1. Ka2 *'

    def test_qt_docx_export_writes_only_the_document(self):
        import pgn_qt_window

        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "livro.docx")
            fake = mock.MagicMock()
            fake.backend = app
            fake.txt_pgn.toPlainText.return_value = self.PGN
            fake.get_selected_diagram_style.return_value = "classic"
            fake.selected_game_indexes = None
            fake.get_selected_exercise_mode.return_value = "book"
            fake.get_engine_options.return_value = {}
            fake._conversion_options = lambda: pgn_qt_window.App._conversion_options(fake)
            with mock.patch.object(pgn_qt_window.QFileDialog, "getSaveFileName", return_value=(path, "")), \
                 mock.patch.object(pgn_qt_window.QMessageBox, "information"), \
                 mock.patch.object(pgn_qt_window.QMessageBox, "warning"), \
                 mock.patch.object(pgn_qt_window.QMessageBox, "critical") as critical:
                pgn_qt_window.App.salvar_docx(fake)
            critical.assert_not_called()
            self.assertEqual(os.listdir(directory), ["livro.docx"])

    def test_tk_docx_export_writes_only_the_document(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "livro.docx")
            fake = mock.MagicMock()
            fake.txt_pgn.get.return_value = self.PGN
            fake.get_selected_diagram_style.return_value = "classic"
            fake.selected_game_indexes = None
            fake.get_selected_exercise_mode.return_value = "book"
            fake._conversion_options = lambda: app.LegacyTkApp._conversion_options(fake)
            with mock.patch.object(app.filedialog, "asksaveasfilename", return_value=path), \
                 mock.patch.object(app.messagebox, "showinfo"), \
                 mock.patch.object(app.messagebox, "showwarning"), \
                 mock.patch.object(app.messagebox, "showerror") as error:
                app.LegacyTkApp.salvar_docx(fake)
            error.assert_not_called()
            self.assertEqual(os.listdir(directory), ["livro.docx"])


class EpubUiTests(unittest.TestCase):
    """Salvar EPUB pelas duas interfaces produz livro com o CSS ligado e so o arquivo pedido."""

    PGN = '[Event "Fen"]\n[SetUp "1"]\n[FEN "8/8/8/8/8/8/8/K6k w - - 0 1"]\n\n1. Ka2 *'

    def _assert_book(self, directory):
        self.assertEqual(os.listdir(directory), ["livro.epub"])
        with zipfile.ZipFile(os.path.join(directory, "livro.epub")) as archive:
            chapter = archive.read(next(n for n in archive.namelist() if n.endswith("/p1.xhtml"))).decode("utf-8")
        self.assertIn("Ka2", chapter)
        self.assertRegex(chapter, r'<link[^>]+href="style/style\.css"')

    def test_qt_save_epub(self):
        import pgn_qt_window

        with tempfile.TemporaryDirectory() as directory:
            fake = mock.MagicMock()
            fake.backend = app
            fake.txt_pgn.toPlainText.return_value = self.PGN
            fake.get_selected_diagram_style.return_value = "merida"
            fake.selected_game_indexes = None
            fake.get_selected_exercise_mode.return_value = "book"
            fake.get_engine_options.return_value = {}
            fake.get_current_css_text.return_value = html_export.build_css(diagram_style="merida")
            fake._conversion_options = lambda: pgn_qt_window.App._conversion_options(fake)
            path = os.path.join(directory, "livro.epub")
            with mock.patch.object(pgn_qt_window.QFileDialog, "getSaveFileName", return_value=(path, "")), \
                 mock.patch.object(pgn_qt_window.QMessageBox, "information"), \
                 mock.patch.object(pgn_qt_window.QMessageBox, "critical") as critical:
                pgn_qt_window.App.salvar_epub(fake)
            critical.assert_not_called()
            self._assert_book(directory)

    def test_tk_save_epub(self):
        with tempfile.TemporaryDirectory() as directory:
            fake = mock.MagicMock()
            fake.txt_pgn.get.return_value = self.PGN
            fake.get_selected_diagram_style.return_value = "classic"
            fake.selected_game_indexes = None
            fake.get_selected_exercise_mode.return_value = "book"
            fake.get_current_css_text.return_value = html_export.build_css()
            fake._conversion_options = lambda: app.LegacyTkApp._conversion_options(fake)
            path = os.path.join(directory, "livro.epub")
            with mock.patch.object(app.filedialog, "asksaveasfilename", return_value=path), \
                 mock.patch.object(app.messagebox, "showinfo"), \
                 mock.patch.object(app.messagebox, "showerror") as error:
                app.LegacyTkApp.salvar_epub(fake)
            error.assert_not_called()
            self._assert_book(directory)


class MeridaPngTests(unittest.TestCase):
    def test_failure_message_names_the_qt_cause(self):
        with tempfile.TemporaryDirectory() as directory, \
             mock.patch.object(chess_diagrams, "render_merida_diagram_png_qt", side_effect=RuntimeError("qt-quebrado")), \
             mock.patch.object(chess_diagrams, "Image", None):
            with self.assertRaises(RuntimeError) as raised:
                chess_diagrams.render_merida_diagram_png("!\"#", os.path.join(directory, "x.png"))
        self.assertIn("qt-quebrado", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
