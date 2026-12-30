# -*- coding: utf-8 -*-
"""O que os PGN exportados pelo ChessBase trazem e o leitor nao deve ver (medido em 403 livros reais)."""
import os
import re
import tempfile
import unittest

import converter
import epub_export
import pgn_parsing


def block(moves, headers="", **options):
    with tempfile.TemporaryDirectory() as folder:
        result = converter.convert_pgn(f'[Event "E"]\n{headers}\n{moves}\n', output_dir=folder, **options)
    return result.blocks[0]


def text_of(html_text):
    html_text = re.sub(r'<header.*?</header>|<details.*?</details>|<div class="analysis-links">.*?</div>', "", html_text,
                       flags=re.S)
    return " ".join(re.sub(r"<[^>]+>", " ", html_text).split())


class ComandosTests(unittest.TestCase):
    def test_grafico_de_avaliacao_some(self):
        self.assertEqual(text_of(block("{[%evp 0,3,19,-25,30] Prefácio} 1. e4 *")), "Prefácio 1. e4")
        self.assertEqual(text_of(block("1. e4 {[% evp 0,2,1, -3] Bom} *")), "1. e4 Bom")

    def test_setas_do_chesscom_somem(self):
        self.assertEqual(text_of(block("1. e4 {[%c_arrow e2e4][%timestamp 12] Centro} *")), "1. e4 Centro")

    def test_da_pergunta_de_treino_fica_so_a_pergunta(self):
        asked = '1. e4 {[%tqu "En", "Como seguir?", "Dica.", "Outra.", "e7e5", "", 10] Pense.} e5 *'
        self.assertEqual(text_of(block(asked)), "1. e4 Como seguir? Pense. 1... e5")
        self.assertEqual(text_of(block('1. e4 {[%tqu "The follow up?","","",h4+,"",\n10]} e5 *')),
                         "1. e4 The follow up? 1... e5")
        self.assertEqual(text_of(block('1. e4 {[%tqu "En","","","","f4e5","",10]} e5 *')), "1. e4 e5")

    def test_texto_do_autor_entre_colchetes_fica(self):
        self.assertIn("[%avaliação do autor]", text_of(block("1. e4 {[%avaliação do autor]} *")))


class FigurinosTests(unittest.TestCase):
    def test_viram_as_letras_das_pecas(self):
        source = "\ue024g1, \ue025xb4, \ue026hb8, \ue027b7 e \ue028f6"
        self.assertEqual(pgn_parsing.clean_control_markers(source), "Kg1, Qxb4, Rhb8, Bb7 e Nf6")

    def test_fora_de_um_lance_nada_muda(self):
        self.assertEqual(pgn_parsing.clean_control_markers("abc\ue024 fim"), "abc\ue024 fim")


class ParagrafosTests(unittest.TestCase):
    def paragraphs(self, comment, **options):
        return re.findall(r'<p class="comment">(.*?)</p>', block(f"1. e4 {{{comment}}} e5 *", **options), re.S)

    def test_tracos_e_linha_em_branco_separam(self):
        self.assertEqual(self.paragraphs("Um. --- dois.\n\n Três."), ["Um.", "Dois.", "Três."])

    def test_quebra_de_linha_e_travessao_nao_separam(self):
        self.assertEqual(self.paragraphs("Um\ndois -- três - quatro. " * 9),
                         [" ".join(["Um\ndois -- três - quatro."] * 9)])

    def test_introducao(self):
        html_text = block("{Prefácio. --- Capítulo.} *")
        self.assertEqual(re.findall(r'<p class="comment">(.*?)</p>', html_text), ["Prefácio.", "Capítulo."])

    def test_na_variante_fica_num_paragrafo_so(self):
        self.assertIn("Um. Dois.", text_of(block("1. e4 (1. d4 {Um. --- Dois.}) *")))

    def test_o_separador_nao_vaza(self):
        with tempfile.TemporaryDirectory() as folder:
            result = converter.convert_pgn('[Event "E"]\n\n{A. --- B.} 1. e4 {#exercise C --- D} (1. d4 {E --- F}) e5 *',
                                           output_dir=folder, exercise_mode="both")
            self.assertNotIn(pgn_parsing.PARAGRAPH, "".join(result.blocks) + repr(result.block_elements))
            epub_export.write_epub_file(os.path.join(folder, "a.epub"), result)


class PontuacaoTests(unittest.TestCase):
    """O comentario do ChessBase continua a frase do lance: "Bb5 {, para enfrentar c6}"."""

    def test_cola_no_lance(self):
        self.assertIn('2. d4<span class="cmt">, com espaço.</span>', block("1. e4 e5 2. d4 {, com espaço.} *"))
        self.assertIn('d5<span class="cmt">, e</span> (1... c5) 2. c4<span class="cmt">; fim</span>',
                      block("1. e4 (1. d4 d5 {, e} (1... c5) 2. c4 {; fim}) *"))

    def test_comentario_longo_deixa_a_pontuacao_na_linha_dos_lances(self):
        html_text = block("1. e4 {, para jogar.} e5 {. Agora sim.} 2. d4 {, abre.} *", inline_comment_max=3)
        self.assertEqual(re.findall(r'<p class="comment">(.*?)</p>', html_text), ["para jogar.", "Agora sim.", "abre."])
        self.assertEqual(html_text.count('</span></p>'), 3)

    def test_no_comeco_do_paragrafo_some(self):
        html_text = block("1. e4 (1. d4) {, e segue} e5 {.} *")
        self.assertNotIn(">.<", block("{.} 1. e4 *"))
        self.assertNotRegex(html_text, r'<p class="\w+">[.,]')

    def test_no_word_tambem(self):
        from docx import Document

        import docx_export
        with tempfile.TemporaryDirectory() as folder:
            result = converter.convert_pgn('[Event "E"]\n\n1. e4 {, claro.} (1. d4 {; ou} d5 {. Fim}) *', output_dir=folder)
            path = os.path.join(folder, "a.docx")
            docx_export.write_docx_file(path, result)
            lines = [paragraph.text for paragraph in Document(path).paragraphs]
        self.assertIn("1. e4, claro.", lines)
        self.assertIn("(1. d4; ou 1... d5. Fim)", lines)

    def test_reticencias_ficam_separadas(self):
        self.assertIn('1. e4 <span class="cmt">... d5 é melhor</span>', block("1. e4 {... d5 é melhor} *"))

    def test_simbolo_repetido_aparece_uma_vez(self):
        self.assertIn('1. e4! <span class="cmt">Forte</span>', block("1. e4 $1 {! Forte} *"))
        self.assertIn('1. e4<span class="cmt">! Forte</span>', block("1. e4 {! Forte} *"))


class LanceNuloTests(unittest.TestCase):
    def test_prefacio_sem_lances(self):
        self.assertEqual(text_of(block("{Prefácio} 1. -- -- 2. -- (2. --) *")), "Prefácio")

    def test_ameaca_na_variante_como_nos_livros(self):
        self.assertIn("(1. d4 com a ideia 2. c4)", text_of(block("1. e4 (1. d4 {com a ideia} -- 2. c4) *")))

    def test_entre_dois_lances_sem_texto_o_sinal_fica(self):
        self.assertEqual(text_of(block("1. e4 -- 2. d4 *")), "1. e4 -- 2. d4")
        self.assertIn("(1. d4 -- 2. c4)", text_of(block("1. e4 (1. d4 -- 2. c4) *")))

    def test_o_lance_seguinte_ganha_numero(self):
        self.assertEqual(text_of(block("1. -- e5 2. Nf3 *")), "1... e5 2. N f3")

    def test_texto_simbolo_e_diagrama_ficam(self):
        html_text = block("1. e4 e5 2. -- $14 {Pausa. #diagram} *")
        self.assertRegex(text_of(html_text), r"^1\. e4 e5 ⩲ Pausa\.")
        self.assertIn("<figure", html_text)
        self.assertNotIn("--", re.sub(r"<!--|-->|class=\S+", "", text_of(html_text)))

    def test_lance_nulo_nao_e_solucao(self):
        html_text = block("1. e4 {#exercise E agora?} -- *", exercise_mode="exercises")
        self.assertIn("Solução não informada.", html_text)


if __name__ == "__main__":
    unittest.main()
