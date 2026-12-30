# -*- coding: utf-8 -*-
"""Dialogo "Escolher partidas" (Interface Grafica 3.6, UI-RF-13).

Um filtro so, tabela ordenavel por coluna, Espaco marca a linha atual,
contagem "Mostrando N de M · K marcadas" e o botao "Usar K partidas", que
fica desligado sem nenhuma marcada (a contagem diz por que). Filtrar so
esconde linhas: partidas escondidas continuam marcadas ou nao.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

try:
    from .. import games_filter
except ImportError:  # rodando como script: PGN_To_HTML_2 no sys.path
    import games_filter

COLUMNS = ("Usar", "#", "Brancas", "Pretas", "ECO", "Resultado", "Evento")


class GamesTable(QTableWidget):
    """Tabela em que Espaco marca ou desmarca a partida da linha atual, em qualquer coluna."""

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Space and self.currentRow() >= 0:
            item = self.item(self.currentRow(), 0)
            item.setCheckState(Qt.CheckState.Unchecked if item.checkState() == Qt.CheckState.Checked
                               else Qt.CheckState.Checked)
            return
        super().keyPressEvent(event)


class NumberItem(QTableWidgetItem):
    """Numero da partida ordenado como numero (10 depois de 3)."""

    def __lt__(self, other):
        return int(self.text()) < int(other.text())


class GamesDialog(QDialog):
    def __init__(self, summaries, selected, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Escolher partidas")
        self.resize(860, 520)
        self.summaries = list(summaries)
        layout = QVBoxLayout(self)

        filter_row = QHBoxLayout()
        self.filter_label = QLabel("&Filtrar")
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("jogador, evento, ECO ou resultado")
        self.filter_label.setBuddy(self.filter_edit)
        filter_row.addWidget(self.filter_label)
        filter_row.addWidget(self.filter_edit, 1)
        layout.addLayout(filter_row)

        self.table = GamesTable(len(self.summaries), len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setAccessibleName("Partidas")
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        for row, summary in enumerate(self.summaries):
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            check.setCheckState(Qt.CheckState.Checked if summary.index in selected else Qt.CheckState.Unchecked)
            self.table.setItem(row, 0, check)
            self.table.setItem(row, 1, NumberItem(str(summary.index)))
            for column, value in enumerate((summary.white, summary.black, summary.eco, summary.result, summary.event),
                                           start=2):
                self.table.setItem(row, column, QTableWidgetItem(value or ""))
        self.table.resizeColumnsToContents()
        self.table.setSortingEnabled(True)
        layout.addWidget(self.table, 1)

        actions = QHBoxLayout()
        mark = QPushButton("Marcar visíveis")
        mark.clicked.connect(lambda: self.set_visible_checked(True))
        unmark = QPushButton("Desmarcar visíveis")
        unmark.clicked.connect(lambda: self.set_visible_checked(False))
        actions.addWidget(mark)
        actions.addWidget(unmark)
        actions.addStretch(1)
        self.count_label = QLabel()
        actions.addWidget(self.count_label)
        layout.addLayout(actions)

        buttons = QDialogButtonBox()
        self.accept_button = buttons.addButton("Usar partidas", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.filter_edit.textChanged.connect(self.apply_filter)
        self.table.itemChanged.connect(lambda _item: self.update_count())
        self.update_count()

    def _rows(self):
        """(linha, numero da partida) na ordem atual da tabela."""
        return [(row, int(self.table.item(row, 1).text())) for row in range(self.table.rowCount())]

    def apply_filter(self, text):
        keep = {summary.index for summary in games_filter.filter_games(self.summaries, text)}
        for row, index in self._rows():
            self.table.setRowHidden(row, index not in keep)
        self.update_count()

    def set_visible_checked(self, checked):
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        self.table.blockSignals(True)  # contar uma vez no fim, nao a cada linha marcada
        try:
            for row, _index in self._rows():
                if not self.table.isRowHidden(row):
                    self.table.item(row, 0).setCheckState(state)
        finally:
            self.table.blockSignals(False)
        self.table.viewport().update()
        self.update_count()

    def selected_indexes(self):
        return sorted(index for row, index in self._rows()
                      if self.table.item(row, 0).checkState() == Qt.CheckState.Checked)

    def update_count(self):
        marked = len(self.selected_indexes())
        visible = sum(1 for row, _index in self._rows() if not self.table.isRowHidden(row))
        self.count_label.setText(games_filter.selection_summary(visible, len(self.summaries), marked))
        self.accept_button.setText(games_filter.accept_label(marked))
        self.accept_button.setEnabled(marked > 0)
