# -*- coding: utf-8 -*-
"""Titulo e autor sugeridos ao abrir um PGN: pelo nome do arquivo ("Autor - Titulo.pgn") e,
sem autor no nome, pelo [Annotator] comum a todas as partidas. Puro, sem Qt."""
import unittest

import book_suggest as bs


class NomeDoArquivoTests(unittest.TestCase):
    def test_autor_e_titulo_separados_por_traco(self):
        self.assertEqual(bs.from_filename("C:/pgn/Morphy - Partidas Escolhidas.pgn"), ("Partidas Escolhidas", "Morphy"))

    def test_travessao_e_sublinhados(self):
        self.assertEqual(bs.from_filename("Capablanca_–_Fundamentos_do_Xadrez.PGN"), ("Fundamentos do Xadrez", "Capablanca"))
        self.assertEqual(bs.from_filename("Tal_-_Vida_e_Jogos.pgn"), ("Vida e Jogos", "Tal"))

    def test_so_titulo_sem_traco_com_espacos(self):
        self.assertEqual(bs.from_filename("aberturas_abertas.pgn"), ("Aberturas abertas", None))
        self.assertEqual(bs.from_filename("Caro-Kann avancada.pgn"), ("Caro-Kann avancada", None))  # hifen do nome fica

    def test_varios_tracos_o_titulo_fica_com_o_resto(self):
        self.assertEqual(bs.from_filename("Kasparov - Meus Predecessores - Volume 1.pgn"),
                         ("Meus Predecessores - Volume 1", "Kasparov"))

    def test_espacos_repetidos_e_pontas(self):
        self.assertEqual(bs.from_filename("  Livro   do   Clube  .pgn"), ("Livro do Clube", None))

    def test_mantem_maiusculas_do_usuario(self):
        self.assertEqual(bs.from_filename("ECO B90 - najdorf.pgn"), ("Najdorf", "ECO B90"))

    def test_nome_sem_letras_nem_numeros_nao_sugere(self):
        self.assertEqual(bs.from_filename("___.pgn"), (None, None))
        self.assertEqual(bs.from_filename(" - .pgn"), (None, None))

    def test_lado_vazio_do_traco(self):
        self.assertEqual(bs.from_filename(" - Finais.pgn"), ("Finais", None))
        self.assertEqual(bs.from_filename("Morphy - .pgn"), ("Morphy", None))


class AnotadorTests(unittest.TestCase):
    def game(self, annotator=None):
        tag = f'[Annotator "{annotator}"]\n' if annotator is not None else ""
        return f'[Event "x"]\n{tag}[Result "*"]\n\n1. e4 *\n\n'

    def test_mesmo_anotador_em_todas(self):
        self.assertEqual(bs.common_annotator(self.game("Nimzowitsch") * 3), "Nimzowitsch")

    def test_anotadores_diferentes_ou_faltando(self):
        self.assertIsNone(bs.common_annotator(self.game("A") + self.game("B")))
        self.assertIsNone(bs.common_annotator(self.game("A") + self.game()))
        self.assertIsNone(bs.common_annotator(self.game()))

    def test_anotador_desconhecido(self):
        self.assertIsNone(bs.common_annotator(self.game("?") * 2))
        self.assertIsNone(bs.common_annotator(self.game("  ")))

    def test_sem_event_conta_uma_partida(self):
        self.assertEqual(bs.common_annotator('[Annotator "Dvoretsky"]\n\n1. e4 *'), "Dvoretsky")


class SugestaoTests(unittest.TestCase):
    def test_nome_tem_prioridade_sobre_o_anotador(self):
        text = '[Event "x"]\n[Annotator "Fulano"]\n\n1. e4 *'
        self.assertEqual(bs.suggest("Morphy - Partidas.pgn", text), ("Partidas", "Morphy"))

    def test_sem_autor_no_nome_usa_o_anotador(self):
        text = '[Event "x"]\n[Annotator "Fulano"]\n\n1. e4 *'
        self.assertEqual(bs.suggest("Partidas comentadas.pgn", text), ("Partidas comentadas", "Fulano"))

    def test_so_titulo(self):
        self.assertEqual(bs.suggest("torneio.pgn", "1. e4 *"), ("Torneio", None))


class AplicarTests(unittest.TestCase):
    """O que muda nos campos: so o que o usuario nao digitou."""

    def test_campos_automaticos_recebem_a_sugestao(self):
        self.assertEqual(bs.apply(("Partidas", "Morphy"), title_auto=True, author_auto=True), ("Partidas", "Morphy"))

    def test_campo_digitado_nao_muda(self):
        self.assertEqual(bs.apply(("Partidas", "Morphy"), title_auto=False, author_auto=True), (None, "Morphy"))
        self.assertEqual(bs.apply(("Partidas", "Morphy"), title_auto=True, author_auto=False), ("Partidas", None))

    def test_sem_autor_novo_o_sugerido_antes_e_limpo(self):
        # O autor sugerido pelo arquivo anterior nao vale para este.
        self.assertEqual(bs.apply(("Torneio", None), title_auto=True, author_auto=True), ("Torneio", ""))

    def test_sem_titulo_nao_mexe_no_titulo(self):
        self.assertEqual(bs.apply((None, None), title_auto=True, author_auto=True), (None, ""))

    def test_campo_automatico(self):
        self.assertTrue(bs.is_auto_title("", "Livro de Xadrez"))
        self.assertTrue(bs.is_auto_title("Livro de Xadrez", "Livro de Xadrez"))
        self.assertFalse(bs.is_auto_title("Meu livro", "Livro de Xadrez"))


class StatusTests(unittest.TestCase):
    def test_frases(self):
        self.assertEqual(bs.status_note(True, True, True), "Título e autor sugeridos pelo nome do arquivo.")
        self.assertEqual(bs.status_note(True, True, False),
                         "Título sugerido pelo nome do arquivo; autor, pelo anotador das partidas.")
        self.assertEqual(bs.status_note(True, False, False), "Título sugerido pelo nome do arquivo.")
        self.assertEqual(bs.status_note(False, True, True), "Autor sugerido pelo nome do arquivo.")
        self.assertEqual(bs.status_note(False, True, False), "Autor sugerido pelo anotador das partidas.")
        self.assertEqual(bs.status_note(False, False, True), "")


if __name__ == "__main__":
    unittest.main()
