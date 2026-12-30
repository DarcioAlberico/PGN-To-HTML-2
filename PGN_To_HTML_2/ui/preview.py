# -*- coding: utf-8 -*-
"""Previa do livro: carga, sincronizacao com o HTML, estados e largura (UI-RF-12).

Mixin do App (pgn_qt_window). Saiu do arquivo unico na Interface Grafica 2.7."""
import os
import re

from datetime import datetime
from PySide6.QtCore import QUrl
from PySide6.QtGui import QColor, QTextCursor, QTextFormat
from PySide6.QtWidgets import QApplication, QTextEdit

try:
    from .. import preview_html, text_find, ui_actions
    from ..safe_write import write_text
except ImportError:  # rodando como script: PGN_To_HTML_2 no sys.path
    import preview_html
    import text_find
    import ui_actions
    from safe_write import write_text

SET_HTML_MAX_CHARS = 400_000  # ate 3 bytes por caractere na URL, com folga


class PreviewMixin:
    def on_left_tab_changed(self, _index):
        if self.is_viewer_tab_active() and self.html_viewer_dirty:
            self.update_viewer_pending_status()
            self.schedule_html_viewer_update(250)

    def populate_game_navigation(self, summaries=None):
        if not hasattr(self, "game_nav_combo"):
            return

        current_anchor = self.game_nav_combo.currentData() if self.game_nav_combo.count() else ""
        self.suspend_game_nav_change = True
        try:
            self.game_nav_combo.clear()
            self.game_nav_combo.addItem("Todas", "")
            for summary in summaries or []:
                label = f"{summary.index}. {summary.title}"
                self.game_nav_combo.addItem(label, summary.anchor)
            if current_anchor:
                index = self.game_nav_combo.findData(current_anchor)
                if index >= 0:
                    self.game_nav_combo.setCurrentIndex(index)
        finally:
            self.suspend_game_nav_change = False

    def on_game_nav_changed(self, _index):
        if self.suspend_game_nav_change:
            return
        anchor = self.game_nav_combo.currentData()
        if not anchor:
            self.pending_scroll_anchor = None
            return

        self.pending_scroll_anchor = anchor
        line_number = self.find_html_line_for_anchor(anchor)
        if line_number is not None:
            self.pending_scroll_line = line_number  # as proximas atualizacoes continuam nesta partida
            block = self.txt_html.document().findBlockByNumber(line_number - 1)
            if block.isValid():
                cursor = QTextCursor(block)
                self.txt_html.setTextCursor(cursor)
        if self.is_viewer_tab_active():
            self.refresh_html_viewer_now()

    def on_viewer_mode_changed(self, _index):
        self.html_viewer_dirty = True
        self.update_viewer_pending_status()
        if self.is_viewer_tab_active():
            self.refresh_html_viewer_now()

    def on_viewer_zoom_changed(self, _index):
        factor = self.viewer_zoom_combo.currentData()
        try:
            self.html_view.setZoomFactor(float(factor))
        except (TypeError, ValueError):
            self.html_view.setZoomFactor(1.0)

    def on_auto_viewer_toggle(self, _checked):
        self.update_viewer_pending_status()
        self.html_viewer_timer.stop()
        if self.auto_viewer_checkbox.isChecked() and self.html_viewer_dirty and self.is_viewer_tab_active():
            self.schedule_html_viewer_update(250)

    def schedule_html_viewer_update(self, delay_ms=900):
        if not self.should_auto_refresh_viewer():
            return
        self.html_viewer_timer.start(delay_ms)

    def refresh_html_viewer_now(self):
        self.html_viewer_timer.stop()
        self.refresh_html_viewer()

    def refresh_full_html_viewer(self):
        self.html_viewer_timer.stop()
        self.force_full_viewer_load = True
        self.refresh_html_viewer()

    def is_viewer_tab_active(self):
        """A previa esta a vista: ao lado da fonte, ou na aba selecionada em tela estreita."""
        if not hasattr(self, "viewer_tab"):
            return False
        if getattr(self, "preview_placement", "side") == "side":
            return True
        return self.left_tabs.currentWidget() is self.viewer_tab

    def is_large_html_document(self):
        return preview_html.is_large(self.txt_html.toPlainText(), self.txt_html.document().blockCount())

    def should_auto_refresh_viewer(self):
        return self.auto_viewer_checkbox.isChecked() and self.is_viewer_tab_active() and not self.is_large_html_document()

    def update_viewer_pending_status(self):
        if self.is_large_html_document():
            self.viewer_status.setText(
                "Prévia pendente. Documento grande: Atualizar mostra a seção atual; "
                "Mostrar o documento inteiro mostra tudo."
            )
        elif not self.auto_viewer_checkbox.isChecked():
            self.viewer_status.setText("Prévia pendente. A atualização automática está desligada: use Atualizar.")
        else:
            self.viewer_status.setText("Prévia pendente…")

    def get_html_insert_offset(self):
        """Posicao do cursor no texto Python (o Qt conta em UTF-16: um emoji vale 2)."""
        return text_find.from_utf16(self.txt_html.toPlainText(), self.txt_html.textCursor().position())

    def get_current_html_line_number(self):
        return self.txt_html.textCursor().blockNumber() + 1

    def _inject_viewer_helper_style(self, html_text):
        mode = self.viewer_mode_combo.currentData() if hasattr(self, "viewer_mode_combo") else "normal"
        return preview_html.inject_helper_style(html_text, mode, desk=self.ui_scheme["preview.desk"],
                                                 outline=self.ui_scheme["preview.sync.outline"])

    def _inject_source_line_markers(self, html_text):
        return preview_html.inject_source_line_markers(html_text)

    def find_html_line_for_anchor(self, anchor):
        return preview_html.find_line_for_anchor(self.txt_html.toPlainText(), anchor)

    def _rewrite_viewer_font_urls(self, html_text):
        diagrams = self.backend.chess_diagrams
        return preview_html.rewrite_font_urls(html_text, diagrams.font_dir(), diagrams.get_support_file_media_type)

    def _rewrite_viewer_diagram_urls(self, html_text):
        assets = self.conversion_result.diagram_assets if self.conversion_result is not None else ()
        return preview_html.rewrite_diagram_urls(html_text, assets)

    def _split_html_body(self, html_text):
        return preview_html.split_body(html_text)

    def build_viewer_html(self, html_text, force_full_document=False):
        diagrams = self.backend.chess_diagrams
        return preview_html.build_viewer_html(
            html_text,
            mode=self.viewer_mode_combo.currentData() if hasattr(self, "viewer_mode_combo") else "normal",
            large=self.is_large_html_document(),
            cursor=self.get_html_insert_offset(),
            force_full=force_full_document,
            font_dir=diagrams.font_dir(),
            media_type_for=diagrams.get_support_file_media_type,
            assets=self.conversion_result.diagram_assets if self.conversion_result is not None else (),
        )

    def refresh_html_viewer(self):
        html_text = self.txt_html.toPlainText().strip()
        if not html_text:
            self.html_view.setHtml("<!DOCTYPE html><html><body></body></html>", QUrl())
            self.html_viewer_dirty = False
            self.viewer_status.setText("Prévia vazia: gere o livro (F5).")
            return

        if self.force_full_viewer_load:
            self.viewer_status.setText("Mostrando o documento inteiro…")
        else:
            self.viewer_status.setText("Atualizando a prévia…")
        try:
            viewer_html, viewer_mode = self.build_viewer_html(
                html_text,
                force_full_document=self.force_full_viewer_load,
            )
            self.viewer_last_mode = viewer_mode
            base_url = QUrl.fromLocalFile(os.path.join(os.path.abspath(self.session_dir), ""))
            self.on_viewer_zoom_changed(self.viewer_zoom_combo.currentIndex())
            self._load_viewer_html(viewer_html, base_url)
        except Exception as exc:
            self.viewer_status.setText(f"Não foi possível mostrar a prévia: {exc}")
        finally:
            self.force_full_viewer_load = False

    def _load_viewer_html(self, viewer_html, base_url):
        """setHtml passa a pagina numa URL, que o Chromium limita a 2 MB ja codificados: com uns 45
        diagramas a previa falhava. Pagina grande vai para um arquivo da pasta da sessao."""
        if len(viewer_html) <= SET_HTML_MAX_CHARS:
            self.html_view.setHtml(viewer_html, base_url)
            return
        path = os.path.join(self.session_dir, "previa.html")
        write_text(path, viewer_html)
        self.html_view.load(QUrl.fromLocalFile(path))

    def on_html_viewer_load_finished(self, ok):
        proxy = self.html_view.focusProxy()  # widget interno do Chromium, criado na primeira carga
        if proxy is not None and not proxy.accessibleName():
            proxy.setAccessibleName("Prévia do livro")
        self._preview_failed = not ok
        self.update_preview_banner()
        if not ok:
            self.viewer_status.setText("Não foi possível mostrar a prévia.")
            return
        self.html_view.install_click_bridge()
        self.html_viewer_dirty = False
        status = f"Prévia atualizada às {datetime.now().strftime('%H:%M:%S')}"
        if self.viewer_last_mode == "parcial":
            status += " · só a seção atual (documento grande)"
        self.viewer_status.setText(status)
        self.full_viewer_button.setVisible(self.viewer_last_mode == "parcial")
        if self.pending_scroll_line is not None:
            self.scroll_viewer_to_source_line(self.pending_scroll_line)
        if self.pending_scroll_anchor is not None:
            self.scroll_viewer_to_anchor(self.pending_scroll_anchor)
            self.pending_scroll_anchor = None  # uma vez so: depois disso vale a linha do cursor

    def on_viewer_context_line(self, line_number):
        self._preview_context_line = line_number

    def fill_preview_menu(self, menu):
        """Menu de contexto da previa (2.4): inserir diagrama depois do lance e mostrar no HTML."""
        line = self._preview_context_line or self.pending_scroll_line
        usable = bool(line) and bool(self.txt_html.toPlainText().strip())
        menu.addSeparator()
        insert = menu.addAction("Inserir diagrama depois deste lance")
        insert.setEnabled(usable)
        insert.triggered.connect(lambda: self.insert_diagram_after_line(line))
        show = menu.addAction("Mostrar no HTML")
        show.setEnabled(usable)
        show.triggered.connect(lambda: self.show_in_html(line))

    def insert_diagram_after_line(self, line_number):
        """Diagrama no fim da linha do HTML que corresponde ao lance; a aba da fonte nao muda."""
        block = self.txt_html.document().findBlockByNumber(line_number - 1)
        if not block.isValid():
            return
        cursor = QTextCursor(block)
        cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        self.txt_html.setTextCursor(cursor)
        self.gerar_diagrama_no_html()

    def show_in_html(self, line_number):
        self.left_tabs.setCurrentWidget(self.html_tab)
        self.highlight_html_line(line_number)
        self.txt_html.setFocus()

    def on_html_viewer_line_click(self, line_number):
        self.highlight_html_line(line_number)
        self.txt_html.setFocus()

    def scroll_viewer_to_source_line(self, line_number):
        script = f"""
(() => {{
    const wanted = {int(line_number)};
    let target = document.querySelector(`[data-source-line="${int(line_number)}"]`);
    if (!target) {{
        const elements = Array.from(document.querySelectorAll('[data-source-line]'));
        let best = null;
        let bestDistance = Infinity;
        for (const candidate of elements) {{
            const value = parseInt(candidate.getAttribute('data-source-line'), 10);
            if (!Number.isFinite(value)) continue;
            const distance = Math.abs(value - wanted);
            if (distance < bestDistance) {{
                best = candidate;
                bestDistance = distance;
            }}
        }}
        target = best;
    }}
    const previous = document.querySelector('[data-source-selected="1"]');
    if (previous) previous.removeAttribute('data-source-selected');
    if (!target) return null;
    target.setAttribute('data-source-selected', '1');
    target.scrollIntoView({{ block: 'center', inline: 'nearest', behavior: 'auto' }});
    return parseInt(target.getAttribute('data-source-line'), 10) || null;
}})();
"""
        self.html_view.page().runJavaScript(script, self._on_scroll_viewer_result)

    def scroll_viewer_to_anchor(self, anchor):
        # Hifen no fim da classe: o padrao antigo tinha barra dupla em string crua (faixa invalida).
        safe_anchor = re.sub(r"[^A-Za-z0-9_:.-]", "", anchor or "")
        if not safe_anchor:
            return
        script = f"""
(() => {{
    const target = document.getElementById("{safe_anchor}");
    if (!target) return false;
    const previous = document.querySelector('[data-source-selected="1"]');
    if (previous) previous.removeAttribute('data-source-selected');
    target.setAttribute('data-source-selected', '1');
    target.scrollIntoView({{ block: 'start', inline: 'nearest', behavior: 'auto' }});
    return true;
}})();
"""
        self.html_view.page().runJavaScript(script)

    def _on_scroll_viewer_result(self, result):
        if result is None:
            return
        try:
            self.pending_scroll_line = int(result)
        except (TypeError, ValueError):
            return

    def highlight_html_line(self, line_number):
        total_lines = self.txt_html.document().blockCount()
        line_number = max(1, min(line_number, total_lines))
        block = self.txt_html.document().findBlockByNumber(line_number - 1)
        if not block.isValid():
            return

        cursor = QTextCursor(block)
        cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
        selection = QTextEdit.ExtraSelection()
        selection.cursor = cursor
        selection.format.setBackground(QColor(self.ui_scheme["editor.line.sync"]))
        selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        self.txt_html.setExtraSelections([selection])
        self.txt_html.setTextCursor(cursor)
        self.txt_html.centerCursor()
        self.pending_scroll_line = line_number
        self.viewer_status.setText(
            f"Prévia atualizada às {datetime.now().strftime('%H:%M:%S')} · linha {line_number} do HTML"
        )

    # ------------------------------------------------------------ estados da previa (2.3)

    def generation_inputs(self):
        """O que entra na geracao e so vale na proxima (comparado por ui_actions.stale_reasons)."""
        selection = self.selected_game_indexes
        return {
            "pgn": self.txt_pgn.toPlainText().strip(),
            "games": tuple(selection) if selection is not None else None,
            "book_title": self.get_book_title(),
            "book_author": self.book_author_edit.text().strip(),
            "book_footer": self.book_footer_edit.text().strip(),
            "diagram_style": self.get_selected_diagram_style(),
            "diagram_side": self.get_selected_diagram_side(),
            "content": self.get_selected_exercise_mode(),
            "book_index": self.book_index_combo.currentData(),
            "page_size": self.page_size_combo.currentData(),
            "inline_comment_max": self.inline_limit_spin.value(),
            "engine": (self.engine_enabled_checkbox.isChecked(), self.engine_path_edit.text().strip(),
                       self.engine_depth_spin.value()),
        }

    def _show_banner(self, text, button=None, action=None):
        if text != self.preview_banner_label.text() or self.preview_banner.isHidden():
            self.announce(text)
        self.preview_banner_label.setText(text)
        self.preview_banner_button.setVisible(button is not None)
        self.preview_banner_button.setText(button or "")
        self._banner_action = action
        self.preview_banner.show()

    def update_preview_banner(self, *_args):
        """Uma faixa so, por prioridade: gerando > falha > desatualizada > vazia."""
        if not hasattr(self, "preview_banner"):
            return
        has_book = bool(self.txt_html.toPlainText().strip())
        reasons = ui_actions.stale_reasons(self.generation_inputs(), self._generated_inputs) if has_book else []
        if self._generating:
            self._show_banner("Gerando o livro… A prévia mostra a versão anterior." if has_book else "Gerando o livro…")
        elif self._preview_failed and has_book:
            self._show_banner("Não foi possível mostrar a prévia.", "Tentar de novo", self.refresh_html_viewer_now)
        elif reasons:
            self._show_banner(ui_actions.stale_sentence(reasons), "Gerar livro", self.on_generate)
        elif not has_book:
            self._show_banner("O livro aparece aqui depois de Gerar livro (F5).")
        else:
            self.preview_banner.hide()
            self._banner_action = None

    # ------------------------------------------------------------ largura da janela (§4.2)

    SPLIT_SHARES = {"split_source": 0.75, "split_preview": 0.25, "split_even": 0.5}

    def split_source(self):
        self._split("split_source")

    def split_preview(self):
        self._split("split_preview")

    def split_even(self):
        self._split("split_even")

    def _split(self, action_id):
        """Divisor pelo menu (UI-RF-03, 2.5.7): a parte da Fonte na largura do divisor."""
        if self.preview_placement != "side":
            self.notice("A prévia está numa aba da Fonte (janela estreita): não há divisor.")
            return
        total = sum(self.splitter.sizes())
        source = round(total * self.SPLIT_SHARES[action_id])
        self.splitter.setSizes([source, total - source])

    def set_preview_placement(self, placement):
        """'side': previa ao lado da Fonte; 'tab': previa como aba da Fonte (tela estreita).
        O foco que estava na previa continua nela (3.2.2)."""
        if placement == self.preview_placement:
            return
        focus = QApplication.focusWidget()
        had_focus = focus is not None and self.viewer_tab.isAncestorOf(focus)
        if placement == "tab":
            self.left_tabs.addTab(self.viewer_tab, "Prévia")
        else:
            self.left_tabs.removeTab(self.left_tabs.indexOf(self.viewer_tab))
            self.splitter.addWidget(self.viewer_tab)
            self.viewer_tab.show()
        self.preview_placement = placement
        if had_focus:
            self.focus_preview()

    def on_window_resized(self, width):
        """Faixas de largura com histerese de 40 px: abaixo de ~1000 a previa vira aba;
        abaixo de ~1200 o painel do livro se recolhe (Ctrl+1 o traz de volta). Com texto
        grande o ponto sobe (panel_hide_below, G4 4.6): o painel nunca força a janela a crescer."""
        tab_below = self.preview_tab_below()
        if self.preview_placement == "side" and width < tab_below:
            self.set_preview_placement("tab")
        elif self.preview_placement == "tab" and width > tab_below + 40:
            self.set_preview_placement("side")
        forced = getattr(self, "_panel_forced", False)
        hide_below = self.panel_hide_below()
        if width < hide_below and not forced:
            self.book_panel.hide()
        elif width > hide_below + 40 and not getattr(self, "_panel_user_closed", False):
            self._panel_forced = False
            self.book_panel.show()
        self.toolbar_show_panel.setVisible(self.book_panel.isHidden())
        # A janela guarda o minimo antigo ate o layout ser invalidado (painel some -> cabe em 800).
        self.splitter.updateGeometry()
        self.window.layout().invalidate()
        self.window.layout().activate()
