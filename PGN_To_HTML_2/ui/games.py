# -*- coding: utf-8 -*-
"""Validar o PGN, escolher partidas e limpar diagramas temporarios.

Mixin do App (pgn_qt_window). Saiu do arquivo unico na Interface Grafica 2.7."""
import os

from PySide6.QtWidgets import QDialog, QMessageBox

try:
    from ..ui_messages import plural, problems_from_validation
except ImportError:  # rodando como script: PGN_To_HTML_2 no sys.path
    from ui_messages import plural, problems_from_validation
from .games_dialog import GamesDialog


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
            QMessageBox.warning(self.window, "Escolher partidas", "Nenhuma partida foi encontrada no PGN.")
            return

        selected = set(self.selected_game_indexes or [summary.index for summary in summaries])
        dialog = GamesDialog(summaries, selected, self.window)  # 3.6, UI-RF-13
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        chosen_indexes = dialog.selected_indexes()
        dialog.deleteLater()
        if not accepted:
            return

        self.selected_game_indexes = chosen_indexes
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
