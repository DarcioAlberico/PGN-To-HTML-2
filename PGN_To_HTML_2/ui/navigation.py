# -*- coding: utf-8 -*-
"""Foco: regioes (F6), Ctrl+1/2/3 e anuncios ao leitor de tela (UI-RF-03, UI-RF-15).

Mixin do App (pgn_qt_window). Saiu do arquivo unico na Interface Grafica 2.7."""
from PySide6.QtWidgets import QApplication, QMessageBox

try:
    from .. import a11y, ui_actions
except ImportError:  # rodando como script: PGN_To_HTML_2 no sys.path
    import a11y
    import ui_actions
from .widgets import APP_TITLE


class NavigationMixin:
    def quit_window(self):
        self.window.close()

    def focus_book_panel(self):
        self.book_panel.show()
        self._panel_forced = True
        self._panel_user_closed = False
        self.toolbar_show_panel.setVisible(False)
        self.book_title_edit.setFocus()

    def focus_source(self):
        self.current_editor().setFocus()

    def focus_preview(self):
        if self.preview_placement == "tab":
            self.left_tabs.setCurrentWidget(self.viewer_tab)
        self.html_view.setFocus()

    def show_shortcuts(self):
        rows = "\n".join(f"{action}: {keys}" for _menu, action, keys in ui_actions.shortcut_rows())
        QMessageBox.information(self.window, "Atalhos de teclado", rows)

    def show_about(self):
        QMessageBox.about(self.window, "Sobre", f"{APP_TITLE}\n\nConverte partidas PGN em livro (HTML, EPUB, DOCX e PDF).")

    # ------------------------------------------------------------ regioes e anuncios (2.5)

    def announce(self, text, assertive=False):
        a11y.announce(self.window, text, assertive)

    def regions(self):
        """Regioes da janela para F6, na ordem de leitura: (nome, conteiner, foco padrao)."""
        found = []
        if not self.book_panel.isHidden():
            found.append(("livro", self.book_panel, self.book_title_edit))
        found.append(("fonte", self.left_tabs, self.current_editor()))
        if self.preview_placement == "side":
            found.append(("previa", self.viewer_tab, self.html_view))
        if not self.problems_dock.isHidden():
            found.append(("problemas", self.problems_dock, self.problems_table))
        return found

    def _region_of(self, widget):
        for index, (name, container, _default) in enumerate(self.regions()):
            if widget is not None and (widget is container or container.isAncestorOf(widget)):
                return index, name
        return -1, None

    def remember_focus(self, _old, new):
        _index, name = self._region_of(new)
        if name is not None:
            self._region_focus[name] = new

    def region_target(self, step):
        regions = self.regions()
        index, _name = self._region_of(QApplication.focusWidget())
        name, container, default = regions[(index + step) % len(regions)]
        remembered = self._region_focus.get(name)
        if remembered is not None and container.isAncestorOf(remembered):
            return remembered
        return default

    def focus_next_region(self):
        self._move_region(+1)

    def focus_prev_region(self):
        self._move_region(-1)

    def _move_region(self, step):
        # O foco de cada regiao e guardado ao sair dela pelo F6. Nao usa QApplication.focusChanged:
        # ligado a janela, ele dispara no encerramento sobre widgets ja destruidos (falha de segmentacao).
        current = QApplication.focusWidget()
        target = self.region_target(step)
        self.remember_focus(None, current)
        target.setFocus()
