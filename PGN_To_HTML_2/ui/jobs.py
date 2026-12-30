# -*- coding: utf-8 -*-
"""Trabalho em segundo plano: gerar, cancelar, exportar, progresso e resultado (UI-RF-04, UI-RF-05).

Mixin do App (pgn_qt_window). Saiu do arquivo unico na Interface Grafica 2.7."""
import os
import time

from PySide6.QtWidgets import QMessageBox

try:
    from ..models import ExportCancelled
    from ..ui_messages import (error_message, parse_progress, problems_from_result, result_message, status_text,
                               with_elapsed)
except ImportError:  # rodando como script: PGN_To_HTML_2 no sys.path
    from models import ExportCancelled
    from ui_messages import (error_message, parse_progress, problems_from_result, result_message, status_text,
                             with_elapsed)

EXPORT_CANCELLED = object()  # resultado da exportacao cancelada (3.7): nada gravado, sem caixa de erro


class JobsMixin:
    _html_revision = 0

    # ------------------------------------------------------------ trabalho em segundo plano

    @property
    def processing_active(self):
        return self.worker.busy

    def _conversion_key(self, texto):
        options = self._conversion_options()
        selection = options.get("selected_game_indexes")
        return (
            texto,
            tuple(sorted(selection)) if selection is not None else None,
            tuple(sorted((k, v) for k, v in options.items() if k != "selected_game_indexes")),
        )

    def set_busy(self, busy):
        for button in self.action_buttons:
            button.setEnabled(not busy)
        self.cancel_button.setEnabled(busy)
        # Gerar e Cancelar trocam de lugar na barra (UI-RF-02).
        self.toolbar_generate.setVisible(not busy)
        self.toolbar_cancel.setVisible(busy)
        self.toolbar_cancel.setEnabled(busy)
        self.toolbar_cancel.setText("Cancelar")
        # Ociosa, a barra de progresso nao aparece (A06); sem contagem, indeterminada.
        self.progress_bar.setVisible(busy)
        if not busy and getattr(self, "_generating", False):
            self._generating = False  # falha da tarefa: a faixa nao fica presa em "Gerando"
            self.update_preview_banner()
        if busy:
            self._busy_since = time.monotonic()
            self.progress_bar.setRange(0, 0)

    def _start_job(self, status, fn, on_done):
        """Roda fn(progress, cancel_event) no worker; on_done(resultado) volta na thread da UI."""
        if self.worker.busy:
            self.notice("Já existe uma tarefa em andamento. Esc cancela.")
            return False
        self.set_busy(True)
        self._progress_text = status
        self.status_lbl.setText(status)
        self._job_handlers[self.worker.submit(fn)] = on_done
        self.queue_timer.start(100)
        return True

    def check_queue(self):
        for kind, job_id, data in self.worker.drain():
            if kind == "status":
                self.show_progress(data)
                continue
            handler = self._job_handlers.pop(job_id, None)
            self.set_busy(self.worker.busy)
            if kind == "error":
                self.status_lbl.setText("A tarefa parou por um erro.")
                self.announce("A tarefa parou por um erro.", assertive=True)
                self.show_error(error_message("task", "", data))
            elif handler is not None:
                handler(data)
        if self.worker.busy:
            self.refresh_elapsed()
        if not self.worker.busy and not self._job_handlers:
            self.queue_timer.stop()

    def refresh_elapsed(self):
        """Status do trabalho com o tempo decorrido depois de 1 s (UI-RF-04)."""
        text = with_elapsed(getattr(self, "_progress_text", ""), time.monotonic() - self._busy_since)
        if text and text != self.status_lbl.text():
            self.status_lbl.setText(text)

    def show_progress(self, text):
        """Texto do worker no status; com "N/M", barra determinada (A07) e anuncio a cada 25%."""
        self._progress_text = text
        self.status_lbl.setText(with_elapsed(text, time.monotonic() - self._busy_since))
        counts = parse_progress(text)
        if not counts:
            self.progress_bar.setRange(0, 0)  # etapa sem contagem (gravar o PDF): indeterminada
            return
        self.progress_bar.setRange(0, counts[1])
        self.progress_bar.setValue(counts[0])
        quarter = counts[0] * 4 // counts[1]
        if quarter != self._progress_quarter:  # anuncia a cada 25%, nao a cada partida
            self._progress_quarter = quarter
            self.announce(f"{counts[0]} de {counts[1]}")

    def show_error(self, message):
        """Erro que impede a acao (UI-RF-05, 3.4): o que aconteceu, por que e o que fazer;
        os detalhes tecnicos ficam recolhidos em "Mostrar detalhes"."""
        box = QMessageBox(QMessageBox.Icon.Critical, message.title, message.text, parent=self.window)
        box.setDetailedText(message.details)
        self.announce(message.text, assertive=True)
        box.exec()

    def show_result(self, message):
        """Nem sucesso nem aviso abrem caixa (UI-RF-05, 3.2): o status diz o resultado e os
        problemas vao para o painel, que o chip da barra de status abre."""
        if message.tone != "info":
            self.announce(f"{message.title}. Veja a lista de problemas (Ctrl+4).")

    def iniciar_processamento(self):
        texto = self.txt_pgn.toPlainText().strip()
        if not texto:
            # UI-RF-02: sem caixa; o foco vai ao editor e o motivo aparece no status.
            self.status_lbl.setText("Abra ou cole um PGN para gerar o livro.")
            self.txt_pgn.setFocus()
            return
        if self.worker.busy:
            self.notice("Já existe uma tarefa em andamento. Esc cancela.")
            return
        if self.html_edited() and not self.ask(
            "Substituir o HTML editado?",
            "O livro gerado de novo substitui as edições feitas à mão no HTML.",
            "Substituir",
            "Manter edição",
        ):
            return

        # O livro anterior fica no editor e na previa ate o novo ficar pronto (UI-RF-06).
        self._cancel_requested = False
        self.save_user_settings()
        options = self._conversion_options()
        key = self._conversion_key(texto)
        output_dir = self.session_dir
        self._html_revision = self.txt_html.document().revision()

        def convert(progress, cancel):
            return self.backend.convert_pgn(
                texto, output_dir=output_dir, progress_callback=progress, cancel_event=cancel, **options
            )

        status = "Gerando o livro… A prévia mostra a versão anterior." if self.txt_html.toPlainText().strip() else "Gerando o livro…"
        inputs = self.generation_inputs()
        if self._start_job(status, convert, lambda result: self._on_processing_done(result, key, inputs)):
            self.announce(status)
            self._progress_quarter = -1
            self._generating = True
            self.update_preview_banner()

    def _html_typed_meanwhile(self):
        """O HTML mudou pelas maos do usuario desde o inicio da geracao."""
        return self.html_edited() and self.txt_html.document().revision() != self._html_revision

    def _on_processing_done(self, result, key, inputs=None):
        self._generating = False
        if self._cancel_requested:
            self._cancel_requested = False
            self.status_lbl.setText("Geração cancelada. O livro anterior foi mantido.")
            self.announce(self.status_lbl.text())
            self.update_preview_banner()
            return
        if self._html_typed_meanwhile() and not self.ask(
            "Substituir o HTML editado?",
            "Você editou o HTML enquanto o livro era gerado. O livro novo substitui essas edições.",
            "Substituir", "Manter edição",
        ):
            self.status_lbl.setText("O livro novo foi descartado. O HTML editado foi mantido.")
            self.announce(self.status_lbl.text())
            self.update_preview_banner()
            return
        css_edited = self.css_edited()
        self._generated_inputs = inputs
        self.conversion_result = result
        if not css_edited:
            self.set_css_text(self.build_selected_preset_css())  # agora no estilo de diagrama deste livro
        self._result_key = key
        self.blocks = result.blocks
        self.populate_game_navigation(result.summaries)
        self.update_games_chip(len(result.game_lines) or len(result.summaries))  # o arquivo todo, nao so o livro
        engine_note = self.engine_skip_warning()
        if engine_note:
            result.warnings.append(engine_note)  # nunca em silencio (A11)
        self.status_lbl.setText(status_text(result))
        self.announce(self.status_lbl.text())
        pgn_text = inputs["pgn"] if inputs else self.txt_pgn.toPlainText().strip()
        self.set_problems(problems_from_result(result, pgn_text), self.pgn_line_offset())
        css_text = self.get_current_css_text()
        self.set_html_text(
            self.backend.gerar_html_final(
                self.blocks,
                diagram_style=result.diagram_style,
                css_text=css_text,
                summaries=result.summaries,
                info=self.get_book_info(),
            )
        )
        self.show_result(result_message(result, "Sucesso", "Processamento concluído."))

    def cancelar_processamento(self):
        if not self.worker.busy:
            return
        self.worker.cancel()
        self._cancel_requested = True
        self.cancel_button.setEnabled(False)
        self.status_lbl.setText("Cancelando ao fim da etapa atual…")

    def _export(self, texto, path, writer, label):
        """Grava path no worker; reaproveita a conversao se as entradas nao mudaram."""
        key = self._conversion_key(texto)
        cached = self.conversion_result if key == self._result_key else None
        options = self._conversion_options()
        # D7: EPUB, DOCX e PDF saem sempre do modelo; edicoes do HTML nao entram (1.7).
        note = f" O {label} foi feito a partir do PGN: as edições do HTML não entram nele." if self.html_edited() else ""

        def export(progress, cancel):
            def bound(out, book):
                return writer(out, book, cancel)  # o PDF sabe cancelar no meio (3.7)

            try:
                if cached is not None:
                    if cancel.is_set():
                        raise ExportCancelled()
                    bound(path, cached)
                    return cached
                return self.backend.export_book(texto, path, bound, progress_callback=progress,
                                                cancel_event=cancel, **options)
            except ExportCancelled:
                return EXPORT_CANCELLED

        self._set_default_export(label)
        if self._start_job(f"Exportando {label}…", export,
                           lambda result: self._on_export_done(result, label, path, note)):
            self.toolbar_cancel.setText("Cancelar exportação")

    def _on_export_done(self, result, label, path, note):
        """Sucesso na barra de status, com Abrir pasta (UI-RF-05, 3.3); avisos no painel Problemas."""
        if result is EXPORT_CANCELLED:
            self._cancel_requested = False
            self.status_lbl.setText("Exportação cancelada. Nenhum arquivo foi gravado.")
            self.announce(self.status_lbl.text())
            return
        self.mark_exported(path, f"Livro exportado: {os.path.basename(path)}" + (f".{note}" if note else ""))
        self.set_problems(problems_from_result(result, self.txt_pgn.toPlainText().strip()), self.pgn_line_offset())
        self.show_result(result_message(result, "Sucesso", f"{label} criado: {path}"))

    def mark_exported(self, path, status):
        self.last_export_path = path
        self.status_lbl.setText(status)
        self.announce(status)
        self.open_folder_button.show()

    def _set_default_export(self, label):
        """O botao Exportar repete o ultimo formato usado."""
        action = self.actions.get(f"export_{label.lower()}")
        if action is not None:
            self.export_button.setDefaultAction(action)

    def close_session(self):
        """Encerra o worker e apaga as pastas temporarias da sessao (C3, M21); grava as
        preferencias que estavam esperando (7.8)."""
        self.flush_user_settings()
        self.worker.shutdown()
        for temp in (self.session_temp, self.manual_diagram_temp):
            temp.cleanup()

    def on_generate(self):
        if self.worker.busy:  # F5 durante o trabalho nao faz nada (UI-RF-02)
            self.status_lbl.setText("Já em andamento. Esc cancela.")
            return
        self.iniciar_processamento()

    def on_cancel_action(self):
        """Cancelar pela barra, menu ou Esc; cliques nos primeiros 600 ms sao ignorados."""
        if not self.worker.busy or time.monotonic() - self._busy_since < 0.6:
            return
        self.toolbar_cancel.setText("Cancelando…")
        self.toolbar_cancel.setEnabled(False)
        self.cancelar_processamento()
