# -*- coding: utf-8 -*-
"""Validar o PGN, escolher partidas e limpar diagramas temporarios.

Mixin do App (pgn_qt_window). Saiu do arquivo unico na Interface Grafica 2.7."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

try:
    from ..ui_messages import plural, problems_from_validation
except ImportError:  # rodando como script: PGN_To_HTML_2 no sys.path
    from ui_messages import plural, problems_from_validation


class GamesMixin:
    def validar_pgn(self):
        texto = self.txt_pgn.toPlainText().strip()
        if not texto:
            self.warn_no_pgn()
            return

        # UI-RF-05 (3.2): a lista vai para o painel Problemas, sem caixa.
        issues = self.backend.validate_pgn(texto)
        self.set_problems(problems_from_validation(issues, texto), self.pgn_line_offset())
        if issues:
            error_count = sum(1 for issue in issues if issue.severity == "error")
            warning_count = len(issues) - error_count
            self.status_lbl.setText(f"Validação: {plural(error_count, 'erro', 'erros')}, {plural(warning_count, 'aviso', 'avisos')}.")
            self.show_problems()
        else:
            self.status_lbl.setText("Validação: nenhum problema encontrado.")
        self.announce(self.status_lbl.text())

    def selecionar_partidas(self):
        texto = self.txt_pgn.toPlainText().strip()
        if not texto:
            self.warn_no_pgn()
            return

        summaries = self.backend.scan_pgn_headers(texto)
        if not summaries:
            QMessageBox.warning(self.window, "Selecionar Partidas", "Nenhuma partida PGN foi encontrada.")
            return

        dialog = QDialog(self.window)
        dialog.setWindowTitle("Selecionar Partidas")
        dialog.resize(860, 520)
        layout = QVBoxLayout(dialog)

        filter_row = QHBoxLayout()
        player_input = QLineEdit()
        player_input.setPlaceholderText("Jogador")
        eco_input = QLineEdit()
        eco_input.setPlaceholderText("ECO")
        result_input = QLineEdit()
        result_input.setPlaceholderText("Resultado")
        filter_row.addWidget(QLabel("Filtros:"))
        filter_row.addWidget(player_input)
        filter_row.addWidget(eco_input)
        filter_row.addWidget(result_input)
        layout.addLayout(filter_row)

        table = QTableWidget(0, 7)
        table.setHorizontalHeaderLabels(["Usar", "#", "Brancas", "Pretas", "ECO", "Resultado", "Evento"])
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        layout.addWidget(table, 1)

        selected = set(self.selected_game_indexes or [summary.index for summary in summaries])
        visible_summaries = []

        def populate():
            nonlocal visible_summaries
            visible_summaries = self.backend.filter_game_summaries(
                summaries,
                player=player_input.text(),
                eco=eco_input.text(),
                result=result_input.text(),
            )
            table.setRowCount(len(visible_summaries))
            for row, summary in enumerate(visible_summaries):
                check_item = QTableWidgetItem()
                check_item.setFlags(
                    Qt.ItemFlag.ItemIsUserCheckable
                    | Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                )
                check_item.setCheckState(
                    Qt.CheckState.Checked if summary.index in selected else Qt.CheckState.Unchecked
                )
                table.setItem(row, 0, check_item)
                values = [
                    str(summary.index),
                    summary.white,
                    summary.black,
                    summary.eco,
                    summary.result,
                    summary.event,
                ]
                for col, value in enumerate(values, start=1):
                    table.setItem(row, col, QTableWidgetItem(value or ""))
            table.resizeColumnsToContents()

        def sync_visible_selection():
            for row, summary in enumerate(visible_summaries):
                item = table.item(row, 0)
                if item and item.checkState() == Qt.CheckState.Checked:
                    selected.add(summary.index)
                else:
                    selected.discard(summary.index)

        def apply_filters():
            sync_visible_selection()
            populate()

        player_input.textChanged.connect(lambda _text: apply_filters())
        eco_input.textChanged.connect(lambda _text: apply_filters())
        result_input.textChanged.connect(lambda _text: apply_filters())

        action_row = QHBoxLayout()
        select_visible_button = QPushButton("Marcar visíveis")
        clear_visible_button = QPushButton("Desmarcar visíveis")
        all_button = QPushButton("Marcar todas")
        none_button = QPushButton("Desmarcar todas")
        action_row.addWidget(select_visible_button)
        action_row.addWidget(clear_visible_button)
        action_row.addWidget(all_button)
        action_row.addWidget(none_button)
        action_row.addStretch(1)
        layout.addLayout(action_row)

        def set_visible_checked(checked):
            for row in range(table.rowCount()):
                item = table.item(row, 0)
                if item:
                    item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            sync_visible_selection()

        select_visible_button.clicked.connect(lambda: set_visible_checked(True))
        clear_visible_button.clicked.connect(lambda: set_visible_checked(False))
        all_button.clicked.connect(lambda: (selected.update(summary.index for summary in summaries), populate()))
        none_button.clicked.connect(lambda: (selected.clear(), populate()))

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        populate()
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        sync_visible_selection()
        self.selected_game_indexes = sorted(selected)
        total = len(summaries)
        chosen = len(self.selected_game_indexes)
        if chosen == total:
            self.selected_game_indexes = None
            self.status_lbl.setText(f"Seleção: todas as {plural(total, 'partida', 'partidas')}.")
        else:
            self.status_lbl.setText(f"Seleção: {chosen} de {plural(total, 'partida', 'partidas')}.")
        self.update_games_chip(total)
        self.update_preview_banner()

    def limpar_cache_diagramas(self):
        diagram_dir = os.path.join(self.session_dir, "Diagrams")
        removed = self.backend.chess_diagrams.clear_diagram_cache(diagram_dir)
        QMessageBox.information(
            self.window,
            "Cache de Diagramas",
            f"{removed} arquivo(s) de cache removido(s) em:\n{diagram_dir}",
        )
        self.status_lbl.setText(f"Cache de diagramas limpo: {removed} arquivo(s).")
