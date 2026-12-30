# -*- coding: utf-8 -*-
"""UI-RF-09: Localizar numa barra embutida, com "3 de 12". Parte pura (text_find)."""
import unittest

import text_find as tf


class AchadosTests(unittest.TestCase):
    def test_sem_diferenciar_maiusculas(self):
        self.assertEqual(tf.find_matches("Morphy x morphy x MORPHY", "morphy"), [(0, 6), (9, 15), (18, 24)])

    def test_posicoes_em_utf16_como_o_qt(self):
        # "♔" ocupa 1 unidade; um emoji fora do plano basico ocupa 2 no Qt.
        self.assertEqual(tf.find_matches("♔ e4", "e4"), [(2, 4)])
        self.assertEqual(tf.find_matches("😀 e4 e4", "e4"), [(3, 5), (6, 8)])

    def test_vazio_e_sem_achado(self):
        self.assertEqual(tf.find_matches("abc", ""), [])
        self.assertEqual(tf.find_matches("abc", "x"), [])

    def test_caracteres_especiais_sao_texto(self):
        self.assertEqual(tf.find_matches("a.b a+b (c)", "(c)"), [(8, 11)])
        self.assertEqual(tf.find_matches("a.b axb", "a.b"), [(0, 3)])


class DobraTests(unittest.TestCase):
    """fold: a galeria de capas e o filtro de partidas comparam sem acento e sem maiusculas."""

    def test_sem_acento_e_minusculas(self):
        self.assertEqual(tf.fold("Ébano Bloco"), "ebano bloco")
        self.assertEqual(tf.fold("FÁBIO Caruana"), "fabio caruana")
        self.assertEqual(tf.fold("Straße"), "strasse")  # casefold, nao lower
        self.assertEqual(tf.fold(None), "")

    def test_galeria_e_filtro_usam_a_mesma_dobra(self):
        import cover
        import games_filter

        self.assertIs(cover._fold, tf.fold)
        self.assertIs(games_filter._fold, tf.fold)


class NavegacaoTests(unittest.TestCase):
    MATCHES = [(0, 2), (10, 12), (20, 22)]

    def test_proximo_a_partir_do_cursor(self):
        self.assertEqual(tf.next_index(self.MATCHES, 0), 0)
        self.assertEqual(tf.next_index(self.MATCHES, 1), 1)
        self.assertEqual(tf.next_index(self.MATCHES, 10), 1)
        self.assertEqual(tf.next_index(self.MATCHES, 21), 0)  # volta ao comeco

    def test_anterior(self):
        self.assertEqual(tf.next_index(self.MATCHES, 10, backward=True), 0)
        self.assertEqual(tf.next_index(self.MATCHES, 20, backward=True), 1)
        self.assertEqual(tf.next_index(self.MATCHES, 12, backward=True), 1)  # cursor no fim de um achado
        self.assertEqual(tf.next_index(self.MATCHES, 0, backward=True), 2)  # volta ao fim

    def test_sem_achados(self):
        self.assertIsNone(tf.next_index([], 5))

    def test_rotulo(self):
        self.assertEqual(tf.match_label(2, 12), "3 de 12")
        self.assertEqual(tf.match_label(None, 0), "Nenhum resultado")
        self.assertEqual(tf.match_label(None, 4), "4 resultados")
        self.assertEqual(tf.match_label(None, 1), "1 resultado")
        self.assertEqual(tf.match_label(0, 1500), "1 de 1.500")


if __name__ == "__main__":
    unittest.main()
