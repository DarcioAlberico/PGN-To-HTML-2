# -*- coding: utf-8 -*-
"""Validar o PGN, escolher partidas e limpar diagramas temporarios.

Mixin do App (pgn_qt_window). Saiu do arquivo unico na Interface Grafica 2.7."""
import os

from PySide6.QtWidgets import QDialog

try:
    from ..ui_messages import count_games, plural, problems_from_validation
except ImportError:  # rodando como script: PGN_To_HTML_2 no sys.path
    from ui_messages import count_games, plural, problems_from_validation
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

    def set_game_selection(self, indexes, total):
        """Partidas escolhidas e quantas o PGN tinha na escolha (7.3: se mudar, a escolha cai)."""
        self.selected_game_indexes = indexes
        self._selection_total = total

    def check_game_count(self):
        """Editar o PGN ate mudar o numero de partidas desfaz a escolha, com aviso (UI-RF-10, R1-12)."""
        if self.selected_game_indexes is None:
            return
        before = getattr(self, "_selection_total", None)
        now = count_games(self.txt_pgn.toPlainText())
        if before is not None and now != before:
            self.selected_game_indexes = None
            self.update_games_chip()
            self.notice(f"A escolha de partidas foi desfeita: o PGN passou de {before} para {now} partidas.")

    def selecionar_partidas(self):
        texto = self.txt_pgn.toPlainText().strip()
        if not texto:
            self.warn_no_pgn()
            return

        summaries = self.backend.scan_pgn_headers(texto)
        if not summaries:
            self.notice("Nenhuma partida foi encontrada no PGN.", focus=self.txt_pgn)
            return

        selected = set(self.selected_game_indexes or [summary.index for summary in summaries])
        dialog = GamesDialog(summaries, selected, self.window)  # 3.6, UI-RF-13
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        chosen_indexes = dialog.selected_indexes()
        dialog.deleteLater()
        if not accepted:
            return

        # O mesmo criterio de check_game_count: com outro, qualquer edicao parecia mudar o numero.
        self.set_game_selection(chosen_indexes, total=count_games(texto))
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
        assets = self.conversion_result.diagram_assets if self.conversion_result is not None else ()
        in_use = {os.path.basename(path) for asset in assets for path in (asset.svg_path, asset.png_path)}
        removed = self.backend.chess_diagrams.clear_diagram_cache(diagram_dir, keep=in_use)
        self.notice(f"Diagramas temporários limpos: {plural(removed, 'arquivo', 'arquivos')}.")
