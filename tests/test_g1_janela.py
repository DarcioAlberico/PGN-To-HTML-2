# -*- coding: utf-8 -*-
"""G1 da Interface Grafica: ninguem perde trabalho (1.1-1.7, UI-RF-06).

Janela compartilhada da sessao (UI-RNF-09); dialogos e confirmacoes
substituidos: App.ask devolve a resposta escolhida pelo teste.
"""
import os
import tempfile
import threading
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    import pgn_qt_window
    from PySide6.QtGui import QCloseEvent, QTextCursor
except ImportError:  # PySide6 ausente
    pgn_qt_window = None

import conftest

GAME = '[Event "Um"]\n[White "Ana"]\n[Black "Bia"]\n\n1. e4 e5 2. Nf3 Nc6 *'
OTHER = '[Event "Dois"]\n[White "Caio"]\n[Black "Duda"]\n\n1. d4 d5 *'


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class NaoPerderTrabalhoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = conftest.shared_window()

    def setUp(self):
        patches = [mock.patch.object(pgn_qt_window.QMessageBox, name) for name in ("information", "warning", "critical")]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.shown = []
        show = mock.patch.object(pgn_qt_window.App, "show_result", lambda _self, message: self.shown.append(message))
        show.start()
        self.addCleanup(show.stop)
        self.answers = []
        self.asked = []

        def ask(_self, title, text, accept, reject):
            self.asked.append(title)
            return self.answers.pop(0) if self.answers else False

        ask_patch = mock.patch.object(pgn_qt_window.App, "ask", ask)
        ask_patch.start()
        self.addCleanup(ask_patch.stop)
        conftest.reset_window(self.app)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def finish(self):
        self.assertTrue(self.app.worker.wait(60), "o worker nao terminou")
        self.app.check_queue()

    def generate(self, pgn):
        self.app.txt_pgn.setPlainText(pgn)
        self.app.iniciar_processamento()
        self.finish()

    def type_in(self, editor, text):
        cursor = editor.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        editor.setTextCursor(cursor)
        editor.insertPlainText(text)

    # ------------------------------------------------------------ 1.1

    def test_janela_e_main_window_e_o_fechamento_passa_pela_guarda(self):
        self.assertIsInstance(self.app.window, pgn_qt_window.MainWindow)
        event = QCloseEvent()
        with mock.patch.object(pgn_qt_window.App, "confirm_close", return_value=False):
            self.app.window.closeEvent(event)
        self.assertFalse(event.isAccepted())

    # ------------------------------------------------------------ 1.2

    def test_estado_de_edicao_por_documento(self):
        self.generate(GAME)
        self.assertFalse(self.app.html_edited())
        self.assertFalse(self.app.css_edited())
        self.type_in(self.app.txt_html, "<!-- nota -->")
        self.assertTrue(self.app.html_edited())
        self.type_in(self.app.txt_css, "\n.x { color: red; }")
        self.assertTrue(self.app.css_edited())

    def test_tema_diferente_do_classico_nao_e_css_editado(self):
        self.app.css_preset_combo.setCurrentIndex(self.app.css_preset_combo.findData("modern"))
        self.assertFalse(self.app.css_edited())

    # ------------------------------------------------------------ 1.3

    def test_gerar_com_html_editado_pergunta_e_manter_nao_gera(self):
        self.generate(GAME)
        self.type_in(self.app.txt_html, "<!-- minha edicao -->")
        edited = self.app.txt_html.toPlainText()
        self.answers = [False]  # Manter edicao
        self.app.txt_pgn.setPlainText(OTHER)
        self.app.iniciar_processamento()
        self.finish()
        self.assertEqual(self.asked, ["Substituir o HTML editado?"])
        self.assertEqual(self.app.txt_html.toPlainText(), edited)

    def test_gerar_mantem_a_versao_anterior_ate_terminar(self):
        self.generate(GAME)
        before = self.app.txt_html.toPlainText()
        gate = threading.Event()
        original = self.app.backend.convert_pgn

        def slow(*args, **kwargs):
            gate.wait(10)
            return original(*args, **kwargs)

        with mock.patch.object(self.app.backend, "convert_pgn", slow):
            self.app.txt_pgn.setPlainText(OTHER)
            self.app.iniciar_processamento()
            self.assertEqual(self.app.txt_html.toPlainText(), before)
            self.assertIsNotNone(self.app.conversion_result)
            gate.set()
            self.finish()
        self.assertIn("Caio", self.app.txt_html.toPlainText())

    def test_cancelar_mantem_o_livro_anterior(self):
        self.generate(GAME)
        before = self.app.txt_html.toPlainText()
        gate = threading.Event()
        original = self.app.backend.convert_pgn

        def slow(*args, **kwargs):
            gate.wait(10)
            return original(*args, **kwargs)

        with mock.patch.object(self.app.backend, "convert_pgn", slow):
            self.app.txt_pgn.setPlainText(OTHER)
            self.app.iniciar_processamento()
            self.app.cancelar_processamento()
            gate.set()
            self.finish()
        self.assertEqual(self.app.txt_html.toPlainText(), before)
        self.assertIn("Geração cancelada. O livro anterior foi mantido.", self.app.status_lbl.text())

    # ------------------------------------------------------------ 1.4

    def test_trocar_tema_com_css_editado_pergunta_e_manter_desfaz_a_troca(self):
        self.type_in(self.app.txt_css, "\n.minha { color: red; }")
        css = self.app.txt_css.toPlainText()
        index = self.app.css_preset_combo.currentIndex()
        self.answers = [False]  # Manter meu CSS
        self.app.css_preset_combo.setCurrentIndex(self.app.css_preset_combo.findData("modern"))
        self.assertEqual(self.asked, ["Trocar o tema e descartar o CSS editado?"])
        self.assertEqual(self.app.txt_css.toPlainText(), css)
        self.assertEqual(self.app.css_preset_combo.currentIndex(), index)

    def test_trocar_tema_sem_edicao_nao_pergunta(self):
        self.app.css_preset_combo.setCurrentIndex(self.app.css_preset_combo.findData("modern"))
        self.assertEqual(self.asked, [])
        self.assertIn("Segoe UI", self.app.txt_css.toPlainText())

    # ------------------------------------------------------------ 1.5

    def test_fechar_sem_edicao_nao_pergunta(self):
        self.assertTrue(self.app.confirm_close())
        self.assertEqual(self.asked, [])

    def test_fechar_com_html_editado_pergunta(self):
        self.generate(GAME)
        self.type_in(self.app.txt_html, "<!-- x -->")
        self.answers = [False]
        self.assertFalse(self.app.confirm_close())
        self.assertEqual(self.asked, ["Fechar e descartar as edições?"])

    def test_titulo_com_arquivo_e_edicao(self):
        path = os.path.join(self.folder.name, "partidas.pgn")
        with open(path, "w", encoding="utf-8") as file_obj:
            file_obj.write(GAME)
        with mock.patch.object(pgn_qt_window.QFileDialog, "getOpenFileName", return_value=(path, "")):
            self.app.abrir()
        self.assertEqual(self.app.window.windowTitle(), "partidas.pgn — PGN → Livro de Xadrez")
        self.type_in(self.app.txt_pgn, "\n")
        self.assertEqual(self.app.window.windowTitle(), "partidas.pgn (editado) — PGN → Livro de Xadrez")

    # ------------------------------------------------------------ 1.6

    def test_aplicar_css_nao_apaga_o_desfazer_nem_marca_o_html(self):
        self.generate(GAME)
        self.assertFalse(self.app.html_edited())
        self.app.css_preset_combo.setCurrentIndex(self.app.css_preset_combo.findData("modern"))
        self.assertFalse(self.app.html_edited())
        self.type_in(self.app.txt_html, "<!-- y -->")
        self.app.css_preset_combo.setCurrentIndex(self.app.css_preset_combo.findData("classic"))
        self.assertIn("<!-- y -->", self.app.txt_html.toPlainText())
        self.assertTrue(self.app.txt_html.document().isUndoAvailable())
        self.assertTrue(self.app.html_edited())

    # ------------------------------------------------------------ 1.7

    def test_exportar_pdf_com_html_editado_avisa(self):
        self.generate(GAME)
        self.type_in(self.app.txt_html, "<!-- z -->")
        path = os.path.join(self.folder.name, "livro.pdf")
        with mock.patch.object(pgn_qt_window.QFileDialog, "getSaveFileName", return_value=(path, "")), \
                mock.patch.object(self.app.backend, "write_pdf_file"):
            self.app.salvar_pdf()
            self.finish()
        self.assertTrue(self.shown)
        self.assertIn("as edições do HTML não entram nele", self.shown[-1].text)


if __name__ == "__main__":
    unittest.main()
