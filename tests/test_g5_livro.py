# -*- coding: utf-8 -*-
"""Livro gerado, parte do MVP da Interface Grafica (G5: 5.2, 5.4, 5.5, 5.6).

5.2 sumario igual ao cabecalho; 5.4 leitura em qualquer tela e tamanho de
texto; 5.5 foco e links externos; 5.6 texto alternativo dos diagramas.
"""
import os
import re
import tempfile
import unittest

import chess_diagrams
import html_export
from game_html import side_to_move_caption
from models import GameSummary

import PGN_para_Livro_PERFEITO8 as app

MATE_FEN = "1n1Rkb1r/p4ppp/4q3/4p1B1/4P3/1Q6/PPP2PPP/2K5 b k - 1 17"
STALEMATE_FEN = "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"
CHECK_FEN = "rnbqkbnr/ppppp1pp/5p2/7Q/4P3/8/PPPP1PPP/RNB1KBNR b KQkq - 1 2"
START_FEN = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"


class SumarioTests(unittest.TestCase):
    """5.2 (B03): sumario e cabecalho com o mesmo separador e a mesma data."""

    def summary(self, **kw):
        base = dict(index=1, white="Morphy, Paul", black="Duke Karl", event="Paris",
                    site="Paris FRA", date="1858.??.??", eco="C41", result="1-0", anchor="game-1")
        base.update(kw)
        return GameSummary(**base)

    def test_meia_risca_entre_jogadores(self):
        self.assertEqual(self.summary().title, "Morphy, Paul – Duke Karl [C41]")

    def test_data_legivel_no_sumario(self):
        toc = html_export.build_toc_html([self.summary()])
        self.assertIn("1858", toc)
        self.assertNotIn("?", toc)
        toc = html_export.build_toc_html([self.summary(date="2026.03.23")])
        self.assertIn("23/03/2026", toc)


    def test_docx_usa_o_mesmo_sumario(self):
        import docx_export
        from docx import Document
        document = Document()
        docx_export._write_table_of_contents(document, [self.summary()])
        lines = [p.text for p in document.paragraphs if p.text]
        self.assertIn("1. Morphy, Paul – Duke Karl [C41] | Paris • Paris FRA • 1858 • 1-0", lines)


class CssLeituraTests(unittest.TestCase):
    """5.4 (B04, B10, B11)."""

    def css(self, preset="classic", style="classic"):
        return html_export.finalize_css(html_export.load_css_preset(preset, diagram_style=style), style)

    def test_tamanhos_relativos_ao_leitor(self):
        for preset in ("classic", "contrast", "ereader", "magazine", "minimal", "print-a4", "green-board", "manuscript"):
            with self.subTest(preset=preset):
                css = self.css(preset)
                self.assertNotRegex(css, r"body\s*\{[^}]*font-size:\s*\d+px")
                self.assertNotRegex(css, r"\.analysis-links a\s*\{[^}]*font-size:\s*\d+px")
        import css_vars

        self.assertIn("font-size: 112.5%", css_vars.resolve(self.css()))  # desde a 5.8, via --book-size

    def test_tela_estreita_sem_justificar(self):
        css = self.css()
        narrow = re.search(r"@media screen and \(max-width: 600px\) \{(.*?)\n\}", css, re.S)
        self.assertIsNotNone(narrow)
        self.assertIn("text-align: left", narrow.group(1))
        self.assertIn("hyphens: auto", css)

    def test_tabuleiro_merida_nao_quebra_linha(self):
        css = self.css(style="merida")
        guard = css.index(html_export.LAYOUT_GUARD_MARKER)
        rule = css.index(".chess-merida-diagram { white-space: pre;", guard)
        self.assertGreater(rule, css.index("pre { white-space: pre-wrap", guard))


class FocoELinksTests(unittest.TestCase):
    """5.5 (B05, B06)."""

    def test_foco_visivel_e_texto_so_para_leitor(self):
        css = html_export.finalize_css(html_export.load_css_preset("classic"), "classic")
        self.assertIn(":focus-visible", css)
        self.assertIn(".sr-only", css)

    def test_css_salvo_com_o_guarda_antigo_recebe_o_novo(self):
        old = "body { color: red; }\n\n/* pgn-to-html: robustez de layout */\npre { white-space: pre-wrap; }\n"
        css = html_export.ensure_layout_css(old)
        self.assertTrue(css.startswith(old.rstrip()))
        self.assertIn(".sr-only", css)
        self.assertEqual(html_export.ensure_layout_css(css), css)

    def test_links_de_analise(self):
        links = app._generate_analysis_links(START_FEN)
        self.assertEqual(links.count('rel="noopener noreferrer"'), 2)
        # So o nome do site no botao; a explicacao no nome acessivel e na dica, sem depender do CSS
        # (com <span class="sr-only">, um leitor de e-book sem a regra mostrava o texto inteiro).
        import re

        self.assertEqual(re.findall(r">([^<]+)</a>", links), ["Lichess", "Chess.com"])
        self.assertNotIn("sr-only", links)
        self.assertIn('aria-label="Lichess: analisar esta posição (abre em nova aba)"', links)
        self.assertIn('title="Chess.com: analisar esta posição (abre em nova aba)"', links)

    def test_botoes_lado_a_lado_mesmo_com_css_antigo(self):
        css = html_export.ensure_layout_css("/* pgn-to-html: robustez de layout v6 */" + chr(10) + "body { color: red; }" + chr(10))
        self.assertIn(".analysis-links { display: flex; flex-wrap: wrap; justify-content: center;", css)
        self.assertIn(".analysis-links a { margin: 0; white-space: nowrap; }", css)


class TextoAlternativoTests(unittest.TestCase):
    """5.6 (B07, R2-11): lance na notacao do livro, estado da posicao, sem FEN."""

    def test_rotulo_com_lance_e_estado(self):
        self.assertEqual(chess_diagrams.diagram_label(MATE_FEN, move="17. Rd8#"),
                         "Diagrama após 17. Rd8#. Xeque-mate.")
        self.assertEqual(chess_diagrams.diagram_label(START_FEN, move="1. e4"),
                         "Diagrama após 1. e4. Pretas jogam.")
        self.assertEqual(chess_diagrams.diagram_label(START_FEN), "Diagrama da posição. Pretas jogam.")

    def test_afogamento_e_xeque(self):
        self.assertEqual(chess_diagrams.position_caption(STALEMATE_FEN), "Afogamento")
        self.assertEqual(chess_diagrams.position_caption(CHECK_FEN), "Pretas jogam, em xeque")

    def test_legenda_visivel_segue_o_estado(self):
        self.assertEqual(side_to_move_caption(MATE_FEN), "Xeque-mate")
        self.assertEqual(side_to_move_caption("8/8/8/4k3/8/8/4P3/4K3"), "Brancas jogam")

    def test_legenda_do_usuario_entra_e_a_de_quem_joga_nao_se_repete(self):
        self.assertEqual(chess_diagrams.diagram_label(START_FEN, caption="Pretas jogam"),
                         "Diagrama da posição. Pretas jogam.")
        self.assertEqual(chess_diagrams.diagram_label(START_FEN, caption="Centro"),
                         "Diagrama da posição. Pretas jogam. Centro")

    def test_html_sem_fen_no_alt_e_com_data_fen(self):
        with tempfile.TemporaryDirectory() as folder:
            for style in ("classic", "merida"):
                result = chess_diagrams.render_diagram_html(MATE_FEN, output_dir=os.path.join(folder, "D"),
                                                            web_root=folder, style=style, move="17. Rd8#")
                with self.subTest(style=style):
                    self.assertIn("Diagrama após 17. Rd8#. Xeque-mate.", result["html"])
                    self.assertNotIn("posição FEN", result["html"])
                    self.assertIn(f'data-fen="{MATE_FEN}"', result["html"])

    def test_livro_usa_o_lance_do_diagrama(self):
        pgn = '[Event "T"]\n\n1. e4 {#diagram} e5 *'
        with tempfile.TemporaryDirectory() as folder:
            result = app.convert_pgn(pgn, output_dir=folder)
        html_text = "".join(result.blocks)
        self.assertIn('alt="Diagrama após 1. e4. Pretas jogam."', html_text)



class FenInvalidaTests(unittest.TestCase):
    def test_fen_invalida_cai_no_campo_de_quem_joga(self):
        self.assertEqual(chess_diagrams.position_caption("xx b"), "Pretas jogam")
        self.assertEqual(chess_diagrams.position_caption("isto-nao-e-fen"), "Brancas jogam")
        self.assertEqual(chess_diagrams.position_caption(""), "Brancas jogam")


if __name__ == "__main__":
    unittest.main()
