# -*- coding: utf-8 -*-
"""Painel Problemas (Interface Grafica 3.2, UI-RF-05).

Erros e avisos da validacao e da geracao numa tabela (gravidade, local,
problema), num dock inferior. Ativar um item leva o cursor ao lugar do PGN:
a linha do lance citado, ou a linha em que a partida comeca (3.1). Um chip na
barra de status conta os problemas e abre o painel; as linhas com problema
ficam sublinhadas no editor. Editar o PGN deixa a lista "pode estar
desatualizada" ate a proxima validacao ou geracao.

Mixin do App (pgn_qt_window).
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDockWidget,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

try:
    from ..ui_messages import plural
except ImportError:  # rodando como script: PGN_To_HTML_2 no sys.path
    from ui_messages import plural


class ProblemsMixin:
    def _build_problems_dock(self):
        self.problems = []
        self._problem_offset = 0
        self.problems_dock = QDockWidget("Problemas", self.window)
        self.problems_dock.setObjectName("problems_dock")
        self.problems_dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.problems_dock.setAllowedAreas(Qt.DockWidgetArea.BottomDockWidgetArea)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(8, 4, 8, 8)
        self.problems_stale_label = QLabel("A lista pode estar desatualizada: o PGN mudou depois dela.")
        self.problems_stale_label.hide()
        layout.addWidget(self.problems_stale_label)
        table = QTableWidget(0, 3)
        table.setHorizontalHeaderLabels(["Gravidade", "Local", "Problema"])
        table.setAccessibleName("Problemas")
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.verticalHeader().hide()
        table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        table.itemActivated.connect(lambda item: self.activate_problem(item.row()))  # Enter e duplo clique
        layout.addWidget(table)
        self.problems_table = table
        self.problems_dock.setWidget(content)
        self.window.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.problems_dock)
        self.problems_dock.hide()

        self.problems_chip = QPushButton()
        self.problems_chip.setFlat(True)
        self.problems_chip.clicked.connect(self.show_problems)
        self.problems_chip.hide()
        self.window.statusBar().insertPermanentWidget(0, self.problems_chip)
        self.txt_pgn.textChanged.connect(self.on_pgn_changed_for_problems)

    def pgn_line_offset(self):
        """Linhas em branco no inicio do editor: a validacao e a geracao recebem o texto sem elas."""
        text = self.txt_pgn.toPlainText()
        return text[:len(text) - len(text.lstrip())].count("\n")

    def set_problems(self, problems, offset=0):
        self.problems = list(problems)
        self._problem_offset = offset
        table = self.problems_table
        table.setRowCount(len(self.problems))
        for row, problem in enumerate(self.problems):
            location = problem.location
            if problem.line:
                location = location.replace(f"linha {problem.line}", f"linha {problem.line + offset}")
            for column, text in enumerate((problem.severity_label, location, problem.text)):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                table.setItem(row, column, item)
        table.resizeColumnToContents(0)
        table.resizeColumnToContents(1)
        self.problems_stale_label.hide()
        self.mark_problem_lines()
        self.update_problems_chip()

    def update_problems_chip(self):
        errors = sum(1 for problem in self.problems if problem.severity == "error")
        warnings = len(self.problems) - errors
        parts = [plural(errors, "erro", "erros")] if errors else []
        if warnings:
            parts.append(plural(warnings, "aviso", "avisos"))
        if not parts:
            self.problems_chip.hide()
            return
        summary = ", ".join(parts)
        self.problems_chip.setText("⚠ " + summary)
        self.problems_chip.setAccessibleName(f"{summary}. Abrir a lista de problemas")
        self.problems_chip.setToolTip("Abrir a lista de problemas (Ctrl+4)")
        self.problems_chip.show()

    def show_problems(self, focus=True):
        self.problems_dock.show()
        self.problems_dock.raise_()
        if self.problems_table.rowCount():
            self.problems_table.setCurrentCell(0, 0)
        if focus:
            self.problems_table.setFocus()

    def focus_problems(self):
        self.show_problems()

    def activate_problem(self, row):
        """Leva o cursor do editor de PGN a linha do problema (ou do inicio da partida)."""
        problem = self.problems[row]
        if not problem.line:
            return
        self.left_tabs.setCurrentWidget(self.txt_pgn.parentWidget())
        block = self.txt_pgn.document().findBlockByNumber(problem.line + self._problem_offset - 1)
        if not block.isValid():
            return
        self.txt_pgn.setTextCursor(QTextCursor(block))
        self.txt_pgn.centerCursor()
        self.txt_pgn.setFocus()

    def mark_problem_lines(self):
        """Sublinhado ondulado nas linhas com problema (vermelho para erro, ambar para aviso)."""
        selections = []
        colors = self.ui_scheme  # modo de cor atual (G4)
        for problem in self.problems:
            if not problem.line:
                continue
            block = self.txt_pgn.document().findBlockByNumber(problem.line + self._problem_offset - 1)
            if not block.isValid():
                continue
            selection = QTextEdit.ExtraSelection()
            cursor = QTextCursor(block)
            cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
            selection.cursor = cursor
            selection.format.setUnderlineStyle(QTextCharFormat.UnderlineStyle.WaveUnderline)
            color = colors["danger.fg"] if problem.severity == "error" else colors["warning.fg"]
            selection.format.setUnderlineColor(QColor(color))
            selections.append(selection)
        self.txt_pgn.setExtraSelections(selections)
        marks = {}
        for problem in self.problems:
            if problem.line:
                line = problem.line + self._problem_offset - 1
                if marks.get(line, ("warning",))[0] != "error":  # erro vence aviso na mesma linha
                    marks[line] = (problem.severity, f"{problem.severity_label}: {problem.text}")
        self.txt_pgn.set_line_marks(marks)

    def on_pgn_changed_for_problems(self):
        if self.problems and self.problems_stale_label.isHidden():
            self.problems_stale_label.show()
            self.txt_pgn.setExtraSelections([])  # as linhas podem ter mudado
            self.txt_pgn.set_line_marks({})
