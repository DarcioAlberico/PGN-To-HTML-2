# -*- coding: utf-8 -*-
"""G5 5.3 (UI-RF-20; B01, B02, B13): folha de rosto, titulos de verdade e EPUB acessivel."""
import os
import re
import tempfile
import unittest
import zipfile

import PGN_para_Livro_PERFEITO8 as app
from models import BookInfo

THREE_GAMES = (
    '[Event "Paris"]\n[White "Morphy, Paul"]\n[Black "Duke Karl"]\n[ECO "C41"]\n\n1. e4 e5 2. Nf3 d6 1-0\n\n'
    '[Event "Londres"]\n[White "Ana"]\n[Black "Bia"]\n\n1. e4 e5 2. Qh5 {#exercise Como seguir?} 2... Nc6 *\n\n'
    '[Event "Rio"]\n[White "Caio"]\n[Black "Dora"]\n\n1. c4 e5 1/2-1/2\n'
)
INFO = BookInfo(title="Partidas <comentadas>", author="Ana Souza", subtitle="Trinta lições", publisher="Editora Xeque")


def convert(pgn=THREE_GAMES, **options):
    with tempfile.TemporaryDirectory() as directory:
        return app.convert_pgn(pgn, output_dir=directory, **options)


def page(info=INFO, **options):
    result = convert(**options)
    return app.gerar_html_final(result.blocks, summaries=result.summaries, info=info, timestamp=False)


def headings(html_text):
    return [(int(level), re.sub(r"<[^>]+>", "", text)) for level, text in
            re.findall(r"<h([1-6])\b[^>]*>(.*?)</h\1>", html_text, re.S)]


class TitlePageHtmlTests(unittest.TestCase):
    def test_title_page_has_title_subtitle_author_count_and_publisher(self):
        html_text = page()
        title_page = re.search(r'<header class="book-title">(.*?)</header>', html_text, re.S).group(1)
        self.assertIn("<h1>Partidas &lt;comentadas&gt;</h1>", title_page)
        self.assertIn('<p class="book-subtitle">Trinta lições</p>', title_page)
        self.assertIn('<p class="book-author">Ana Souza</p>', title_page)
        self.assertIn('<p class="book-meta">3 partidas</p>', title_page)
        self.assertIn('<p class="book-publisher">Editora Xeque</p>', title_page)
        self.assertLess(html_text.index('class="book-title"'), html_text.index('class="toc"'))

    def test_empty_lines_are_left_out_and_one_game_is_singular(self):
        html_text = page(BookInfo(title="Só uma"), pgn='[Event "E"]\n\n1. e4 *\n')
        title_page = re.search(r'<header class="book-title">(.*?)</header>', html_text, re.S).group(1)
        self.assertNotIn("book-author", title_page)
        self.assertNotIn("book-subtitle", title_page)
        self.assertIn('<p class="book-meta">1 partida</p>', title_page)

    def test_every_game_is_an_h2_title(self):
        html_text = page()
        titles = re.findall(r'<h2 class="game-title">(.*?)</h2>', html_text)
        self.assertEqual(len(titles), 3)
        self.assertEqual(titles[0], "(1) Morphy, Paul – Duke Karl [C41]")
        self.assertIn('<header class="headers game-header">', html_text)
        self.assertIn('<p class="info">Paris', html_text)

    def test_heading_levels_never_skip(self):
        levels = [level for level, _text in headings(page(exercise_mode="both"))]
        self.assertEqual(levels[0], 1)
        for before, after in zip(levels, levels[1:], strict=False):
            self.assertLessEqual(after, before + 1, levels)

    def test_exercises_are_h3_under_their_game(self):
        html_text = page(exercise_mode="both")
        self.assertIn("<h3>Exercício 1</h3>", html_text)
        self.assertNotIn("<h2>Exercício", html_text)

    def test_table_of_contents_is_a_named_navigation(self):
        html_text = page()
        self.assertIn('<nav class="toc" aria-labelledby="toc-title"><h2 id="toc-title">Sumário</h2>', html_text)

    def test_old_css_keeps_the_game_header_look(self):
        # CSS salvo pelo usuario antes do G5 nao conhece h2.game-title: a regra de robustez neutraliza o h2.
        import html_export

        css = html_export.ensure_layout_css(".headers { font-size: 1.3em; }")
        self.assertRegex(css, r"h2\.game-title\s*\{[^}]*font:\s*inherit[^}]*margin:\s*0")
        self.assertRegex(css, r"\.headers p\.info\s*\{[^}]*margin-bottom:\s*0")


@unittest.skipUnless(app.HAS_EPUB, "ebooklib indisponivel")
class TitlePageEpubTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "livro.epub")
        app.write_epub_file(self.path, convert(), info=INFO, timestamp=False)
        self.archive = zipfile.ZipFile(self.path)
        self.addCleanup(self.archive.close)

    def read(self, suffix):
        return self.archive.read(next(n for n in self.archive.namelist() if n.endswith(suffix))).decode("utf-8")

    def test_language_is_pt_br_in_the_package_and_chapters(self):
        self.assertIn("<dc:language>pt-BR</dc:language>", self.read("content.opf"))
        self.assertRegex(self.read("p1.xhtml"), r'lang="pt-BR"')

    def test_accessibility_metadata(self):
        opf = self.read("content.opf")
        for prop, value in (("schema:accessMode", "textual"), ("schema:accessMode", "visual"),
                            ("schema:accessibilityFeature", "alternativeText"),
                            ("schema:accessibilityFeature", "tableOfContents"),
                            ("schema:accessibilityFeature", "readingOrder"),
                            ("schema:accessibilityHazard", "none")):
            with self.subTest(prop=prop, value=value):
                self.assertRegex(opf, rf'<meta property="{prop}">{value}</meta>')
        self.assertIn('property="schema:accessibilitySummary"', opf)

    def test_title_page_opens_the_book_and_each_chapter_starts_with_an_h2(self):
        opf = self.read("content.opf")
        spine = re.findall(r'<itemref idref="([^"]+)"', opf)
        self.assertEqual(spine[0], "folha-de-rosto")
        title_page = self.read("folha-de-rosto.xhtml")
        self.assertIn("<h1>Partidas &lt;comentadas&gt;</h1>", title_page)
        for index in (1, 2, 3):
            body = re.search(r"<body[^>]*>(.*)</body>", self.read(f"p{index}.xhtml"), re.S).group(1)
            self.assertTrue(body.lstrip().startswith(('<section id="game-', "<section")), body[:80])
            self.assertIn('<h2 class="game-title">', body)


@unittest.skipUnless(app.HAS_DOCX, "python-docx indisponivel")
class TitlePageDocxTests(unittest.TestCase):
    def test_docx_starts_with_the_title_page(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "livro.docx")
            app.write_docx_file(path, convert(), info=INFO)
            paragraphs = [p for p in app.Document(path).paragraphs if p.text.strip()]
        texts = [p.text for p in paragraphs]
        self.assertEqual(texts[:5], ["Partidas <comentadas>", "Trinta lições", "Ana Souza", "3 partidas",
                                     "Editora Xeque"])
        self.assertTrue(paragraphs[0].runs[0].bold)
        self.assertEqual(texts[5], "Sumário")


if __name__ == "__main__":
    unittest.main()
