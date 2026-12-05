# -*- coding: utf-8 -*-
"""Testes golden (F2.2): fixam a saida atual para cada PGN de tests/corpus/.

Fixam o comportamento ANTES dos refactors de F3/F4. Quando uma mudanca
intencional altera a saida, regenere e revise o diff:

    PowerShell:  $env:ATUALIZAR_GOLDEN=1; python -m pytest tests/test_golden.py; Remove-Item Env:ATUALIZAR_GOLDEN
    bash:        ATUALIZAR_GOLDEN=1 python -m pytest tests/test_golden.py

Bugs conhecidos e ainda abertos ficam em KnownBugsTests como expectedFailure.
O golden registra o comportamento atual (errado) desses casos. Quando um bug
for corrigido, o expectedFailure vira falha ("unexpected success"): remova o
marcador e regenere o golden.
"""
import glob
import re
import os
import tempfile
import unittest

from unittest import mock

import figurines
import PGN_para_Livro_PERFEITO8 as app
from models import BookInfo

HERE = os.path.dirname(os.path.abspath(__file__))
CORPUS_DIR = os.path.join(HERE, "corpus")
GOLDEN_DIR = os.path.join(HERE, "golden")
UPDATE = bool(os.environ.get("ATUALIZAR_GOLDEN"))
MERIDA_CASES = {"08_fen_setup", "10_marcadores_diagrama", "19_opera_comentada"}
FULL_PAGE_CASE = "19_opera_comentada"  # pagina inteira (5.1): folha de rosto, sumario e CSS entram aqui


def corpus_names():
    return sorted(os.path.splitext(os.path.basename(p))[0] for p in glob.glob(os.path.join(CORPUS_DIR, "*.pgn")))


def convert_case(name, directory, style="classic"):
    text, encoding_warning = app.read_pgn_file(os.path.join(CORPUS_DIR, name + ".pgn"))
    result = app.convert_pgn(text, output_dir=directory, diagram_style=style, exercise_mode="both")
    return result, encoding_warning


def render_html_golden(result, encoding_warning):
    lines = ["<!-- avisos:"]
    if encoding_warning:
        lines.append("  " + encoding_warning)
    lines.extend("  " + warning for warning in result.warnings)
    lines.append("-->")
    lines.append("\n<hr>\n".join(result.blocks))
    return "\n".join(lines) + "\n"


W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def describe_paragraph(paragraph):
    """Uma linha por paragrafo do DOCX: formatacao visivel e texto."""
    flags = []
    if paragraph.alignment is not None:
        flags.append(f"align={int(paragraph.alignment)}")
    indent = paragraph.paragraph_format.left_indent
    if indent:
        flags.append(f"recuo={indent.inches:.2f}")
    runs = paragraph.runs
    if any(run.italic for run in runs):
        flags.append("italico")
    if any(run.bold for run in runs):
        flags.append("negrito")
    if any(run.underline for run in runs):
        flags.append("sublinhado")
    fonts = sorted({run.font.name for run in runs if run.font.name})
    if fonts:
        flags.append("fonte=" + "+".join(fonts))
    if paragraph._element.findall(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}drawing"):
        flags.append("imagem")
    links = paragraph._element.findall("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}hyperlink")
    if links:
        flags.append(f"links={len(links)}")
    text = paragraph.text.replace("\n", "⏎")
    return f"[{' '.join(flags)}] {text}".rstrip()


def render_docx_golden(result, directory):
    path = os.path.join(directory, "livro.docx")
    app.write_docx_file(path, result)
    lines = []
    for block in app.Document(path).iter_inner_content():
        if hasattr(block, "rows"):  # tabela: o diagrama em fonte, com o texto alternativo
            tbl_pr = block._tbl.tblPr
            alt = [tbl_pr.find(f"{W_NS}{tag}") for tag in ("tblCaption", "tblDescription")]
            lines.append("[tabela] alt=" + " | ".join(e.get(f"{W_NS}val") for e in alt if e is not None))
            lines.extend("  " + describe_paragraph(p) for cell in block._cells for p in cell.paragraphs)
        else:
            lines.append(describe_paragraph(block))
    # O rodape traz data e hora; o formato fica, o instante nao.
    lines = [re.sub(r"Gerado em .*$", "Gerado em <data>", line) for line in lines]
    return "\n".join(lines) + "\n"


class GoldenTests(unittest.TestCase):
    maxDiff = None

    def check(self, golden_name, actual):
        path = os.path.join(GOLDEN_DIR, golden_name)
        if UPDATE:
            os.makedirs(GOLDEN_DIR, exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as file_obj:
                file_obj.write(actual)
            return
        self.assertTrue(os.path.isfile(path), f"golden ausente: {golden_name} (rode com ATUALIZAR_GOLDEN=1)")
        with open(path, encoding="utf-8") as file_obj:
            self.assertEqual(actual, file_obj.read(), f"saida mudou: {golden_name}")

    def test_corpus_is_present(self):
        self.assertGreaterEqual(len(corpus_names()), 20)

    def test_html_classic(self):
        for name in corpus_names():
            with self.subTest(caso=name), tempfile.TemporaryDirectory() as directory:
                result, warning = convert_case(name, directory)
                self.check(name + ".html", render_html_golden(result, warning))

    def test_html_merida(self):
        for name in sorted(MERIDA_CASES):
            with self.subTest(caso=name), tempfile.TemporaryDirectory() as directory:
                result, warning = convert_case(name, directory, style="merida")
                self.check(name + ".merida.html", render_html_golden(result, warning))

    def test_full_page(self):
        # 5.1 (R5-06): um caso do corpus como pagina inteira, com titulo, autor, sumario e CSS.
        # O CSS cita a fonte dos figurinos; a SemFig, quando existe, fica so na maquina (fora do
        # repositorio). O golden usa a que vem no repositorio, para dar o mesmo em qualquer checkout.
        repository_font_only = (figurines.FIGURINE_FONT_FILENAME,)
        with mock.patch.object(figurines, "FIGURINE_FONT_FILENAMES", repository_font_only), \
                tempfile.TemporaryDirectory() as directory:
            result, _warning = convert_case(FULL_PAGE_CASE, directory)
            page = app.gerar_html_final(result.blocks, diagram_style=result.diagram_style, summaries=result.summaries,
                                        info=BookInfo(title="Partidas de Morphy", author="Paul Morphy"),
                                        timestamp=False)
        self.check(FULL_PAGE_CASE + ".pagina.html", page)

    def test_docx_classic(self):
        if not app.HAS_DOCX:
            self.skipTest("python-docx indisponivel")
        for name in corpus_names():
            with self.subTest(caso=name), tempfile.TemporaryDirectory() as directory:
                result, _ = convert_case(name, directory)
                self.check(name + ".docx.txt", render_docx_golden(result, directory))

    def test_docx_merida(self):
        if not app.HAS_DOCX:
            self.skipTest("python-docx indisponivel")
        for name in sorted(MERIDA_CASES):
            with self.subTest(caso=name), tempfile.TemporaryDirectory() as directory:
                result, _ = convert_case(name, directory, style="merida")
                self.check(name + ".merida.docx.txt", render_docx_golden(result, directory))


class KnownBugsTests(unittest.TestCase):
    """Comportamento desejado (docs/engenharia/02-spec.md) que ainda nao existe."""

    def _convert(self, name):
        with tempfile.TemporaryDirectory() as directory:
            result, _ = convert_case(name, directory)
        return result

    def test_b5_text_before_first_game_is_reported(self):  # corrigido em F3
        result = self._convert("13_texto_antes")
        self.assertTrue(any("Texto livre" in warning for warning in result.warnings))

    def test_b10_round_and_ratings_are_shown(self):  # corrigido em F6
        block = self._convert("14_tags_extras").blocks[0]
        self.assertIn("2400", block)  # Elo
        self.assertIn("Corpus", block)  # anotador
        self.assertIn("Abertura do Peao do Rei", block)

    def test_b11_fen_without_setup_draws_initial_diagram(self):  # corrigido em F6
        block = self._convert("09_fen_sem_setup").blocks[0]
        self.assertIn("<img", block)


if __name__ == "__main__":
    unittest.main()
