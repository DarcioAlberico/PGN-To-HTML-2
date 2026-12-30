# -*- coding: utf-8 -*-
"""Portao do G5: EPUB valido no epubcheck (W3C).

O epubcheck 5.4.0 achou tres erros nos EPUB do corpus: a "Posicao em texto" (<details>) vinha
depois da legenda dentro da <figure> (a legenda tem de ser o primeiro ou o ultimo filho), os ids
do manifesto tinham "/" (nao sao nomes XML) e a capa ficava fora da leitura (linear="no") sem
link para ela. Os testes rapidos conferem cada ponto sem o epubcheck; o lento roda o epubcheck
de verdade quando PGN_EPUBCHECK aponta para o epubcheck.jar."""
import os
import re
import subprocess
import tempfile
import unittest
import zipfile

import PGN_para_Livro_PERFEITO8 as app
import chess_diagrams
import converter
import epub_export
import html_export
from models import BookInfo

ENDING = "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"
FEN_GAME = f'[Event "E"]\n[SetUp "1"]\n[FEN "{ENDING}"]\n\n1. Kd2 *'
CORPUS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corpus")
NCNAME = re.compile(r"^[A-Za-z_][\w.-]*$")


def corpus_text():
    return "".join(converter.read_pgn_file(os.path.join(CORPUS, name))[0] + "\n\n"
                   for name in sorted(os.listdir(CORPUS)) if name.endswith(".pgn"))


class FiguraTests(unittest.TestCase):
    def html(self, style):
        with tempfile.TemporaryDirectory() as directory:
            return chess_diagrams.render_diagram_html(ENDING, output_dir=directory, style=style,
                                                      caption="Brancas jogam", move="1. Kd2")["html"]

    def test_legenda_e_o_ultimo_filho_da_figura(self):
        for style in ("classic", "merida"):
            figure = re.search(r"<figure[^>]*>.*?</figure>", self.html(style), re.S).group(0)
            self.assertTrue(figure.endswith("</figcaption></figure>"), style)
            self.assertNotIn("<details", figure, style)

    def test_posicao_em_texto_logo_depois_da_figura(self):
        for style in ("classic", "merida"):
            self.assertRegex(self.html(style), r'</figure><details class="diagram-text"><summary>Posição em texto'
                                               r"</summary><p>Brancas: rei e1; peão e2\. Pretas: rei e5\.</p></details>$")


class EpubTests(unittest.TestCase):
    def write(self, directory, with_cover=False):
        result = converter.convert_pgn(FEN_GAME, output_dir=directory)
        cover = None
        if with_cover:
            import cover as cover_module
            from cover_raster import build_book_cover

            settings = cover_module.CoverSettings.from_dict({"template_id": cover_module.list_templates()[0].id})
            cover = build_book_cover(settings, BookInfo(title="Livro", author="Autora"))
        path = os.path.join(directory, "livro.epub")
        epub_export.write_epub_file(path, result, css_text=html_export.load_css_preset("classic"),
                                    info=BookInfo(title="Livro", author="Autora", cover=cover), timestamp=False)
        with zipfile.ZipFile(path) as archive:
            return archive.read("EPUB/content.opf").decode("utf-8")

    def test_ids_do_manifesto_sao_nomes_xml(self):
        with tempfile.TemporaryDirectory() as directory:
            opf = self.write(directory)
        ids = re.findall(r'<item [^>]*\bid="([^"]+)"', opf)
        self.assertTrue(any("diagram" in item for item in ids), ids)
        self.assertEqual([item for item in ids if not NCNAME.match(item)], [])

    @unittest.skipUnless(app.HAS_EPUB, "ebooklib indisponivel")
    def test_capa_entra_na_leitura(self):
        try:
            import cover_raster  # noqa: F401  (PySide6 para desenhar a capa)
        except ImportError:
            self.skipTest("PySide6 indisponivel")
        with tempfile.TemporaryDirectory() as directory:
            opf = self.write(directory, with_cover=True)
        cover = re.search(r'<itemref [^>]*idref="cover"[^>]*>', opf).group(0)
        self.assertNotIn('linear="no"', cover)


@unittest.skipUnless(os.environ.get("PGN_EPUBCHECK"), "defina PGN_EPUBCHECK=<caminho do epubcheck.jar>")
class EpubcheckTests(unittest.TestCase):
    """Corpus inteiro em nove combinacoes: diagramas imagem e nas tres fontes, exercicios,
    Noturno com "Adaptar ao modo escuro do leitor", com capa. Zero erros e zero advertencias."""

    CASES = (("classic", "classic", False, "book", False), ("merida", "classic", False, "book", False),
             ("merida", "night", True, "both", False), ("classic", "modern", True, "exercises", False),
             ("merida", "magazine", False, "book", True),
             # As outras fontes de diagrama, cada uma com o proprio arquivo embutido.
             ("font:chesstepoztlan.ttf", "classic", False, "book", False),
             ("font:chessjiutepec.ttf", "modern", False, "book", False),
             # Modelos de editora: cabecalho e numero de pagina em @page.
             ("classic", "publisher-solis", True, "both", False), ("merida", "publisher-gambit", False, "book", False))

    def test_corpus_sem_erros(self):
        text = corpus_text()
        for style, preset, adapt, mode, with_cover in self.CASES:
            with self.subTest(estilo=style, tema=preset, capa=with_cover), tempfile.TemporaryDirectory() as directory:
                result = converter.convert_pgn(text, output_dir=directory, diagram_style=style, exercise_mode=mode)
                css = html_export.load_css_preset(preset, diagram_style=result.diagram_style, dark_adapt=adapt)
                cover = None
                if with_cover:
                    import cover as cover_module
                    from cover_raster import build_book_cover

                    settings = cover_module.CoverSettings.from_dict({"template_id": cover_module.list_templates()[0].id})
                    cover = build_book_cover(settings, BookInfo(title="Livro", author="Autora"))
                path = os.path.join(directory, "livro.epub")
                epub_export.write_epub_file(path, result, css_text=css, timestamp=False,
                                            info=BookInfo(title="Livro", author="Autora", subtitle="Corpus", cover=cover))
                done = subprocess.run(["java", "-jar", os.environ["PGN_EPUBCHECK"], path, "--locale", "en"],
                                      capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
                report = done.stdout + done.stderr
                self.assertIn("No errors or warnings detected", report, report[-3000:])
                font = chess_diagrams.get_diagram_font_filename(result.diagram_style)
                if font:
                    with zipfile.ZipFile(path) as package:
                        self.assertTrue([n for n in package.namelist() if n.endswith("/" + font)], font)


if __name__ == "__main__":
    unittest.main()
