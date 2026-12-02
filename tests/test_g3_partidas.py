# -*- coding: utf-8 -*-
"""G3 (3.6, UI-RF-13): escolher partidas com um filtro so, contagem e "Usar N partidas"."""
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import games_filter as gf
from models import GameSummary

try:
    import pgn_qt_window
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtCore import QEvent
except ImportError:  # PySide6 ausente
    pgn_qt_window = None

import conftest

GAMES = [
    GameSummary(index=1, white="Ana", black="Bia", event="Aberto de Lisboa", eco="C20", result="1-0"),
    GameSummary(index=2, white="Caio", black="Ana", event="Clube", eco="D02", result="0-1"),
    GameSummary(index=3, white="Eva", black="Fábio", event="Aberto de Lisboa", eco="C45", result="1/2-1/2"),
    GameSummary(index=10, white="Gil", black="Hugo", event="Clube", eco="A00", result="1-0"),
]
PGN = "\n\n".join(
    f'[Event "{g.event}"]\n[White "{g.white}"]\n[Black "{g.black}"]\n[ECO "{g.eco}"]\n[Result "{g.result}"]\n\n1. e4 {g.result}'
    for g in GAMES[:3]
)


class FiltroTests(unittest.TestCase):
    def test_um_campo_procura_em_tudo(self):
        self.assertEqual([g.index for g in gf.filter_games(GAMES, "ana")], [1, 2])
        self.assertEqual([g.index for g in gf.filter_games(GAMES, "lisboa")], [1, 3])
        self.assertEqual([g.index for g in gf.filter_games(GAMES, "c4")], [3])
        self.assertEqual([g.index for g in gf.filter_games(GAMES, "1/2")], [3])
        self.assertEqual([g.index for g in gf.filter_games(GAMES, "")], [1, 2, 3, 10])

    def test_sem_acento_e_varias_palavras(self):
        self.assertEqual([g.index for g in gf.filter_games(GAMES, "fabio")], [3])
        self.assertEqual([g.index for g in gf.filter_games(GAMES, "clube ana")], [2])

    def test_contagem_e_botao(self):
        self.assertEqual(gf.selection_summary(visible=2, total=4, marked=3), "Mostrando 2 de 4 · 3 marcadas")
        self.assertEqual(gf.selection_summary(visible=4, total=4, marked=1), "Mostrando 4 de 4 · 1 marcada")
        self.assertEqual(gf.selection_summary(visible=4, total=4, marked=0), "Mostrando 4 de 4 · Nenhuma partida marcada")
        self.assertEqual(gf.accept_label(1), "Usar 1 partida")
        self.assertEqual(gf.accept_label(40), "Usar 40 partidas")
        self.assertEqual(gf.accept_label(0), "Usar partidas")


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class DialogoTests(unittest.TestCase):
    def setUp(self):
        conftest.shared_window()  # QApplication
        from ui.games_dialog import GamesDialog
        self.dialog = GamesDialog(GAMES, selected={1, 2, 3, 10})
        self.addCleanup(self.dialog.deleteLater)

    def visible(self):
        table = self.dialog.table
        return [int(table.item(r, 1).text()) for r in range(table.rowCount()) if not table.isRowHidden(r)]

    def test_estado_inicial(self):
        self.assertEqual(self.dialog.windowTitle(), "Escolher partidas")
        self.assertEqual(self.dialog.count_label.text(), "Mostrando 4 de 4 · 4 marcadas")
        self.assertEqual(self.dialog.accept_button.text(), "Usar 4 partidas")
        headers = [self.dialog.table.horizontalHeaderItem(i).text() for i in range(7)]
        self.assertEqual(headers, ["Usar", "#", "Brancas", "Pretas", "ECO", "Resultado", "Evento"])

    def test_filtrar_e_desmarcar_visiveis_mantem_as_escondidas(self):
        self.dialog.filter_edit.setText("lisboa")
        self.assertEqual(self.visible(), [1, 3])
        self.assertEqual(self.dialog.count_label.text(), "Mostrando 2 de 4 · 4 marcadas")
        self.dialog.set_visible_checked(False)
        self.assertEqual(self.dialog.selected_indexes(), [2, 10])
        self.assertEqual(self.dialog.accept_button.text(), "Usar 2 partidas")

    def test_nenhuma_marcada_desliga_o_botao(self):
        self.dialog.set_visible_checked(False)
        self.assertFalse(self.dialog.accept_button.isEnabled())
        self.assertEqual(self.dialog.count_label.text(), "Mostrando 4 de 4 · Nenhuma partida marcada")
        self.dialog.set_visible_checked(True)
        self.assertTrue(self.dialog.accept_button.isEnabled())

    def test_espaco_marca_a_linha_atual(self):
        table = self.dialog.table
        table.setCurrentCell(1, 3)
        table.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier))
        self.assertEqual(self.dialog.selected_indexes(), [1, 3, 10])

    def test_ordena_por_coluna_e_numero_e_numerico(self):
        table = self.dialog.table
        table.sortItems(1, Qt.SortOrder.DescendingOrder)
        self.assertEqual(self.visible(), [10, 3, 2, 1])
        table.sortItems(2, Qt.SortOrder.AscendingOrder)
        self.assertEqual([table.item(r, 2).text() for r in range(4)], ["Ana", "Caio", "Eva", "Gil"])
        self.assertEqual(self.dialog.selected_indexes(), [1, 2, 3, 10])

    def test_filtro_tem_rotulo(self):
        self.assertIs(self.dialog.filter_label.buddy(), self.dialog.filter_edit)
        self.assertEqual(self.dialog.filter_label.text(), "&Filtrar")


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class JanelaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = conftest.shared_window()

    def setUp(self):
        conftest.reset_window(self.app)

    def run_dialog(self, interact, accept=True):
        from ui.games_dialog import GamesDialog

        def fake_exec(dialog):
            interact(dialog)
            return 1 if accept else 0

        self.app.txt_pgn.setPlainText(PGN)
        with mock.patch.object(GamesDialog, "exec", fake_exec):
            self.app.selecionar_partidas()

    def test_usar_algumas_partidas(self):
        self.run_dialog(lambda d: (d.filter_edit.setText("lisboa"), d.set_visible_checked(False)))
        self.assertEqual(self.app.selected_game_indexes, [2])
        self.assertEqual(self.app.status_lbl.text(), "Seleção: 1 de 3 partidas.")
        self.assertEqual(self.app.games_chip.text(), "Partidas: 1 de 3")

    def test_todas_marcadas_e_sem_selecao(self):
        self.run_dialog(lambda d: None)
        self.assertIsNone(self.app.selected_game_indexes)

    def test_cancelar_nao_muda(self):
        self.app.selected_game_indexes = [1]
        self.run_dialog(lambda d: d.set_visible_checked(True), accept=False)
        self.assertEqual(self.app.selected_game_indexes, [1])


if __name__ == "__main__":
    unittest.main()
