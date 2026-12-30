# -*- coding: utf-8 -*-
"""F6: apresentacao para o leitor (cabecalho completo, diagramas, comentarios)."""
import html as html_module
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

import PGN_para_Livro_PERFEITO8 as app
from figurines import strip_figurine_tags
from game_html import format_pgn_date
from conftest import SCRATCH_DIR


def heading_lines(pgn):
    block = app.convert_pgn(pgn, output_dir=SCRATCH_DIR).blocks[0]
    header = re.search(r'<header class="headers game-header">(.*?)</header>', block, re.S).group(1)
    return [html_module.unescape(t) for t in re.findall(r'<(?:h2 class="game-title"|p class="info")>([^<]*)</', header)]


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

    def test_game_without_players_is_named_like_in_the_table_of_contents(self):
        self.assertEqual(heading_lines('[Event "Exercicio"]\n[ECO "C20"]\n\n1. e4 *'),
                         ["Partida 1 [C20]", "Exercicio"])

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
        block = app.convert_pgn(f'[Event "D"]\n[FEN "{END.format(side="w")}"]\n\n1. Kd2 *', output_dir=SCRATCH_DIR).blocks[0]
        self.assertIn("<img", block)

    def test_caption_says_who_is_to_move(self):
        for side, caption in (("w", "Brancas jogam"), ("b", "Pretas jogam")):
            with self.subTest(lado=side):
                pgn = f'[Event "D"]\n[SetUp "1"]\n[FEN "{END.format(side=side)}"]\n\n*'
                block = app.convert_pgn(pgn, output_dir=SCRATCH_DIR).blocks[0]
                self.assertRegex(block, rf'(?s)<figure class="diagram[^"]*">.*<figcaption class="diagram-caption">{caption}</figcaption>')

    def test_marker_diagram_after_white_move_says_black_to_move(self):
        block = app.convert_pgn('[Event "D"]\n\n1. e4 {#diagram} e5 *', output_dir=SCRATCH_DIR).blocks[0]
        self.assertIn('<figcaption class="diagram-caption">Pretas jogam</figcaption>', block)

    def test_merida_diagram_has_caption_too(self):
        block = app.convert_pgn('[Event "D"]\n\n1. e4 {#diagram} e5 *', diagram_style="merida", output_dir=SCRATCH_DIR).blocks[0]
        self.assertRegex(block, r'(?s)chess-merida-diagram.*</pre><figcaption class="diagram-caption">Pretas jogam</figcaption>')

    def test_caption_of_a_fen_without_side_to_move_is_white(self):
        from game_html import side_to_move_caption

        self.assertEqual(side_to_move_caption("8/8/8/4k3/8/8/4P3/4K3"), "Brancas jogam")
        self.assertEqual(side_to_move_caption("8/8/8/4k3/8/8/4P3/4K3 b"), "Pretas jogam")

    def test_screen_reader_gets_the_position_and_who_moves(self):
        # RNF-09 e UI-RF-24: o texto alternativo diz o lance e quem joga, nos dois
        # estilos; o FEN, que o leitor de tela soletraria, nao entra.
        label = "Diagrama após 1. e4. Pretas jogam."
        classic = app.convert_pgn('[Event "D"]\n\n1. e4 {#diagram} e5 *', output_dir=SCRATCH_DIR).blocks[0]
        self.assertIn(f'alt="{label}"', classic)
        merida = app.convert_pgn('[Event "D"]\n\n1. e4 {#diagram} e5 *', diagram_style="merida", output_dir=SCRATCH_DIR).blocks[0]
        self.assertRegex(merida, rf'<pre class="chess-merida-diagram" role="img" aria-label="{re.escape(label)}"')

    def test_failed_diagram_becomes_a_notice_without_analysis_links(self):
        with mock.patch("chess_diagrams.render_diagram_html", side_effect=OSError("disco cheio")):
            result = app.convert_pgn('[Event "D"]\n\n1. e4 {#diagram} e5 *', output_dir=SCRATCH_DIR)
        block = result.blocks[0]
        self.assertIn("Não foi possível gerar o diagrama após o lance 1 desta partida.", block)
        self.assertNotIn("analysis-links", block)
        self.assertEqual(paragraphs(block), [("mainline", "1. e4"), ("mainline", "1... e5")])
        self.assertTrue(any("disco cheio" in warning for warning in result.warnings))

    def test_exercise_without_question_or_solution_gets_default_texts(self):
        result = app.convert_pgn('[Event "E"]\n\n1. e4 e5 2. Qh5 {#exercise} *', exercise_mode="both", output_dir=SCRATCH_DIR)
        exercise = html_module.unescape(result.exercise_blocks[0])
        self.assertIn('<p class="exercise-question">Encontre o melhor lance.</p>', exercise)
        self.assertIn("<p>Solução não informada.</p>", exercise)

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
    def test_docx_picture_has_the_same_alt_text_as_the_html(self):
        # RNF-09 no DOCX: o texto alternativo (wp:docPr/@descr) comeca pelo alt do HTML e, desde
        # o G5 (5.7), segue com a posicao em texto (descricao longa).
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "livro.docx")
            result = app.convert_pgn('[Event "D"]\n\n1. e4 {#diagram} e5 *', output_dir=directory)
            app.write_docx_file(path, result)
            shapes = app.Document(path).inline_shapes
            descriptions = [shape._inline.docPr.get("descr") for shape in shapes]
        self.assertEqual(len(descriptions), 1)
        self.assertTrue(descriptions[0].startswith("Diagrama após 1. e4. Pretas jogam. Brancas: rei e1;"))
        self.assertIn('alt="Diagrama após 1. e4. Pretas jogam."', result.blocks[0])


def paragraphs(block):
    return [
        (cls, re.sub(r"\s+", " ", html_module.unescape(re.sub(r"<[^>]+>", " ", strip_figurine_tags(inner)))).strip())
        for cls, inner in re.findall(r'<p class="(mainline|comment|variant)"[^>]*>(.*?)</p>', block, re.S)
    ]


class InlineCommentTests(unittest.TestCase):
    def test_short_comment_stays_in_the_move_paragraph(self):
        block = app.convert_pgn('[Event "C"]\n\n1. e4 {bom lance} 1... e5 2. Nf3 *', output_dir=SCRATCH_DIR).blocks[0]
        self.assertEqual(paragraphs(block), [("mainline", "1. e4 bom lance 1... e5 2. Nf3")])
        self.assertIn('<span class="cmt">bom lance</span>', block)

    def test_long_comment_keeps_its_own_paragraph(self):
        long_text = "uma ideia " * 13  # 130 caracteres
        block = app.convert_pgn(f'[Event "C"]\n\n1. e4 {{{long_text}}} 1... e5 *', output_dir=SCRATCH_DIR).blocks[0]
        self.assertEqual([cls for cls, _ in paragraphs(block)], ["mainline", "comment", "mainline"])

    def test_comment_of_exactly_120_characters_is_inline(self):
        text = "x" * 120
        block = app.convert_pgn(f'[Event "C"]\n\n1. e4 {{{text}}} 1... e5 *', output_dir=SCRATCH_DIR).blocks[0]
        self.assertEqual([cls for cls, _ in paragraphs(block)], ["mainline"])

    def test_clock_only_comment_does_not_break_the_paragraph(self):
        block = app.convert_pgn('[Event "C"]\n\n1. e4 {[%clk 0:05:00]} e5 2. Nf3 *', output_dir=SCRATCH_DIR).blocks[0]
        self.assertEqual(paragraphs(block), [("mainline", "1. e4 e5 2. Nf3")])

    def test_short_comment_with_diagram_closes_the_paragraph_after_the_text(self):
        block = app.convert_pgn('[Event "C"]\n\n1. e4 {Centro #diagram} e5 *', output_dir=SCRATCH_DIR).blocks[0]
        self.assertEqual(paragraphs(block), [("mainline", "1. e4 Centro"), ("mainline", "1... e5")])
        self.assertLess(block.index("Centro"), block.index("<img"))

    def test_short_comment_before_a_move_is_inline_too(self):
        block = app.convert_pgn('[Event "C"]\n\n1. e4 ({so isto}) {e mais} 1... e5 *', output_dir=SCRATCH_DIR).blocks[0]
        self.assertEqual(paragraphs(block)[0], ("mainline", "1. e4 so isto e mais 1... e5"))

    @unittest.skipUnless(app.HAS_DOCX, "python-docx indisponivel")
    def test_docx_inline_comment_is_italic_inside_the_move_paragraph(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "livro.docx")
            app.write_docx_file(path, app.convert_pgn('[Event "C"]\n\n1. e4 {bom} 1... e5 *', output_dir=directory))
            paragraph = next(p for p in app.Document(path).paragraphs if p.text.startswith("1. e4"))
        self.assertEqual(paragraph.text, "1. e4 bom 1... e5")
        self.assertEqual([(run.text, bool(run.italic)) for run in paragraph.runs if run.text.strip()],
                         [("1. e4", False), ("bom", True), ("1... e5", False)])


@unittest.skipUnless(app.HAS_DOCX, "python-docx indisponivel")
class DocxHeadingTests(unittest.TestCase):
    def test_docx_has_the_extra_header_line(self):
        pgn = '[White "Ana"]\n[Black "Bia"]\n[Opening "Siciliana"]\n[Annotator "Kasparov"]\n\n1. e4 c5 *'
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "livro.docx")
            app.write_docx_file(path, app.convert_pgn(pgn, output_dir=directory))
            texts = [p.text for p in app.Document(path).paragraphs]
        self.assertIn("Siciliana • Anotador: Kasparov", texts)


def _has_web_engine():
    try:
        import PySide6.QtWebEngineWidgets  # noqa: F401
    except ImportError:
        return False
    return True


TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(TESTS_DIR)


def _book_in_chromium(directory, games, style, mode, target):
    """Gera o livro pela linha de comando e o abre no Chromium (pagina_chromium.py)."""
    import json
    import subprocess
    import sys

    pgn = os.path.join(directory, "amostra.pgn")
    with open(pgn, "w", encoding="utf-8") as out:
        for name in games:
            with open(os.path.join(TESTS_DIR, "corpus", name + ".pgn"), encoding="utf-8") as source:
                out.write(source.read() + "\n\n")
    html_path = os.path.join(directory, "livro.html")
    subprocess.run([sys.executable, os.path.join(REPO_DIR, "PGN_To_HTML_2", "cli.py"), pgn, "-o", html_path,
                    "--style", style, "--exercise-mode", "both", "--no-timestamp"], check=True, capture_output=True)
    probe = subprocess.run([sys.executable, os.path.join(TESTS_DIR, "pagina_chromium.py"), mode, html_path, target],
                           check=True, capture_output=True, text=True, timeout=120)
    return json.loads(probe.stdout.strip().splitlines()[-1])


@unittest.skipUnless(_has_web_engine(), "Qt WebEngine indisponivel")
class PhoneWidthTests(unittest.TestCase):
    """Livro aberto num celular (375 px): nada pode passar da largura da tela."""

    def page_width(self, style):
        with tempfile.TemporaryDirectory() as directory:
            return _book_in_chromium(directory, ("11_exercicio", "19_opera_comentada"), style, "largura", "375")

    def test_classic_book_fits_a_phone_screen(self):
        width = self.page_width("classic")
        self.assertLessEqual(width["scroll"], width["inner"])

    @unittest.skipIf(app.chess_diagrams.get_merida_font_source_path() is None, "ChessMerida.ttf ausente")
    def test_merida_book_fits_a_phone_screen(self):
        width = self.page_width("merida")
        self.assertLessEqual(width["scroll"], width["inner"])


@unittest.skipUnless(_has_web_engine(), "Qt WebEngine indisponivel")
class ContrastTests(unittest.TestCase):
    def test_every_preset_meets_wcag_aa_contrast(self):
        # RNF-09: texto do livro, botoes de analise, exercicio e rodape, em todos os temas.
        import json
        import shutil
        import subprocess
        import sys
        from concurrent.futures import ThreadPoolExecutor

        def probe(folder):
            done = subprocess.run([sys.executable, os.path.join(TESTS_DIR, "pagina_chromium.py"), "contraste",
                                   folder, "-"], check=True, capture_output=True, text=True, timeout=300)
            return json.loads(done.stdout.strip().splitlines()[-1])

        with tempfile.TemporaryDirectory() as directory:
            text = "".join(
                open(os.path.join(TESTS_DIR, "corpus", name + ".pgn"), encoding="utf-8").read() + "\n\n"
                for name in ("11_exercicio", "19_opera_comentada", "12_invalida_e_valida", "03_variantes_aninhadas")
            )
            result = app.convert_pgn(text, output_dir=directory, exercise_mode="both")
            import theme_presets

            # Todas as combinacoes tema x comentarios (eram as 20 antigas: o Noturno e os temas de
            # 2026-12-04 ficavam de fora).
            # Uma pasta e um Chromium por estilo de comentario: as paginas abrem em paralelo.
            folders = []
            for comments, _ in theme_presets.COMMENT_STYLES:
                folder = os.path.join(directory, comments)
                shutil.copytree(os.path.join(directory, "Diagrams"), os.path.join(folder, "Diagrams"))
                folders.append(folder)
                for theme, _ in theme_presets.THEMES:
                    preset = theme_presets.join_preset(theme, comments)
                    with open(os.path.join(folder, preset + ".html"), "w", encoding="utf-8") as out:
                        out.write(app.gerar_html_final(result.blocks, css_preset=preset, summaries=result.summaries))
            with ThreadPoolExecutor(len(folders)) as pool:
                pages = {page: items for found in pool.map(probe, folders) for page, items in found.items()}
        self.assertEqual(len(pages), len(theme_presets.THEMES) * len(theme_presets.COMMENT_STYLES))
        failing = {page: items for page, items in pages.items() if items}
        self.assertEqual(failing, {})


class PdfRendererChoiceTests(unittest.TestCase):
    def test_qt_is_used_when_available_and_playwright_otherwise(self):
        import pdf_export
        import qt_pdf

        with mock.patch.object(qt_pdf, "available", return_value=True):
            self.assertIs(pdf_export.default_pdf_renderer(), qt_pdf.render_pdf_with_qt)
        with mock.patch.object(qt_pdf, "available", return_value=False):
            self.assertIs(pdf_export.default_pdf_renderer(), pdf_export._render_pdf_with_playwright)

    def test_qt_is_unavailable_without_pyside(self):
        import qt_pdf

        with mock.patch("importlib.util.find_spec", side_effect=ModuleNotFoundError("PySide6")):
            self.assertFalse(qt_pdf.available())

    def test_child_error_shows_its_last_line(self):

        import qt_pdf

        # G3 (3.7): o filho roda por Popen, para poder ser cancelado no meio.
        child = mock.Mock(returncode=1)
        child.communicate.return_value = ("", "aviso do Qt\nO motivo de verdade\n")
        with mock.patch.object(qt_pdf.subprocess, "Popen", return_value=child):
            with self.assertRaisesRegex(RuntimeError, r"Qt WebEngine: O motivo de verdade$"):
                qt_pdf.render_pdf_with_qt("livro.html", "livro.pdf")


def _has_pymupdf():
    try:
        import fitz  # noqa: F401
    except ImportError:
        return False
    return True


@unittest.skipUnless(_has_web_engine() and _has_pymupdf(), "Qt WebEngine ou PyMuPDF indisponivel")
class PrintedBookTests(unittest.TestCase):
    def _line_starts(self, preset):
        """Margens esquerdas (em pontos) das linhas da partida no PDF do tema."""
        import fitz
        import html_export

        with tempfile.TemporaryDirectory() as directory:
            comment = "O plano das brancas continua o mesmo de antes. " * 60
            result = app.convert_pgn(f'[White "A"]\n[Black "B"]\n\n1. e4 {{{comment}}} e5 *', output_dir=directory)
            pdf_path = os.path.join(directory, "livro.pdf")
            app.write_pdf_file(pdf_path, result, css_text=html_export.build_css(preset=preset))
            with fitz.open(pdf_path) as pdf:
                return {round(line["bbox"][0]) for page in pdf for block in page.get_text("dict")["blocks"]
                        for line in block.get("lines", ())
                        if "plano" in "".join(span["text"] for span in line["spans"])}

    def test_publisher_theme_prints_in_two_columns(self):
        half = 595 / 2  # A4 em pontos
        starts = self._line_starts("publisher-quality")
        self.assertTrue(any(x < half for x in starts) and any(x > half for x in starts), starts)

    def test_publisher_pages_have_title_and_number_except_the_title_page(self):
        import fitz
        import html_export
        from models import BookInfo

        title = 'Defesa "Dragão" \\ <1>'
        with tempfile.TemporaryDirectory() as directory:
            result = app.convert_pgn("1. e4 e5 *", output_dir=directory)
            pdf_path = os.path.join(directory, "livro.pdf")
            for preset, title_shown in (("publisher-quality", True), ("publisher-thinkers", False),
                                        ("publisher-solis", True), ("classic", False)):
                with self.subTest(preset=preset):
                    app.write_pdf_file(pdf_path, result, css_text=html_export.build_css(preset=preset),
                                       info=BookInfo(title=title))
                    with fitz.open(pdf_path) as pdf:
                        margins = [" ".join(" ".join(block[4] for block in page.get_text("blocks")
                                                     if block[3] < 51 or block[1] > page.rect.height - 51).split())
                                   for page in pdf]
                    self.assertEqual(margins[0], "")
                    self.assertEqual("2" in margins[1].split(), preset != "classic")
                    self.assertEqual(title in margins[1], title_shown)

    def test_running_title_only_in_themes_that_use_it(self):
        self.assertIn('<html lang="pt-BR"><head>', app.gerar_html_final([], css_preset="modern"))
        self.assertIn("--book-running-title", app.gerar_html_final([], css_preset="solis").split("<head>")[0])

    def test_everyman_theme_prints_in_one_column(self):
        self.assertTrue(all(x < 595 / 2 for x in self._line_starts("publisher-everyman")))

    def test_exercise_is_not_split_across_pages(self):
        # Exportacao PDF padrao do programa (write_pdf_file sem renderer): o
        # Chromium do Qt WebEngine, sem Playwright. Nesta ordem, o exercicio
        # comeca perto do fim de uma pagina A4.
        import fitz

        with tempfile.TemporaryDirectory() as directory:
            text = "".join(
                open(os.path.join(TESTS_DIR, "corpus", name + ".pgn"), encoding="utf-8").read() + "\n\n"
                for name in ("19_opera_comentada", "03_variantes_aninhadas", "11_exercicio")
            )
            result = app.convert_pgn(text, output_dir=directory, exercise_mode="both")
            pdf_path = os.path.join(directory, "livro.pdf")
            with mock.patch.dict(sys.modules, {"playwright": None, "playwright.sync_api": None}):
                app.write_pdf_file(pdf_path, result)
            with fitz.open(pdf_path) as document:
                pages = [page.get_text() for page in document]
        title_page = next(i for i, text in enumerate(pages) if "Exercício 1" in text)
        self.assertIn("Como defender?", pages[title_page])

    def test_analysis_buttons_are_left_out_of_the_printed_page(self):
        # Decisao do usuario: os botoes Lichess/Chess.com nao servem no papel.
        import fitz

        with tempfile.TemporaryDirectory() as directory:
            result = app.convert_pgn('[Event "P"]\n\n1. e4 {#diagram Centro} e5 *', output_dir=directory)
            pdf_path = os.path.join(directory, "livro.pdf")
            app.write_pdf_file(pdf_path, result)
            with fitz.open(pdf_path) as document:
                text = " ".join(page.get_text() for page in document)
        self.assertIn("analysis-links", result.blocks[0])  # na tela continuam
        self.assertIn("Centro", text)
        self.assertNotIn("Lichess", text)
        self.assertNotIn("Chess.com", text)

    def test_printing_in_this_process_writes_the_book(self):
        # O processo filho de render_pdf_with_qt roda esta mesma funcao; aqui
        # ela roda no processo do teste, na thread principal.
        import fitz
        import qt_pdf

        with tempfile.TemporaryDirectory() as directory:
            html_path = os.path.join(directory, "livro.html")
            app.write_html_bundle(html_path, app.convert_pgn('[Event "P"]\n\n1. e4 {Centro} e5 *', output_dir=directory))
            pdf_path = os.path.join(directory, "livro.pdf")
            qt_pdf.print_html_to_pdf(html_path, pdf_path)
            with fitz.open(pdf_path) as document:
                text = " ".join(page.get_text() for page in document)
            with self.assertRaisesRegex(RuntimeError, "não conseguiu abrir"):
                qt_pdf.print_html_to_pdf(os.path.join(directory, "outro.html"), pdf_path)
            with self.assertRaisesRegex(RuntimeError, "não terminou a impressão"):
                qt_pdf.print_html_to_pdf(html_path, os.path.join(directory, "sem_pasta", "livro.pdf"))
        self.assertIn("1. e4", text)
        self.assertIn("Centro", text)

    def test_printing_a_missing_page_is_reported(self):
        import qt_pdf

        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(RuntimeError, "PDF com o Qt WebEngine: .*não conseguiu abrir"):
                qt_pdf.render_pdf_with_qt(os.path.join(directory, "nao_existe.html"),
                                          os.path.join(directory, "livro.pdf"))
            self.assertEqual(os.listdir(directory), [])

    def test_missing_page_message_keeps_accents_whatever_the_console_encoding(self):
        # O filho le PYTHONIOENCODING (o Python em UTF-8 ou em cp1252, conforme o Windows):
        # o erro tem que chegar com acento certo nos dois casos.
        import qt_pdf

        for encoding in ("utf-8", "cp1252"):
            with self.subTest(encoding=encoding), tempfile.TemporaryDirectory() as directory, \
                    mock.patch.dict(os.environ, {"PYTHONIOENCODING": encoding}):
                with self.assertRaisesRegex(RuntimeError, "não conseguiu abrir a página"):
                    qt_pdf.render_pdf_with_qt(os.path.join(directory, "nao_existe.html"),
                                              os.path.join(directory, "livro.pdf"))


if __name__ == "__main__":
    unittest.main()
