# -*- coding: utf-8 -*-
"""Titulo e autor sugeridos na janela: abrir outro PGN troca o que o usuario nao digitou."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    import pgn_qt_window
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
except ImportError:  # PySide6 ausente
    pgn_qt_window = None

import conftest

GAME = '[Event "x"]\n[White "A"]\n[Black "B"]\n[Result "*"]\n\n1. e4 *\n'


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class TituloSugeridoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = conftest.shared_window()

    def setUp(self):
        conftest.reset_window(self.app)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def write(self, name, text=GAME):
        path = os.path.join(self.folder.name, name)
        with open(path, "w", encoding="utf-8") as file_obj:
            file_obj.write(text)
        return path

    def fields(self):
        return self.app.book_title_edit.text(), self.app.book_author_edit.text()

    def test_abrir_sugere_titulo_e_autor_pelo_nome(self):
        self.app.open_pgn_path(self.write("Morphy - Partidas Escolhidas.pgn"))
        self.assertEqual(self.fields(), ("Partidas Escolhidas", "Morphy"))
        self.assertEqual(self.app.status_lbl.text(),
                         "PGN aberto: Morphy - Partidas Escolhidas.pgn. Título e autor sugeridos pelo nome do arquivo.")
        self.assertEqual(self.app.settings_data()["book_title"], "Partidas Escolhidas")
        import json

        self.app.flush_user_settings()  # a gravacao e adiada 500 ms (UI-RF-07)
        with open(self.app.settings_path, encoding="utf-8") as file_obj:
            saved = json.load(file_obj)
        self.assertEqual((saved["book_title"], saved["book_author"]), ("Partidas Escolhidas", "Morphy"))

    def test_outro_pgn_troca_a_sugestao_e_limpa_o_autor_antigo(self):
        self.app.open_pgn_path(self.write("Morphy - Partidas Escolhidas.pgn"))
        self.app.open_pgn_path(self.write("torneio_do_clube.pgn"))
        self.assertEqual(self.fields(), ("Torneio do clube", ""))
        self.assertEqual(self.app.status_lbl.text(), "PGN aberto: torneio_do_clube.pgn. Título sugerido pelo nome do arquivo.")

    def test_anotador_comum_vira_autor(self):
        text = GAME.replace('[Result "*"]', '[Annotator "Dvoretsky"]\n[Result "*"]')
        self.app.open_pgn_path(self.write("Finais.pgn", text))
        self.assertEqual(self.fields(), ("Finais", "Dvoretsky"))

    def test_o_que_o_usuario_digitou_fica(self):
        self.app.book_title_edit.setFocus()
        self.app.book_title_edit.selectAll()
        QTest.keyClicks(self.app.book_title_edit, "Meu livro")
        self.app.open_pgn_path(self.write("Morphy - Partidas Escolhidas.pgn"))
        self.assertEqual(self.fields(), ("Meu livro", "Morphy"))
        self.assertEqual(self.app.status_lbl.text(),
                         "PGN aberto: Morphy - Partidas Escolhidas.pgn. Autor sugerido pelo nome do arquivo.")
        QTest.keyClicks(self.app.book_author_edit, " Paul")  # autor editado tambem fica
        self.app.open_pgn_path(self.write("Outro.pgn"))
        self.assertEqual(self.fields(), ("Meu livro", "Morphy Paul"))
        self.assertEqual(self.app.status_lbl.text(), "PGN aberto: Outro.pgn")

    def test_apagar_o_campo_devolve_a_sugestao(self):
        self.app.book_title_edit.setFocus()
        QTest.keyClicks(self.app.book_title_edit, " meu")
        self.app.book_title_edit.selectAll()
        QTest.keyClick(self.app.book_title_edit, Qt.Key.Key_Delete)
        self.app.open_pgn_path(self.write("Aberturas.pgn"))
        self.assertEqual(self.fields()[0], "Aberturas")

    def test_capa_escolhida_conta_como_digitado(self):
        from models import BookInfo

        self.app.apply_cover_choice(BookInfo(title="Da capa", author="Autora"), None)
        self.app.open_pgn_path(self.write("Morphy - Partidas.pgn"))
        self.assertEqual(self.fields(), ("Da capa", "Autora"))

    def test_exemplo_sugere_o_titulo(self):
        self.app.actions["open_example"].trigger()
        self.assertEqual(self.fields(), ("A Partida da Ópera", ""))

    def test_preferencia_lembra_o_que_foi_digitado(self):
        self.app.book_title_edit.setFocus()
        QTest.keyClicks(self.app.book_title_edit, "!")
        data = self.app.settings_data()
        self.assertIs(data["book_title_auto"], False)
        self.assertIs(data["book_author_auto"], True)

    def test_preferencia_antiga_sem_a_marca(self):
        import settings_schema

        loaded = settings_schema.load({"book_title": "Livro antigo"})
        self.assertIsNone(loaded["book_title_auto"])  # a janela deduz: titulo proprio nao e automatico
        with mock.patch.object(self.app, "user_settings", loaded):
            self.app.init_book_info_suggestion()
        self.assertEqual(self.app.info_auto, {"title": False, "author": True})


if __name__ == "__main__":
    unittest.main()
