# -*- coding: utf-8 -*-
"""Abrir, salvar e exportar arquivos; diagrama inserido a mao.

Mixin do App (pgn_qt_window). Saiu do arquivo unico na Interface Grafica 2.7."""
import os
import shutil
import sys
import webbrowser

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QMessageBox

try:
    from .. import book_suggest, settings_schema, text_find
    from ..safe_write import write_text
    from ..ui_messages import Problem, error_message, unavailable_message
except ImportError:  # rodando como script: PGN_To_HTML_2 no sys.path
    import book_suggest
    import settings_schema
    import text_find
    from safe_write import write_text
    from ui_messages import Problem, error_message, unavailable_message


def file_signature(path):
    """Data e tamanho do arquivo, para saber se outro programa o mudou; None se nao existe."""
    try:
        status = os.stat(path)
    except OSError:
        return None
    return status.st_mtime_ns, status.st_size


class FilesMixin:
    _pgn_signature = None

    def copy_current_support_files(self, output_dir):
        if self.conversion_result is None:
            return

        self.backend.chess_diagrams.copy_support_files(self.conversion_result.diagram_style, output_dir)

        if not self.conversion_result.diagram_assets:
            return

        diagram_dir = os.path.join(output_dir, "Diagrams")
        os.makedirs(diagram_dir, exist_ok=True)
        for asset in self.conversion_result.diagram_assets:
            for asset_path in (asset.svg_path, asset.png_path):
                if not asset_path or not os.path.isfile(asset_path):
                    continue
                target_path = os.path.join(diagram_dir, os.path.basename(asset_path))
                if os.path.abspath(asset_path) == os.path.abspath(target_path):
                    continue
                shutil.copyfile(asset_path, target_path)

    def write_current_html_bundle(self, html_path):
        html_text = self.get_current_html_text().strip()
        if not html_text:
            raise RuntimeError("Não há HTML para salvar.")

        output_dir = os.path.dirname(html_path)
        os.makedirs(output_dir, exist_ok=True)
        self.copy_current_support_files(output_dir)

        write_text(html_path, html_text)  # o CSS vai dentro do proprio HTML

    def get_manual_diagram_dir(self):
        diagram_dir = os.path.join(self.manual_diagram_root, "Diagrams")
        os.makedirs(diagram_dir, exist_ok=True)
        return diagram_dir

    def gerar_diagrama_no_html(self):
        pgn_text = self.txt_pgn.toPlainText().strip()
        html_text = self.txt_html.toPlainText()
        if not pgn_text or not html_text.strip():
            self.notice("Gere o livro antes de inserir um diagrama.")
            return

        cursor = self.txt_html.textCursor()
        if cursor.hasSelection():  # A27: nunca substituir a linha selecionada
            cursor.setPosition(cursor.selectionEnd())
        insert_pos = text_find.from_utf16(html_text, cursor.position())
        try:
            fen = self.backend.infer_fen_from_html_cursor(pgn_text, html_text, insert_pos)
            diagram_dir = self.get_manual_diagram_dir()
            diagram_result = self.backend.chess_diagrams.render_diagram_html(
                fen,
                output_dir=diagram_dir,
                base_name="manual_diagram",
                idx=insert_pos,
                size=360,
                style=self.get_effective_diagram_style(),
                web_root=self.manual_diagram_root,
                flipped=self.backend.chess_diagrams.diagram_flipped(fen, self.get_effective_diagram_side()),
            )
            snippet = "\n\n" + diagram_result["html"] + "\n" + self.backend._generate_analysis_links(fen) + "\n"
            cursor.insertText(snippet)
            self.txt_html.setTextCursor(cursor)

            asset = diagram_result.get("asset")
            if asset and self.conversion_result is not None:
                self.conversion_result.diagram_assets.append(
                    self.backend.DiagramAsset(
                        fen=fen,
                        svg_path=asset["svg_path"],
                        png_path=asset["png_path"],
                        web_path=asset["web_path"],
                    )
                )
            self.html_viewer_dirty = True
            self.update_viewer_pending_status()
            self.schedule_html_viewer_update(250)
            self.status_lbl.setText("Diagrama inserido no HTML.")
        except Exception as exc:
            self.notice(str(exc), focus=self.txt_html)

    def abrir(self):
        arq, _ = QFileDialog.getOpenFileName(self.window, "Abrir PGN", self.last_dir, "PGN (*.pgn *.txt)")
        if arq and self.confirm_replace_pgn():
            self.open_pgn_path(arq)

    def open_recent(self, path):
        if self.confirm_replace_pgn():
            self.open_pgn_path(path)

    def open_pgn_path(self, arq):
        self.remember_file_dir(arq)
        try:
            text, warning = self.backend.read_pgn_file(arq)
            self.set_pgn_text(text)
            self.txt_pgn.document().setModified(False)
            self.current_pgn_path = arq
            self._pgn_signature = file_signature(arq)
            self.selected_game_indexes = None  # selecao era do arquivo anterior (R1-12)
            self.update_games_chip()
            self.recent_files = settings_schema.add_recent(self.recent_files, arq)
            title, author = book_suggest.from_filename(arq)
            note = self.suggest_for_file(arq, (title, author or book_suggest.common_annotator(text)), bool(author))
            self.save_user_settings()  # depois da sugestao: o titulo sugerido tambem fica salvo
            self.update_title()
            self.status_lbl.setText(f"PGN aberto: {os.path.basename(arq)}" + (f". {note}" if note else ""))
            if warning:  # acentos consertados: aviso no painel Problemas, sem caixa (G3)
                self.set_problems([Problem("warning", None, None, warning)], self.pgn_line_offset())
                self.notice(f"PGN aberto: {os.path.basename(arq)}. Os acentos foram consertados; veja os problemas.")
        except Exception as exc:
            self.show_error(error_message("open_pgn", os.path.basename(arq), exc))

    def preview(self):
        if not self.txt_html.toPlainText().strip():
            self.notice("Gere o livro primeiro (F5).")
            return

        try:
            html_path = os.path.join(self.session_dir, "preview.html")
            self.write_current_html_bundle(html_path)
            webbrowser.open("file://" + html_path)
        except Exception as exc:
            self.show_error(error_message("browser", "o livro", exc))

    def salvar_html(self):
        if not self.txt_html.toPlainText().strip():
            self.notice("Gere o livro primeiro (F5).")
            return
        if not self.require_cover_text():
            return

        arq, _ = QFileDialog.getSaveFileName(
            self.window,
            "Salvar HTML",
            self.export_file_path("html"),
            "HTML (*.html)",
        )
        if not arq:
            return
        self.remember_file_dir(arq)
        try:
            self.write_current_html_bundle(arq)
            self.txt_html.document().setModified(False)
            self._css_exported = self.txt_css.toPlainText()
            self.update_title()
            self._set_default_export("HTML")
            self.mark_exported(arq, f"Livro exportado: {os.path.basename(arq)}")
        except Exception as exc:
            self.show_error(error_message("export", os.path.basename(arq), exc))

    def salvar_epub(self):
        if not self.backend.HAS_EPUB:
            self.explain_unavailable("EPUB", "ebooklib")
            return
        texto = self.txt_pgn.toPlainText().strip()
        if not texto:
            self.warn_no_pgn()
            return
        arq, _ = QFileDialog.getSaveFileName(
            self.window,
            "Salvar EPUB",
            self.export_file_path("epub"),
            "EPUB (*.epub)",
        )
        if not arq:
            return
        if not self.require_cover_text():
            return
        self.remember_file_dir(arq)

        css_text = self.get_current_css_text()
        info = self.get_book_info()
        self._export(
            texto,
            arq,
            lambda path, book, cancel=None: self.backend.write_epub_file(path, book, css_text=css_text, info=info),
            "EPUB",
        )

    def explain_unavailable(self, fmt, package):
        """Formato que esta instalacao nao exporta (3.8): explica, e o pip so quando ha pip."""
        import importlib.util

        has_pip = not getattr(sys, "frozen", False) and importlib.util.find_spec("pip") is not None
        message = unavailable_message(fmt, package, sys.executable or "python", has_pip)
        QMessageBox.information(self.window, message.title, message.text)

    EXAMPLE_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "exemplos", "opera.pgn")

    def open_example(self):
        """Abrir exemplo (3.5): a Partida da Opera, sem arquivo associado (nao se salva por cima do pacote)."""
        if not self.confirm_replace_pgn(text="Abrir o exemplo descarta as edições do PGN atual.",
                                        accept="Abrir exemplo"):
            return
        with open(self.EXAMPLE_PATH, encoding="utf-8") as file_obj:
            self.set_pgn_text(file_obj.read())
        self.txt_pgn.document().setModified(False)
        self.current_pgn_path = None
        self.selected_game_indexes = None
        self.update_games_chip()
        self.update_title()
        self.suggest_book_info(("A Partida da Ópera", None))
        self.status_lbl.setText("Exemplo aberto: a Partida da Ópera (Morphy, 1858).")

    def salvar_docx(self):
        if not self.backend.HAS_DOCX:
            self.explain_unavailable("DOCX", "python-docx")
            return

        texto = self.txt_pgn.toPlainText().strip()
        if not texto:
            self.warn_no_pgn()
            return

        arq, _ = QFileDialog.getSaveFileName(
            self.window,
            "Salvar DOCX",
            self.export_file_path("docx"),
            "DOCX (*.docx)",
        )
        if not arq:
            return
        if not self.require_cover_text():
            return
        self.remember_file_dir(arq)
        info = self.get_book_info()
        self._export(texto, arq, lambda path, book, cancel=None: self.backend.write_docx_file(path, book, info=info),
                     "DOCX")

    def salvar_pdf(self):
        texto = self.txt_pgn.toPlainText().strip()
        if not texto:
            self.warn_no_pgn()
            return

        arq, _ = QFileDialog.getSaveFileName(
            self.window,
            "Salvar PDF",
            self.export_file_path("pdf"),
            "PDF (*.pdf)",
        )
        if not arq:
            return
        if not self.require_cover_text():
            return
        self.remember_file_dir(arq)
        css_text = self.get_current_css_text()
        info = self.get_book_info()
        self._export(
            texto, arq, lambda path, book, cancel=None: self.backend.write_pdf_file(
                path, book, css_text=css_text, info=info, cancel_event=cancel),
            "PDF",
        )

    def salvar_pgn(self):
        if not self.current_pgn_path:
            self.salvar_pgn_como()
            return
        now = file_signature(self.current_pgn_path)
        if now is not None and now != self._pgn_signature and not self.ask(
            "Gravar por cima do arquivo alterado?",
            f"{os.path.basename(self.current_pgn_path)} foi alterado por outro programa depois de aberto aqui. "
            "Salvar agora descarta essas alterações.",
            "Gravar por cima", "Não salvar",
        ):
            return
        self.write_pgn(self.current_pgn_path)

    def salvar_pgn_como(self):
        start = self.current_pgn_path or self.initial_file_path("partidas.pgn")
        path, _ = QFileDialog.getSaveFileName(self.window, "Salvar PGN como", start, "PGN (*.pgn)")
        if path:
            self.write_pgn(path)

    def write_pgn(self, path):
        try:
            # toRawText: toPlainText troca o espaco rigido (U+00A0) por espaco comum.
            text = self.txt_pgn.document().toRawText().replace("\u2029", "\n").replace("\u2028", "\n")
            write_text(path, text, newline="\n")
        except OSError as exc:
            self.show_error(error_message("save_pgn", os.path.basename(path), exc))
            return
        self.current_pgn_path = path
        self._pgn_signature = file_signature(path)
        self.remember_file_dir(path)
        self.recent_files = settings_schema.add_recent(self.recent_files, path)
        self.txt_pgn.document().setModified(False)
        self.update_title()
        self.status_lbl.setText(f"PGN salvo: {os.path.basename(path)}")

    def open_dropped(self, paths):
        """Arquivos soltos na janela (UI-RF-10): abre o primeiro .pgn ou .txt."""
        # O Qt entrega caminhos com "/"; normalizar evita o mesmo arquivo duas vezes nos recentes.
        pgn = [os.path.normpath(path) for path in paths if os.path.splitext(path)[1].lower() in (".pgn", ".txt")]
        if not pgn:
            self.status_lbl.setText("Só arquivos .pgn ou .txt.")
            return
        if not self.confirm_replace_pgn():
            return
        if len(pgn) == 1:
            self.open_pgn_path(pgn[0])
            return
        self.join_pgn_files(pgn)

    def join_pgn_files(self, paths):
        """Varios arquivos soltos de uma vez (UI-RF-10): juntados na ordem num PGN novo, sem arquivo."""
        texts = []
        for path in paths:
            try:
                texts.append(self.backend.read_pgn_file(path)[0].strip())
            except Exception as exc:
                self.show_error(error_message("open_pgn", os.path.basename(path), exc))
                return
        self.set_pgn_text("\n\n".join(texts) + "\n")
        self.txt_pgn.document().setModified(True)  # a juncao ainda nao esta em arquivo nenhum
        self.current_pgn_path = None
        self.selected_game_indexes = None
        self.update_games_chip()
        self.update_title()
        names = ", ".join(os.path.basename(path) for path in paths)
        self.notice(f"{len(paths)} arquivos juntados: {names}.")

    def open_last_export_folder(self):
        if not self.last_export_path:
            self.status_lbl.setText("Nada foi exportado nesta sessão.")
            return
        folder = os.path.dirname(os.path.abspath(self.last_export_path))
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
