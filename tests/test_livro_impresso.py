# -*- coding: utf-8 -*-
"""O que muda no papel: solucoes no fim do livro, quebras de pagina e capas em vetor."""
import os
import re
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import converter
import cover
import exercise_solutions
import html_export
import pdf_export
import qt_pdf
from models import BookInfo

try:
    import cover_raster
except ImportError:
    cover_raster = None

GAME = '[Event "E{0}"]\n[White "Tal"]\n[Black "Botvinnik"]\n[ECO "C41"]\n[Result "1-0"]\n\n' \
       '1. e4 e5 2. Qh5 {{#exercise Como defender?}} 2... {1} 3. Bc4 Nf6 4. Qxf7# 1-0\n'
BOOK = GAME.format(1, "Nc6") + "\n" + GAME.format(2, "d6")
UNSOLVED = '[Event "E"]\n\n1. e4 e5 2. Qh5 {#exercise} *'


def convert(text, folder, mode="both"):
    return converter.convert_pgn(text, output_dir=folder, exercise_mode=mode)


class SolucoesTests(unittest.TestCase):
    def html(self, text=BOOK, mode="both", **info):
        with tempfile.TemporaryDirectory() as folder:
            result = convert(text, folder, mode)
        return html_export.gerar_html_final(result.blocks, summaries=result.summaries, info=BookInfo(**info), timestamp=False)

    def test_cada_exercicio_leva_a_sua_solucao(self):
        document = self.html()
        numbers = re.findall(r'href="#solucao-(\d+)">Solução \1</a>, no fim do livro', document)
        self.assertEqual(numbers, ["1", "2"])
        items = re.findall(r'<li id="solucao-(\d+)"><a href="#(exercise-\d+-\d+)">\1</a>\. (.*?)</li>', document)
        self.assertEqual([(number, anchor) for number, anchor, _text in items],
                         [("1", "exercise-1-1"), ("2", "exercise-2-1")])
        self.assertIn("d6", items[1][2])
        for _number, anchor, _text in items:
            self.assertEqual(document.count(f'id="{anchor}"'), 1)

    def test_so_aparece_no_papel(self):
        document = self.html()
        self.assertIn("@media screen { .print-only { display: none; } }", document)
        self.assertIn("@media print { .exercise-solution { display: none; } }", document)
        self.assertIn('<details class="exercise-solution"><summary>Solução</summary>', document)  # na tela, como antes
        self.assertIn(f'print-only"><a href="#{exercise_solutions.SECTION_ID}">', document)  # sumario

    def test_solucoes_antes_dos_indices(self):
        document = self.html(index="both")
        self.assertLess(document.index('id="solucoes"'), document.index('id="index-players"'))

    def test_sem_exercicio_ou_sem_solucao_nao_ha_lista(self):
        self.assertNotIn("print-only", self.html(mode="book"))
        self.assertNotIn("print-only", self.html(UNSOLVED))

    @unittest.skipUnless(qt_pdf.available(), "Qt WebEngine indisponivel")
    def test_pdf_de_verdade_mostra_a_solucao(self):
        from pypdf import PdfReader

        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.pdf")
            pdf_export.write_pdf_file(path, convert(BOOK, folder, "exercises"), timestamp=False)
            with PdfReader(path) as reader:
                texts = [" ".join(page.extract_text().split()) for page in reader.pages]
        self.assertIn(exercise_solutions.TITLE, texts[-1])
        self.assertRegex(texts[-1], r"2\s*\. d6")
        self.assertIn("Solução 1, no fim do livro.", " ".join(texts[:-1]))


class QuebrasTests(unittest.TestCase):
    def test_cabecalho_nao_se_separa_da_partida(self):
        print_rules = html_export.LAYOUT_GUARD_CSS.split("@media print {")[1]
        self.assertIn(".headers { break-inside: avoid; break-after: avoid; }", print_rules)


class CapaEmVetorTests(unittest.TestCase):
    TEXT = cover.CoverText("Finais", "Ana Souza")
    LAYOUTS = ("cavalo", "faixa-central", "tabuleiro-fundo", "torre-faixa", "passeio-cavalo")

    def svg(self, layout, **values):
        template = next(t for t in cover.list_templates() if t.layout.id == layout)
        return cover.render_cover_svg(cover.CoverSettings(template_id=template.id, **values), self.TEXT)

    def test_sem_grupo_translucido_no_fundo_liso(self):
        for layout in self.LAYOUTS:
            self.assertNotRegex(self.svg(layout), r'<g[^>]* opacity="', layout)

    def test_com_textura_a_transparencia_fica(self):
        self.assertRegex(self.svg("cavalo", texture="losangos"), r'<g[^>]* opacity="0.95"')

    @unittest.skipIf(cover_raster is None, "PySide6 indisponivel")
    def test_pdf_sem_imagem(self):
        import io

        from pypdf import PdfReader

        for layout in self.LAYOUTS:
            page = PdfReader(io.BytesIO(cover_raster.svg_to_pdf_bytes(self.svg(layout)))).pages[0]
            self.assertEqual(len(page.images), 0, layout)


if __name__ == "__main__":
    unittest.main()
