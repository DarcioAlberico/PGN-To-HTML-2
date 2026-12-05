# -*- coding: utf-8 -*-
"""Editores de PGN, HTML e CSS; estado de edicao, temas e confirmacoes (UI-RF-06, UI-RF-09).

Mixin do App (pgn_qt_window). Saiu do arquivo unico na Interface Grafica 2.7."""
import os
import re

from PySide6.QtCore import QUrl
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QCheckBox, QFileDialog, QInputDialog, QMessageBox, QPlainTextEdit

try:
    from .. import preview_html
    from ..ui_messages import error_message
except ImportError:  # rodando como script: PGN_To_HTML_2 no sys.path
    import preview_html
    from ui_messages import error_message
from .widgets import APP_TITLE, _utf16_len
from . import widgets


class EditingMixin:
    def build_selected_preset_css(self):
        return self.backend.load_css_preset(
            self.get_selected_css_preset(),
            diagram_style=self.get_selected_diagram_style(),
            dark_adapt=self.dark_adapt_checkbox.isChecked() if hasattr(self, "dark_adapt_checkbox") else False,
        )

    def _add_dark_adapt_row(self, form):
        """Opcao do livro "Adaptar ao modo escuro do leitor" (5.9, UI-RF-25), abaixo dos comentarios.

        Sem mnemonico: as letras do rotulo ja estao no painel ou nos menus (Alt+E e o Editar)."""
        self.dark_adapt_checkbox = QCheckBox("Adaptar ao modo escuro do leitor")
        self.dark_adapt_checkbox.setToolTip(
            "O livro acompanha o modo escuro do leitor de e-book ou do navegador; não muda a janela")
        self.dark_adapt_checkbox.toggled.connect(self.on_dark_adapt_toggled)
        form.addRow(self.dark_adapt_checkbox)  # as duas colunas: na de campos a janela passava de 1024 px

    def on_dark_adapt_toggled(self, checked):
        """Refaz o CSS do tema com ou sem o bloco escuro, perguntando se o CSS foi editado (1.4)."""
        if not hasattr(self, "txt_css"):
            return
        if self.css_edited() and not self.ask(
            "Refazer o CSS e descartar o CSS editado?",
            "O CSS foi editado à mão. Adaptar ao modo escuro do leitor substitui o CSS pelo do tema escolhido.",
            "Refazer o CSS",
            "Manter meu CSS",
        ):
            self.dark_adapt_checkbox.blockSignals(True)
            self.dark_adapt_checkbox.setChecked(not checked)
            self.dark_adapt_checkbox.blockSignals(False)
            return
        self.set_css_text(self.build_selected_preset_css())
        self.apply_css_changes()
        self.save_user_settings()

    def get_current_css_text(self):
        css_text = self.txt_css.toPlainText()
        return css_text if css_text.strip() else self.build_selected_preset_css()

    def get_effective_diagram_side(self):
        """Lado do tabuleiro do livro gerado; sem livro, o escolhido no painel."""
        if self.conversion_result is not None:
            return self.conversion_result.diagram_side
        return self.get_selected_diagram_side()

    def get_effective_diagram_style(self):
        if self.conversion_result is not None:
            return self.conversion_result.diagram_style
        return self.get_selected_diagram_style()

    def set_css_text(self, css_text):
        self.suspend_css_modified = True
        try:
            self.txt_css.setPlainText(css_text or "")
            self._css_baseline = css_text or ""
        finally:
            self.suspend_css_modified = False

    # ------------------------------------------------------------ estado de edicao (UI-RF-06)

    def html_edited(self):
        """HTML editado a mao depois de gerado (programa pondo texto nao conta)."""
        return self.txt_html.document().isModified()

    def css_edited(self):
        """CSS diferente do que o programa pos (tema escolhido ou CSS do livro gerado)."""
        return self.txt_css.toPlainText() != self._css_baseline

    def pgn_edited(self):
        return self.txt_pgn.document().isModified() and bool(self.txt_pgn.toPlainText().strip())

    def unsaved_edits(self):
        """Edicoes que se perdem ao fechar: PGN, HTML e CSS ainda nao salvos/exportados."""
        edits = []
        if self.pgn_edited():
            edits.append("o PGN")
        if self.html_edited():
            edits.append("o HTML")
        if self.css_edited() and self.txt_css.toPlainText() != self._css_exported:
            edits.append("o CSS")
        return edits

    def update_title(self, *_args):
        name = os.path.basename(self.current_pgn_path) if self.current_pgn_path else ""
        edited = " (editado)" if self.unsaved_edits() else ""
        if name or edited:
            self.window.setWindowTitle(f"{name or 'Sem nome'}{edited} — {APP_TITLE}")
        else:
            self.window.setWindowTitle(APP_TITLE)

    def notice(self, text, focus=None):
        """Aviso que nao precisa de caixa (G3, UI-RF-02): status, anuncio e o foco onde se resolve."""
        self.status_lbl.setText(text)
        self.announce(text)
        if focus is not None:
            focus.setFocus()

    def warn_no_pgn(self):
        self.notice("Abra ou cole um PGN primeiro.", focus=self.txt_pgn)

    def ask(self, title, text, accept, reject):
        """Pergunta com botoes que dizem a acao; o padrao (Enter, Esc) e o que nao perde nada."""
        box = QMessageBox(QMessageBox.Icon.Question, title, text, parent=self.window)
        accept_button = box.addButton(accept, QMessageBox.ButtonRole.AcceptRole)
        reject_button = box.addButton(reject, QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(reject_button)
        box.setEscapeButton(reject_button)
        box.exec()
        return box.clickedButton() is accept_button

    def confirm_close(self):
        edits = self.unsaved_edits()
        if not edits:
            return True
        what = ", ".join(edits[:-1]) + (" e " if len(edits) > 1 else "") + edits[-1]
        return self.ask(
            "Fechar e descartar as edições?",
            f"Você editou {what} e ainda não salvou. Fechar agora descarta essas edições.",
            "Descartar e fechar",
            "Cancelar",
        )

    def on_comments_changed(self, index):
        self._on_css_axis_changed(self.comments_combo, "_comments_index", index)

    def on_css_preset_changed(self, index):
        self._on_css_axis_changed(self.css_preset_combo, "_css_preset_index", index)

    def _on_css_axis_changed(self, combo, attribute, index):
        """Tema ou estilo dos comentarios mudou: troca o CSS, perguntando se ele foi editado (1.4)."""
        if not hasattr(self, "txt_css"):
            return
        previous = getattr(self, attribute, 0)
        if self.css_edited() and not self.ask(
            "Trocar o tema e descartar o CSS editado?",
            "O CSS foi editado à mão. Trocar o tema substitui o CSS pelo do tema escolhido.",
            "Trocar tema",
            "Manter meu CSS",
        ):
            combo.blockSignals(True)
            combo.setCurrentIndex(previous)
            combo.blockSignals(False)
            return
        setattr(self, attribute, index)
        self.set_css_text(self.build_selected_preset_css())
        self.apply_css_changes()
        self.save_user_settings()

    def on_diagram_style_changed(self, _index):
        if not hasattr(self, "txt_css") or self.css_edited():
            return
        self.set_css_text(self.build_selected_preset_css())

    def get_current_html_text(self):
        return self.merge_css_into_html(self.txt_html.toPlainText(), self.get_current_css_text())

    def set_pgn_text(self, text):
        """PGN aberto de arquivo: o texto entra na hora e o realce vem em lotes (UI-RNF-03)."""
        self.pgn_highlighter.begin_progressive()
        try:
            self.txt_pgn.setPlainText(text)
        finally:
            self.pgn_highlighter.continue_progressive()

    def set_html_text(self, html_text):
        css_text = self.extract_css_from_html(html_text)
        if css_text:
            self.set_css_text(css_text)

        formatted_html = self.format_html_for_editor(html_text)
        self._set_highlighting(len(formatted_html or "") <= widgets.HIGHLIGHT_MAX_CHARS)

        self.suspend_html_modified = True
        self.html_highlighter.begin_progressive()  # o texto entra na hora; o realce vem em lotes (UI-RNF-03)
        try:
            self.txt_html.setPlainText(formatted_html or "")
            self.txt_html.document().setModified(False)
        finally:
            self.suspend_html_modified = False
            self.html_highlighter.continue_progressive()
        # setPlainText zera o "editado" sem avisar (modificationChanged nao dispara): os itens de
        # exportacao voltam a nao dizer "(sem as edicoes do HTML)" (7.5).
        if hasattr(self, "update_export_labels"):
            self.update_export_labels()

        self.html_viewer_dirty = True
        if not formatted_html.strip():
            self.html_view.setHtml("<!DOCTYPE html><html><body></body></html>", QUrl())
            self.viewer_status.setText("Prévia vazia: gere o livro (F5).")
            self.populate_game_navigation([])
            return

        self.update_viewer_pending_status()
        self.schedule_html_viewer_update(350)

    def _set_highlighting(self, enabled):
        """Liga ou desliga o realce antes de trocar o texto (desligar depois nao poupa nada)."""
        document = self.txt_html.document() if enabled else None
        if self.html_highlighter.document() is not document:
            self.html_highlighter.setDocument(document)
        self.txt_html.setToolTip("" if enabled else "Documento grande: HTML sem realce de sintaxe, para não travar a janela.")

    def extract_css_from_html(self, html_text):
        return preview_html.extract_css(html_text)

    def merge_css_into_html(self, html_text, css_text):
        return preview_html.merge_css(html_text, css_text)

    def format_html_for_editor(self, html_text):
        return preview_html.format_for_editor(html_text)

    def on_html_modified(self):
        if self.suspend_html_modified:
            return
        self.html_viewer_dirty = True
        self.update_viewer_pending_status()
        self.schedule_html_viewer_update()

    def on_html_editor_clicked(self):
        self.txt_html.setExtraSelections([])
        self.pending_scroll_line = self.get_current_html_line_number()
        self.html_viewer_dirty = True
        if self.is_viewer_tab_active():
            self.refresh_html_viewer_now()
        else:
            self.update_viewer_pending_status()

    def on_css_modified(self):
        if self.suspend_css_modified:
            return
        self.css_apply_timer.start(300)

    def apply_css_changes(self):
        html_text = self.txt_html.toPlainText()
        if not html_text.strip():
            return
        if self._replace_style_block(html_text):
            self.html_viewer_dirty = True
            self.update_viewer_pending_status()
            self.schedule_html_viewer_update(400)
            return

        merged_html = self.format_html_for_editor(
            self.merge_css_into_html(html_text, self.get_current_css_text())
        )
        if merged_html != html_text:
            cursor_pos = self.txt_html.textCursor().position()
            vscroll = self.txt_html.verticalScrollBar().value()
            hscroll = self.txt_html.horizontalScrollBar().value()

            self.suspend_html_modified = True
            try:
                self.txt_html.setPlainText(merged_html)
            finally:
                self.suspend_html_modified = False

            cursor = self.txt_html.textCursor()
            cursor.setPosition(min(cursor_pos, len(merged_html)))
            self.txt_html.setTextCursor(cursor)
            self.txt_html.verticalScrollBar().setValue(vscroll)
            self.txt_html.horizontalScrollBar().setValue(hscroll)

        self.html_viewer_dirty = True
        self.update_viewer_pending_status()
        self.schedule_html_viewer_update(400)

    def _replace_style_block(self, html_text):
        """Troca so o bloco <style> do editor (1.6): o desfazer e a marca de edicao ficam."""
        match = re.search(r"<style\b[^>]*>.*?</style>", html_text, re.IGNORECASE | re.DOTALL)
        if not match:
            return False
        block = f"<style>{self.get_current_css_text()}</style>"
        if match.group(0) == block:
            return True
        document = self.txt_html.document()
        was_modified = document.isModified()
        cursor = QTextCursor(document)
        cursor.setPosition(_utf16_len(html_text[:match.start()]))
        cursor.setPosition(_utf16_len(html_text[:match.end()]), QTextCursor.MoveMode.KeepAnchor)
        self.suspend_html_modified = True
        try:
            cursor.insertText(block)
        finally:
            self.suspend_html_modified = False
        document.setModified(was_modified)
        return True

    def load_css_file(self):
        arq, _ = QFileDialog.getOpenFileName(
            self.window,
            "Abrir CSS",
            self.last_dir,
            "CSS (*.css);;Todos (*.*)",
        )
        if not arq:
            return
        self.remember_file_dir(arq)
        try:
            with open(arq, "r", encoding="utf-8", errors="ignore") as file_obj:
                css_text = file_obj.read()
            self.set_css_text(css_text)
            self._css_baseline = self.build_selected_preset_css()  # CSS de fora conta como editado
            self.update_title()
            self.apply_css_changes()
            self.status_lbl.setText(f"CSS carregado: {os.path.basename(arq)}")
        except Exception as exc:
            self.show_error(error_message("open_css", os.path.basename(arq), exc))

    def save_css_file(self):
        css_text = self.get_current_css_text()
        if not css_text.strip():
            self.notice("Não há CSS para salvar.", focus=self.txt_css)
            return
        arq, _ = QFileDialog.getSaveFileName(
            self.window,
            "Salvar CSS",
            self.initial_file_path("style.css"),
            "CSS (*.css)",
        )
        if not arq:
            return
        self.remember_file_dir(arq)
        try:
            with open(arq, "w", encoding="utf-8") as file_obj:
                file_obj.write(css_text)
            self.status_lbl.setText(f"CSS salvo: {os.path.basename(arq)}")
        except Exception as exc:
            self.show_error(error_message("save_css", os.path.basename(arq), exc))

    def current_editor(self):
        """Editor da aba da Fonte em uso (PGN, HTML ou CSS)."""
        widget = self.left_tabs.currentWidget()
        for editor in (self.txt_pgn, self.txt_html, self.txt_css):
            if widget is not None and widget.isAncestorOf(editor):
                return editor
        return self.txt_pgn

    def go_to_line(self):
        editor = self.current_editor()
        total = editor.document().blockCount()
        line, ok = QInputDialog.getInt(self.window, "Ir para a linha", f"Linha (1 a {total}):",
                                       editor.textCursor().blockNumber() + 1, 1, total)
        if not ok:
            return
        cursor = QTextCursor(editor.document().findBlockByNumber(line - 1))
        editor.setTextCursor(cursor)
        editor.centerCursor()
        editor.setFocus()

    WRAP_EDITORS = (("pgn", "txt_pgn"), ("html", "txt_html"), ("css", "txt_css"))

    def toggle_wrap(self):
        """Quebrar linhas vale para o editor da aba atual e fica salvo por editor (UI-RF-09)."""
        wrap = self.actions["toggle_wrap"].isChecked()
        self.current_editor().setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth if wrap
                                              else QPlainTextEdit.LineWrapMode.NoWrap)
        self.save_user_settings()

    def wrap_editors(self):
        return [name for name, attribute in self.WRAP_EDITORS
                if getattr(self, attribute).lineWrapMode() == QPlainTextEdit.LineWrapMode.WidgetWidth]

    def apply_wrap_editors(self, names):
        for name, attribute in self.WRAP_EDITORS:
            getattr(self, attribute).setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth if name in names
                                                     else QPlainTextEdit.LineWrapMode.NoWrap)
        self.sync_wrap_action()

    def sync_wrap_action(self, *_args):
        """A acao Quebrar linhas mostra o estado do editor da aba atual."""
        if "toggle_wrap" in getattr(self, "actions", {}):
            mode = self.current_editor().lineWrapMode()
            self.actions["toggle_wrap"].setChecked(mode == QPlainTextEdit.LineWrapMode.WidgetWidth)

    def restore_theme_css(self):
        if self.css_edited() and not self.ask(
            "Descartar o CSS editado?", "O CSS volta a ser o do tema e do estilo de comentários escolhidos.",
            "Restaurar o tema", "Manter meu CSS",
        ):
            return
        self.set_css_text(self.build_selected_preset_css())
        self.apply_css_changes()
