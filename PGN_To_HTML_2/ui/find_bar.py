# -*- coding: utf-8 -*-
"""Localizar numa barra embutida embaixo da Fonte (UI-RF-09): "3 de 12", Enter e Shift+Enter
andam, Esc fecha e devolve o foco ao editor. Antes era uma caixa de dialogo sem contagem."""
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QToolButton, QVBoxLayout, QWidget

try:
    from .. import text_find
except ImportError:  # rodando como script: PGN_To_HTML_2 no sys.path
    import text_find


class _FindKeys(QObject):
    """Enter, Shift+Enter e Esc no campo da busca."""

    def __init__(self, app):
        super().__init__(app.window)
        self.app = app

    def eventFilter(self, watched, event):
        if event.type() != QEvent.Type.KeyPress:
            return False
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.app.find_next(backward=bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            return True
        if event.key() == Qt.Key.Key_Escape:
            self.app.close_find()
            return True
        return False


class FindMixin:
    def _build_find_bar(self):
        bar = QFrame()
        bar.setObjectName("find_bar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(4, 4, 4, 4)
        label = QLabel("&Localizar:")
        self.find_edit = QLineEdit()
        self.find_edit.setPlaceholderText("Texto a localizar")
        self.find_edit.setAccessibleName("Localizar no editor")
        label.setBuddy(self.find_edit)
        self.find_count = QLabel("")
        self.find_count.setAccessibleName("Resultado da busca")
        self.find_buttons = []
        # Anterior e Proximo so com a seta (icone recolorido pelo modo, appearance.refresh_icons):
        # com texto, os tres botoes espremiam o campo na coluna estreita da Fonte.
        for text, name, tip, handler in (
            ("", "Resultado anterior", "Resultado anterior (Shift+Enter)", lambda: self.find_next(True)),
            ("", "Próximo resultado", "Próximo resultado (Enter)", lambda: self.find_next(False)),
            ("Fechar", "Fechar a busca", "Fechar a busca (Esc)", self.close_find),
        ):
            button = QToolButton()
            button.setText(text)
            button.setAccessibleName(name)
            button.setToolTip(tip)
            button.clicked.connect(handler)
            self.find_buttons.append(button)
        row.addWidget(label)
        row.addWidget(self.find_edit, 1)
        row.addWidget(self.find_count)
        for button in self.find_buttons:
            row.addWidget(button)
        self._find_keys = _FindKeys(self)
        self.find_edit.installEventFilter(self._find_keys)
        self.find_edit.textEdited.connect(lambda _text: self.run_find())
        bar.hide()
        self.find_bar = bar
        self.find_matches = []
        self._find_anchor = 0
        # A Fonte e a barra juntas no lugar da Fonte no divisor; a previa continua ao lado.
        container = QWidget()
        column = QVBoxLayout(container)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        # Sem replaceWidget: no PySide ele devolve a Fonte ao Python, que a apagava junto com os
        # editores. Por o QTabWidget no layout do container ja o tira do divisor.
        sizes = self.splitter.sizes()
        self.splitter.insertWidget(self.splitter.indexOf(self.left_tabs), container)
        column.addWidget(self.left_tabs, 1)
        column.addWidget(bar)
        self.left_tabs.show()
        self.splitter.setSizes(sizes)

    def find_in_editor(self):
        """Ctrl+F: abre a barra; uma selecao de uma linha vira o texto buscado."""
        editor = self.current_editor()
        cursor = editor.textCursor()
        selected = cursor.selectedText()
        if selected and " " not in selected:
            self.find_edit.setText(selected)
        self._find_anchor = cursor.selectionStart()
        self.find_bar.show()
        self.find_edit.setFocus()
        self.find_edit.selectAll()
        if self.find_edit.text():
            self.run_find()

    def run_find(self):
        """Busca de novo a partir de onde a busca comecou (digitar refina sem pular achados)."""
        self._select_match(self._find_anchor, backward=False)

    def find_next(self, backward=False):
        cursor = self.current_editor().textCursor()
        self._select_match(cursor.selectionStart() if backward else cursor.selectionEnd(), backward)

    def _select_match(self, position, backward):
        editor = self.current_editor()
        self.find_matches = text_find.find_matches(editor.toPlainText(), self.find_edit.text())
        index = text_find.next_index(self.find_matches, position, backward)
        self._mark_invalid(bool(self.find_edit.text()) and index is None)
        if index is not None:
            start, end = self.find_matches[index]
            cursor = editor.textCursor()
            cursor.setPosition(start)
            cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            editor.setTextCursor(cursor)
            editor.ensureCursorVisible()
        label = text_find.match_label(index, len(self.find_matches)) if self.find_edit.text() else ""
        self.find_count.setText(label)
        if label:
            self.announce(label)

    def _mark_invalid(self, invalid):
        self.find_edit.setProperty("invalid", "true" if invalid else "false")
        self.find_edit.style().unpolish(self.find_edit)
        self.find_edit.style().polish(self.find_edit)

    def close_find(self):
        self.find_bar.hide()
        self.current_editor().setFocus()
