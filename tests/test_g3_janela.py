# -*- coding: utf-8 -*-
"""G3 da Interface Grafica na janela: painel Problemas (3.2) e o resto do fluxo.

Janela compartilhada da sessao (UI-RNF-09); dialogos substituidos.
"""
import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    import pgn_qt_window
except ImportError:  # PySide6 ausente
    pgn_qt_window = None

import conftest

GOOD = '[Event "Um"]\n[White "A"]\n[Black "B"]\n[Result "1-0"]\n\n1. e4 e5 1-0\n'
BAD = '[Event "Dois"]\n[White "C"]\n[Black "D"]\n[Result "*"]\n\n1. e4 e5\n2. Bh6 *\n'
TWO = "\n\n" + GOOD + "\n" + BAD  # duas linhas em branco antes: o editor conta a partir delas


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class ProblemasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = conftest.shared_window()

    def setUp(self):
        patches = [mock.patch.object(pgn_qt_window.QMessageBox, name) for name in ("information", "warning", "critical")]
        self.information, self.warning, self.critical = [p.start() for p in patches]
        for p in patches:
            self.addCleanup(p.stop)
        exec_patch = mock.patch.object(pgn_qt_window.QMessageBox, "exec")
        self.message_exec = exec_patch.start()
        self.addCleanup(exec_patch.stop)
        conftest.reset_window(self.app)

    def finish(self):
        self.assertTrue(self.app.worker.wait(60), "o worker nao terminou")
        self.app.check_queue()

    def rows(self):
        table = self.app.problems_table
        return [tuple(table.item(row, column).text() for column in range(3)) for row in range(table.rowCount())]

    def test_validar_preenche_o_painel_sem_caixa(self):
        self.app.txt_pgn.setPlainText(TWO)
        self.app.validar_pgn()
        self.information.assert_not_called()
        self.warning.assert_not_called()
        self.assertFalse(self.app.problems_dock.isHidden())
        self.assertEqual(self.app.status_lbl.text(), "Validação: 1 erro, 0 avisos.")
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][:2], ("Erro", "Partida 2, linha 16"))
        self.assertIn("Bh6", rows[0][2])
        self.assertEqual(self.app.problems_table.currentRow(), 0)
        headers = [self.app.problems_table.horizontalHeaderItem(i).text() for i in range(3)]
        self.assertEqual(headers, ["Gravidade", "Local", "Problema"])

    def test_validar_sem_problemas(self):
        self.app.txt_pgn.setPlainText(GOOD)
        self.app.validar_pgn()
        self.information.assert_not_called()
        self.assertEqual(self.app.status_lbl.text(), "Validação: nenhum problema encontrado.")
        self.assertEqual(self.rows(), [])
        self.assertTrue(self.app.problems_chip.isHidden())

    def test_ativar_o_problema_leva_a_linha_do_pgn(self):
        self.app.txt_pgn.setPlainText(TWO)
        self.app.validar_pgn()
        self.app.left_tabs.setCurrentIndex(1)
        self.app.activate_problem(0)
        self.assertIs(self.app.current_editor(), self.app.txt_pgn)
        self.assertEqual(self.app.txt_pgn.textCursor().blockNumber() + 1, 16)
        self.assertEqual(self.app.txt_pgn.textCursor().block().text(), "2. Bh6 *")

    def test_linhas_com_problema_marcadas_no_editor(self):
        self.app.txt_pgn.setPlainText(TWO)
        self.app.validar_pgn()
        marked = [s.cursor.block().blockNumber() + 1 for s in self.app.txt_pgn.extraSelections()]
        self.assertEqual(marked, [16])

    def test_editar_o_pgn_marca_a_lista_como_desatualizada(self):
        self.app.txt_pgn.setPlainText(TWO)
        self.app.validar_pgn()
        self.assertTrue(self.app.problems_stale_label.isHidden())
        self.app.txt_pgn.insertPlainText(" ")
        self.assertFalse(self.app.problems_stale_label.isHidden())
        self.assertEqual(self.app.txt_pgn.extraSelections(), [])

    def test_geracao_com_avisos_vai_para_o_chip_e_o_painel_sem_caixa(self):
        self.app.txt_pgn.setPlainText(TWO)
        self.app.iniciar_processamento()
        self.finish()
        self.message_exec.assert_not_called()
        self.assertFalse(self.app.problems_chip.isHidden())
        self.assertEqual(self.app.problems_chip.text(), "⚠ 1 erro")
        self.assertIn("1 erro. Abrir a lista de problemas", self.app.problems_chip.accessibleName())
        self.app.problems_chip.click()
        self.assertFalse(self.app.problems_dock.isHidden())
        self.assertEqual(self.rows()[0][:2], ("Erro", "Partida 2, linha 16"))

    def test_acentos_consertados_ao_abrir_vao_para_o_painel_sem_caixa(self):
        import tempfile
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = os.path.join(folder.name, "latin.pgn")
        with open(path, "wb") as file_obj:
            file_obj.write('[Event "Ló"]\n[White "Gonçalves"]\n\n1. e4 *\n'.encode("cp1252"))
        self.app.open_pgn_path(path)
        self.warning.assert_not_called()
        self.assertIn("Gonçalves", self.app.txt_pgn.toPlainText())
        self.assertEqual(self.rows()[0][:2], ("Aviso", "Arquivo"))
        self.assertEqual(self.app.problems_chip.text(), "⚠ 1 aviso")
        self.assertIn("os acentos foram consertados", self.app.status_lbl.text().lower())

    def test_ctrl_4_vai_para_os_problemas(self):
        self.assertEqual(self.app.actions["focus_problems"].shortcuts()[0].toString(), "Ctrl+4")
        self.app.txt_pgn.setPlainText(TWO)
        self.app.validar_pgn()
        self.assertIn("problemas", [name for name, _c, _d in self.app.regions()])

    def test_painel_e_dock_fechavel_e_fixo(self):
        from PySide6.QtWidgets import QDockWidget
        features = self.app.problems_dock.features()
        self.assertTrue(features & QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.assertFalse(features & QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        self.assertEqual(self.app.problems_dock.objectName(), "problems_dock")


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class EstadoVazioEFormatosTests(unittest.TestCase):
    """3.5 (estado vazio, Abrir exemplo) e 3.8 (formato indisponivel explicado)."""

    @classmethod
    def setUpClass(cls):
        cls.app = conftest.shared_window()

    def setUp(self):
        patches = [mock.patch.object(pgn_qt_window.QMessageBox, name) for name in ("information", "warning", "critical")]
        self.information, self.warning, self.critical = [p.start() for p in patches]
        for p in patches:
            self.addCleanup(p.stop)
        conftest.reset_window(self.app)

    def test_estado_vazio_aparece_so_sem_pgn(self):
        state = self.app.empty_state
        self.assertFalse(state.isHidden())
        self.assertEqual(self.app.empty_state_title.text(), "Comece com um arquivo PGN")
        self.assertEqual([b.text() for b in self.app.empty_state_buttons], ["Abrir PGN…", "Abrir exemplo"])
        self.app.txt_pgn.setPlainText("1. e4 *")
        self.assertTrue(state.isHidden())
        self.app.txt_pgn.setPlainText("")
        self.assertFalse(state.isHidden())

    def test_abrir_exemplo(self):
        self.app.actions["open_example"].trigger()
        self.assertIn('[White "Morphy, Paul"]', self.app.txt_pgn.toPlainText())
        self.assertIsNone(self.app.current_pgn_path)  # exemplo nao e salvo por cima do pacote
        self.assertFalse(self.app.pgn_edited())
        self.assertEqual(self.app.status_lbl.text(), "Exemplo aberto: a Partida da Ópera (Morphy, 1858).")

    def test_capa_sem_titulo_avisa_no_status_e_abre_o_editor(self):
        self.app.book_title_edit.setText("")
        with mock.patch.object(pgn_qt_window.App, "cover_missing_fields", return_value=["Falta o título."]), \
                mock.patch.object(pgn_qt_window.App, "open_cover_editor") as editor:
            self.assertFalse(self.app.require_cover_text())
        self.warning.assert_not_called()
        editor.assert_called_once()
        self.assertEqual(self.app.status_lbl.text(), "A capa exige título e autor. Falta o título.")

    def test_docx_indisponivel_explica_sem_pip_no_executavel(self):
        with mock.patch.object(self.app.backend, "HAS_DOCX", False), mock.patch.object(sys, "frozen", True, create=True):
            self.app.salvar_docx()
        self.critical.assert_not_called()
        title, text = self.information.call_args[0][1:]
        self.assertEqual(title, "DOCX indisponível")
        self.assertIn("Esta instalação não tem suporte a DOCX", text)
        self.assertNotIn("pip", text)

    def test_docx_indisponivel_com_python_mostra_o_pip(self):
        with mock.patch.object(self.app.backend, "HAS_DOCX", False):
            self.app.salvar_docx()
        self.assertIn("-m pip install python-docx", self.information.call_args[0][2])


if __name__ == "__main__":
    unittest.main()
