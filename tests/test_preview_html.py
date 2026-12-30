# -*- coding: utf-8 -*-
"""preview_html (Interface Grafica 2.1): texto da previa e do editor, sem Qt."""
import base64
import os
import tempfile
import unittest
from dataclasses import dataclass
from unittest import mock

import preview_html as ph


@dataclass
class Asset:
    svg_path: str = ""
    png_path: str = ""
    web_path: str = ""


class CssTests(unittest.TestCase):
    def test_extract(self):
        self.assertEqual(ph.extract_css("<html><style media=x>\n a{} \n</style></html>"), "a{}")
        self.assertEqual(ph.extract_css("<p>sem estilo</p>"), "")

    def test_merge_troca_so_o_primeiro_bloco(self):
        html = "<head><STYLE>velho</STYLE></head><style>outro</style>"
        self.assertEqual(ph.merge_css(html, "novo\\1"), "<head><style>novo\\1</style></head><style>outro</style>")

    def test_merge_sem_style_vai_antes_do_fim_do_head(self):
        self.assertEqual(ph.merge_css("<head><title>t</title></HEAD><body/>", "a{}"),
                         "<head><title>t</title><style>a{}</style></head><body/>")

    def test_merge_sem_head_vai_no_inicio(self):
        self.assertEqual(ph.merge_css("<p>x</p>", None), "<style></style><p>x</p>")


class FormatTests(unittest.TestCase):
    def test_vazio_fica_igual(self):
        self.assertEqual(ph.format_for_editor("  \n "), "  \n ")

    def test_linha_em_branco_entre_tags_e_brancos_seguidos_viram_um(self):
        self.assertEqual(ph.format_for_editor("<p>a</p>\n<p>b</p>\n\n\n<p>c</p>"),
                         "<p>a</p>\n\n<p>b</p>\n\n<p>c</p>")

    def test_dentro_do_style_nao_separa(self):
        text = "<style>\n<a>\n<b>\n</style>\n<p>x</p>"
        self.assertEqual(ph.format_for_editor(text), "<style>\n<a>\n<b>\n</style>\n\n<p>x</p>")

    def test_style_numa_linha_so_nao_prende(self):
        self.assertEqual(ph.format_for_editor("<style>a{}</style>\n<p>x</p>"), "<style>a{}</style>\n\n<p>x</p>")

    def test_texto_sem_tag_nao_separa(self):
        self.assertEqual(ph.format_for_editor("<p>a</p>\ntexto\n<p>b</p>"), "<p>a</p>\ntexto\n<p>b</p>")


class SizeTests(unittest.TestCase):
    def test_limites(self):
        self.assertFalse(ph.is_large("x" * ph.LARGE_CHARS, ph.LARGE_LINES))
        self.assertTrue(ph.is_large("x" * (ph.LARGE_CHARS + 1), 1))
        self.assertTrue(ph.is_large("x", ph.LARGE_LINES + 1))


class HelperStyleTests(unittest.TestCase):
    def test_modos(self):
        normal = ph.inject_helper_style("<head></head>")
        self.assertIn('[data-source-selected="1"]', normal)
        self.assertNotIn("max-width", normal)
        self.assertIn("min-height:1123px", ph.inject_helper_style("<head></head>", "a4"))
        self.assertIn("max-width:620px", ph.inject_helper_style("<head></head>", "ereader"))
        self.assertTrue(ph.inject_helper_style("<head></HEAD>", "a4").endswith("</style></head>"))

    def test_folha_a4_mostra_as_colunas_dos_modelos_de_editora(self):
        book = "<head><style>:root{--book-columns: 2;}</style></head>"
        self.assertIn("columns:var(--book-columns)", ph.inject_helper_style(book, "a4"))
        self.assertNotIn("columns:var", ph.inject_helper_style(book, "normal"))
        self.assertNotIn("columns:var", ph.inject_helper_style("<head></head>", "a4"))

    def test_nao_repete_e_sem_head_vai_no_inicio(self):
        once = ph.inject_helper_style("<p>x</p>")
        self.assertTrue(once.startswith(f'<style id="{ph.HELPER_STYLE_ID}">'))
        self.assertEqual(ph.inject_helper_style(once, "a4"), once)


class MarkerTests(unittest.TestCase):
    def test_numera_linhas_e_pula_tags_de_estrutura(self):
        marked = ph.inject_source_line_markers('<html><body>\n<p class="x">a <b>b</b></p>\n<STYLE>\n<div/>')
        lines = marked.split("\n")
        self.assertEqual(lines[0], "<html><body>")
        self.assertEqual(lines[1], '<p data-source-line="2" class="x">a <b data-source-line="2">b</b></p>')
        self.assertEqual(lines[2], "<STYLE>")
        self.assertEqual(lines[3], '<div data-source-line="4"/>')

    def test_ancora(self):
        text = "<p>a</p>\n<section id='game-2'>\n<section id=\"game-10\">"
        self.assertEqual(ph.find_line_for_anchor(text, "game-2"), 2)
        self.assertEqual(ph.find_line_for_anchor(text, "game-10"), 3)
        self.assertIsNone(ph.find_line_for_anchor(text, "game-1"))
        self.assertIsNone(ph.find_line_for_anchor(text, ""))


class UrlTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def write(self, name, data=b"abc"):
        path = os.path.join(self.folder.name, name)
        with open(path, "wb") as file_obj:
            file_obj.write(data)
        return path

    def test_fonte_existente_vira_data_e_o_format_antigo_some(self):
        self.write("F.ttf")
        css = "src: url('Fonts/F.ttf') format('truetype');"
        out = ph.rewrite_font_urls(css, self.folder.name, lambda name: "font/ttf")
        self.assertEqual(out, "src: url('data:font/ttf;base64,"
                         + base64.b64encode(b"abc").decode() + "') format(\"truetype\");")

    def test_fonte_ausente_vira_file_e_otf_e_opentype(self):
        out = ph.rewrite_font_urls("url(Fonts/G.otf)", self.folder.name, lambda name: "font/otf")
        self.assertTrue(out.startswith('url("file:'))
        self.assertTrue(out.endswith('G.otf") format("opentype")'))

    def test_fonte_ilegivel_cai_no_file(self):
        self.write("H.ttf")
        with mock.patch("builtins.open", side_effect=OSError("bloqueado")):
            out = ph.rewrite_font_urls("url(Fonts/H.ttf)", self.folder.name, lambda name: "x")
        self.assertTrue(out.startswith('url("file:'))
        self.assertIn("H.ttf", out)

    def test_diagrama_ilegivel_fica_como_esta(self):
        svg = self.write("d3.svg", b"<svg/>")
        html = '<img src="Diagrams/d3.svg">'
        with mock.patch("builtins.open", side_effect=OSError("bloqueado")):
            self.assertEqual(ph.rewrite_diagram_urls(html, [Asset(svg_path=svg)]), html)

    def test_diagramas(self):
        svg = self.write("d1.svg", b"<svg/>")
        png = self.write("d1.png", b"PNG")
        asset = Asset(svg_path=svg, png_path=png, web_path="sub\\d1.svg")
        html = '<img src="Diagrams/d1.svg"><img src=\'Diagrams/x/d1.png\'><img src="Diagrams/nao.svg">'
        out = ph.rewrite_diagram_urls(html, [asset])
        self.assertIn('src="data:image/svg+xml;base64,' + base64.b64encode(b"<svg/>").decode() + '"', out)
        self.assertIn("src='data:image/png;base64," + base64.b64encode(b"PNG").decode() + "'", out)
        self.assertIn('src="Diagrams/nao.svg"', out)

    def test_sem_diagramas_nada_muda(self):
        html = '<img src="Diagrams/a.svg">'
        self.assertEqual(ph.rewrite_diagram_urls(html, []), html)
        self.assertEqual(ph.rewrite_diagram_urls(html, [Asset(svg_path=os.path.join(self.folder.name, "nao.svg"))]),
                         html)

    def test_web_path_aponta_para_o_svg(self):
        svg = self.write("d2.svg", b"<svg/>")
        paths = ph._asset_paths([Asset(svg_path=svg, web_path="pasta\\d2.svg")])
        self.assertEqual(paths["pasta/d2.svg"], svg)
        self.assertEqual(paths["Diagrams/d2.svg"], svg)
        self.assertNotIn("pasta/d2.svg", ph._asset_paths([Asset(svg_path="", web_path="pasta\\d2.svg")]))


def book(parts):
    return "<html><head></head><body>" + "<hr>".join(parts) + "</body></html>"


class SplitAndPartialTests(unittest.TestCase):
    def test_split(self):
        self.assertIsNone(ph.split_body("<p>sem body</p>"))
        split = ph.split_body("<html><body class=a>A<HR>B<hr/>C</body></html>")
        self.assertEqual(split["parts"], ["A", "B", "C"])
        self.assertEqual(split["separators"], ["<HR>", "<hr/>"])
        self.assertEqual(split["part_starts"], [0, 5, 11])
        self.assertEqual(split["prefix"], "<html><body class=a>")
        self.assertEqual(split["suffix"], "</body></html>")
        self.assertEqual(split["body_start"], len("<html><body class=a>"))

    def test_part_at(self):
        self.assertEqual(ph._part_at([0, 5, 11], 0), 0)
        self.assertEqual(ph._part_at([0, 5, 11], 4), 0)
        self.assertEqual(ph._part_at([0, 5, 11], 5), 1)
        self.assertEqual(ph._part_at([0, 5, 11], 99), 2)

    def test_faixa_parcial_cresce_para_o_lado_mais_proximo_do_alvo(self):
        original = ph.split_body(book(["a" * 10, "b" * 3000, "c" * 10, "d" * 3000, "e" * 10]))
        self.assertEqual(ph._partial_range(original, 2, target_chars=6000), (1, 3))
        self.assertEqual(ph._partial_range(original, 0, target_chars=5), (0, 0))
        self.assertEqual(ph._partial_range(original, 4, target_chars=20), (3, 4))
        self.assertEqual(ph._partial_range(original, 0, target_chars=10 ** 6), (0, 4))

    def test_completo_quando_pequeno_ou_forcado(self):
        html = book(["<p>A</p>", "<p>B</p>"])
        text, kind = ph.build_viewer_html(html, large=False)
        self.assertEqual(kind, "completo")
        self.assertIn('<p data-source-line="1">A</p>', text)
        self.assertEqual(ph.build_viewer_html(html, large=True, force_full=True)[1], "completo")

    def test_parcial_mostra_so_a_vizinhanca_do_cursor(self):
        parts = [f"<p>{chr(65 + i)}{'x' * 4000}</p>" for i in range(6)]
        html = book(parts)
        cursor = html.index("<p>D")
        text, kind = ph.build_viewer_html(html, large=True, cursor=cursor)
        self.assertEqual(kind, "parcial")
        self.assertIn(">D", text)
        self.assertNotIn(">A", text)
        self.assertNotIn(">F", text)
        self.assertTrue(text.startswith("<html><head>"))
        self.assertTrue(text.endswith("</body></html>"))

    def test_sem_body_e_completo(self):
        self.assertEqual(ph.build_viewer_html("<p>a</p>", large=True)[1], "completo")



class MutationEdgeTests(unittest.TestCase):
    """Casos de borda que os mutantes do 2.1 mostraram sem teste."""

    def test_so_o_primeiro_fim_de_head(self):
        html = "<head></head><head></head>"
        self.assertEqual(ph.merge_css(html, "a"), "<head><style>a</style></head><head></head>")
        self.assertEqual(ph.inject_helper_style(html).count(ph.HELPER_STYLE_ID), 1)

    def test_brancos_no_inicio_somem_e_um_branco_entre_textos_fica(self):
        self.assertEqual(ph.format_for_editor("\n\n<p>a</p>"), "<p>a</p>")
        self.assertEqual(ph.format_for_editor("a\n\nb"), "a\n\nb")

    def test_diagrama_so_com_png_e_web_path_sem_svg(self):
        with tempfile.TemporaryDirectory() as folder:
            png = os.path.join(folder, "p.png")
            with open(png, "wb") as file_obj:
                file_obj.write(b"PNG")
            paths = ph._asset_paths([Asset(svg_path="", png_path=png, web_path="w/p.svg")])
            self.assertEqual(set(paths), {"Diagrams/p.png", "p.png"})
            missing = os.path.join(folder, "nao.svg")
            self.assertEqual(ph._asset_paths([Asset(svg_path=missing, web_path="w/nao.svg")]), {})

    def test_parte_antes_do_primeiro_inicio(self):
        self.assertEqual(ph._part_at([3, 5], 0), 0)

    def test_alvo_exato_para_e_ultima_parte_cresce_para_a_esquerda(self):
        original = ph.split_body(book(["a" * 10, "b" * 10]))
        self.assertEqual(ph._partial_range(original, 0, target_chars=10), (0, 0))
        self.assertEqual(ph._partial_range(original, 1, target_chars=100), (0, 1))

    def test_tamanho_da_direita_e_a_parte_seguinte(self):
        original = ph.split_body(book(["a" * 100, "b" * 10, "c" * 50]))
        self.assertEqual(ph._partial_range(original, 1, target_chars=64), (1, 2))

    def test_padrao_e_documento_pequeno(self):
        self.assertEqual(ph.build_viewer_html(book(["<p>A</p>"]))[1], "completo")

    def test_parcial_mantem_a_ordem_e_os_separadores(self):
        html = book(["<p>A" + "x" * 4000 + "</p>", "<p>B</p>", "<p>C" + "x" * 4000 + "</p>", "<p>D" + "x" * 9000 + "</p>"])
        text, kind = ph.build_viewer_html(html, large=True, cursor=html.index("<p>B"))
        self.assertEqual(kind, "parcial")
        self.assertLess(text.index(">A"), text.index(">B"))
        self.assertLess(text.index(">B"), text.index(">C"))
        self.assertNotIn(">D", text)
        self.assertEqual(text.count("<hr"), 2)


if __name__ == "__main__":
    unittest.main()
