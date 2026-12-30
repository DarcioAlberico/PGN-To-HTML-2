# -*- coding: utf-8 -*-
"""Opcoes do livro, capa, motor e preferencias do usuario (UI-RF-07, UI-RF-08).

Mixin do App (pgn_qt_window). Saiu do arquivo unico na Interface Grafica 2.7."""
import json
import os

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QFileDialog

try:
    from .. import book_suggest, cover, settings_schema, theme_presets, ui_actions
    from ..ui_messages import export_label
    from ..app_settings import ensure_settings_dir, get_settings_load_candidates, get_user_config_dir
    from ..game_html import INLINE_COMMENT_MAX
    from ..html_export import replace_cover_html
    from ..models import BookInfo
    from ..safe_write import write_text
except ImportError:  # rodando como script: PGN_To_HTML_2 no sys.path
    import book_suggest
    import cover
    import settings_schema
    import theme_presets
    import ui_actions
    from ui_messages import export_label
    from app_settings import ensure_settings_dir, get_settings_load_candidates, get_user_config_dir
    from game_html import INLINE_COMMENT_MAX
    from html_export import replace_cover_html
    from models import BookInfo
    from safe_write import write_text
from .widgets import DEFAULT_BOOK_TITLE


def export_file_name(pgn_path, extension):
    """Nome sugerido ao exportar: o do arquivo PGN (partidas.pgn -> partidas.pdf). Sem arquivo
    (PGN colado ou o exemplo), "livro"."""
    stem = os.path.basename(pgn_path or "").rsplit(".", 1)[0]  # ".pgn" sozinho fica sem nome
    return f"{stem or 'livro'}.{extension}"


class SettingsMixin:
    def get_selected_diagram_style(self):
        return self.diagram_style_combo.currentData()

    def get_selected_diagram_side(self):
        return self.diagram_side_combo.currentData() if hasattr(self, "diagram_side_combo") else "white"

    def get_selected_css_preset(self):
        if not hasattr(self, "comments_combo"):
            return "classic"
        return theme_presets.join_preset(self.css_preset_combo.currentData(), self.comments_combo.currentData())

    def get_selected_exercise_mode(self):
        return self.exercise_mode_combo.currentData() if hasattr(self, "exercise_mode_combo") else "book"

    def get_book_title(self):
        title = self.book_title_edit.text().strip() if hasattr(self, "book_title_edit") else ""
        return title or DEFAULT_BOOK_TITLE

    # ------------------------------------------------------------ capa

    def update_cover_status(self):
        if self.cover_settings is None:
            self.cover_status_lbl.setText("sem capa")
            return
        template = cover.get_template(self.cover_settings.template_id)
        self.cover_status_lbl.setText(f"capa: {template.layout.name}" if template else "capa")

    def cover_missing_fields(self):
        """Mensagens dos campos obrigatorios da capa que faltam ([] sem capa ou completa)."""
        if self.cover_settings is None:
            return []
        title = self.book_title_edit.text() if hasattr(self, "book_title_edit") else ""
        return list(cover.cover_errors(title, self.book_author_edit.text()).values())

    def current_book_cover(self):
        """BookCover das escolhas atuais (guardada enquanto nada muda); None sem capa ou incompleta."""
        if self.cover_settings is None or self.cover_missing_fields():
            return None
        info = BookInfo(title=self.get_book_title(), author=self.book_author_edit.text().strip(),
                        subtitle=self.book_subtitle, publisher=self.book_publisher)
        image = self.cover_settings.image_path
        mtime = os.path.getmtime(image) if image and os.path.isfile(image) else None
        key = (tuple(sorted(self.cover_settings.to_dict().items())), info, mtime)
        if self._cover_cache[0] != key:
            try:
                from ..cover_raster import build_book_cover
            except ImportError:
                from cover_raster import build_book_cover
            self._cover_cache = (key, build_book_cover(self.cover_settings, info))
        return self._cover_cache[1]

    def require_cover_text(self):
        """Com capa, titulo e autor sao obrigatorios: avisa, abre o editor e devolve False."""
        missing = self.cover_missing_fields()
        if not missing:
            return True
        self.notice(" ".join(["A capa exige título e autor."] + missing))  # sem caixa (G3)
        self.open_cover_editor()
        return not self.cover_missing_fields()

    def open_cover_editor(self):
        try:
            from ..cover_dialog import CoverEditorDialog, prune_image_store
        except ImportError:
            from cover_dialog import CoverEditorDialog, prune_image_store
        info = BookInfo(title=self.book_title_edit.text().strip(), author=self.book_author_edit.text().strip(),
                        subtitle=self.book_subtitle, publisher=self.book_publisher,
                        page_size=self.page_size_combo.currentData())
        image_store = os.path.join(get_user_config_dir(), "capas")
        dialog = CoverEditorDialog(self.window, info, self.cover_settings, self.last_dir, image_store,
                                   gallery_state=self.user_settings.get("cover_gallery"))
        accepted = dialog.exec()
        # Filtros, busca e modelos usados valem para a proxima abertura, mesmo se o editor foi cancelado.
        self.user_settings["cover_gallery"] = dialog.gallery_state()
        if accepted:
            self.apply_cover_choice(dialog.accepted_info, None if dialog.removed else dialog.accepted_settings)
            self.last_dir = self.resolve_existing_dir(dialog.last_dir)
        else:
            self.save_user_settings()
        # So a imagem da capa em uso fica guardada (as importadas e trocadas ou canceladas sao apagadas).
        prune_image_store(image_store, [self.cover_settings.image_path if self.cover_settings else ""])
        return bool(accepted)

    # ------------------------------------------------------------ G7

    def mark_next_generation_options(self):
        """Dica nas opcoes que so valem na proxima geracao (UI-RF-11); o tema muda na hora."""
        for widget in (self.book_title_edit, self.book_author_edit, self.book_footer_edit, self.inline_limit_spin,
                       self.diagram_style_combo, self.diagram_side_combo, self.exercise_mode_combo,
                       self.book_index_combo, self.page_size_combo, self.engine_enabled_checkbox,
                       self.engine_path_edit, self.engine_depth_spin):
            tip = widget.toolTip().strip()
            widget.setToolTip((tip.rstrip(".") + ". " if tip else "") + "Vale na próxima geração.")

    def update_export_labels(self, *_args):
        """Com o HTML editado, EPUB, DOCX e PDF dizem que as edicoes nao entram (UI-RF-06, D7)."""
        edited = self.html_edited()
        for action_id in ("export_epub", "export_docx", "export_pdf"):
            self.actions[action_id].setText(export_label(ui_actions.by_id(action_id).text, edited))

    # ------------------------------------------------------------ titulo e autor sugeridos

    def init_book_info_suggestion(self):
        """O programa so troca o titulo e o autor que o usuario nao digitou. Preferencia antiga,
        sem a marca: titulo proprio (nem vazio nem o padrao) e autor preenchido contam como digitados."""
        settings = self.user_settings
        title_auto, author_auto = settings.get("book_title_auto"), settings.get("book_author_auto")
        self.info_auto = {
            "title": book_suggest.is_auto_title(settings.get("book_title") or "", DEFAULT_BOOK_TITLE)
            if title_auto is None else title_auto,
            "author": not (settings.get("book_author") or "").strip() if author_auto is None else author_auto,
        }
        # Preferencia antiga, sem a marca: o titulo e o autor eram do ultimo arquivo aberto.
        recent = settings.get("recent_files") or [None]
        self.info_source = settings.get("book_info_source") or recent[0]
        if not getattr(self, "_info_edit_connected", False):
            self._info_edit_connected = True
            # textEdited so vem do teclado (setText do programa nao dispara): apagar devolve ao automatico.
            self.book_title_edit.textEdited.connect(self._title_typed)
            self.book_author_edit.textEdited.connect(self._author_typed)

    def _title_typed(self, text):
        self.info_auto["title"] = book_suggest.is_auto_title(text, DEFAULT_BOOK_TITLE)
        self.info_source = self.current_pgn_path  # vale para o arquivo aberto agora

    def _author_typed(self, text):
        self.info_auto["author"] = not text.strip()
        self.info_source = self.current_pgn_path

    def suggest_for_file(self, path, suggestion, author_from_name):
        """Sugestao ao abrir um PGN. O digitado para outro arquivo descreve outro livro: os dois
        campos voltam a ser automaticos antes da sugestao."""
        if book_suggest.belongs_to_other_file(self.info_source, path):
            self.info_auto = {"title": True, "author": True}
        note = self.suggest_book_info(suggestion, author_from_name)
        self.info_source = path
        return note

    def suggest_book_info(self, suggestion, author_from_name=True):
        """Poe a sugestao nos campos automaticos; devolve a frase do status ("" se nada mudou)."""
        title, author = book_suggest.apply(suggestion, self.info_auto["title"], self.info_auto["author"])
        if title is not None:
            self.book_title_edit.setText(title)
        if author is not None:
            self.book_author_edit.setText(author)
        if title is not None or author is not None:
            self.update_preview_banner()
        return book_suggest.status_note(title is not None, bool(author), author_from_name)

    def apply_cover_choice(self, text, settings):
        """Resultado do editor: textos do livro, capa (None = sem capa) e a capa no HTML ja gerado."""
        self.book_title_edit.setText(text.title)
        self.book_author_edit.setText(text.author)
        # Escrito no editor da capa conta como digitado (vazio volta a ser automatico).
        self.info_auto = {"title": book_suggest.is_auto_title(text.title, DEFAULT_BOOK_TITLE),
                          "author": not text.author.strip()}
        self.info_source = self.current_pgn_path
        self.book_subtitle = text.subtitle
        self.book_publisher = text.publisher
        self.cover_settings = settings
        self.update_cover_status()
        self.save_user_settings()
        html_text = self.txt_html.toPlainText() if hasattr(self, "txt_html") else ""
        if html_text.strip():
            self.rewrite_html(self.format_html_for_editor(
                replace_cover_html(self.get_current_html_text(), self.current_book_cover())))
        self.status_lbl.setText("Capa atualizada." if settings else "Livro sem capa.")

    def get_book_info(self, with_cover=True):
        return BookInfo(
            title=self.get_book_title(),
            author=self.book_author_edit.text().strip(),
            footer=self.book_footer_edit.text().strip(),
            subtitle=self.book_subtitle,
            publisher=self.book_publisher,
            cover=self.current_book_cover() if with_cover else None,
            index=self.book_index_combo.currentData(),
            page_size=self.page_size_combo.currentData(),
        )

    def load_user_settings(self):
        for settings_path in get_settings_load_candidates(self.project_dir):
            try:
                with open(settings_path, "r", encoding="utf-8") as file_obj:
                    data = json.load(file_obj)
                return data if isinstance(data, dict) else {}
            except FileNotFoundError:
                continue
            except (OSError, ValueError, RecursionError):  # ilegivel (ValueError: JSON ou codificacao)
                return {}
        return {}

    def settings_data(self):
        info = self.get_book_info(with_cover=False)
        return {
            "engine_enabled": self.engine_enabled_checkbox.isChecked(),
            "engine_path": self.engine_path_edit.text().strip(),
            "engine_depth": self.engine_depth_spin.value(),
            "last_dir": self.last_dir,
            "book_title": info.title,
            "book_author": info.author,
            "book_title_auto": self.info_auto["title"],
            "book_author_auto": self.info_auto["author"],
            "book_info_source": self.info_source,
            "book_footer": info.footer,
            "inline_comment_max": self.inline_limit_spin.value(),
            "book_subtitle": self.book_subtitle,
            "book_publisher": self.book_publisher,
            "cover": self.cover_settings.to_dict() if self.cover_settings else None,
            "cover_gallery": self.user_settings.get("cover_gallery", {}),
            "theme": self.css_preset_combo.currentData(),
            "comments": self.comments_combo.currentData(),
            "book_dark_adapt": self.dark_adapt_checkbox.isChecked(),
            "diagram_style": self.get_selected_diagram_style(),
            "diagram_side": self.get_selected_diagram_side(),
            "content": self.get_selected_exercise_mode(),
            "book_index": info.index,
            "page_size": info.page_size,
            "preview_mode": self.viewer_mode_combo.currentData(),
            "preview_zoom": self.viewer_zoom_combo.currentData(),
            "preview_auto": self.auto_viewer_checkbox.isChecked(),
            "color_mode": self.user_settings.get("color_mode", "system"),
            "ui_text_scale": self.user_settings.get("ui_text_scale", 100),
            "wrap_editors": self.wrap_editors(),
            "recent_files": list(self.recent_files),
            "window_geometry": settings_schema.encode_bytes(self.window.saveGeometry().data()),
            "splitter_state": settings_schema.encode_bytes(self.splitter.saveState().data()),
            "window_state": settings_schema.encode_bytes(self.window.saveState().data()),
            "closed_sections": [title for title, (button, _content) in self.sections.items() if not button.isChecked()],
        }

    def _saved_diagram_style(self, value):
        """Estilo gravado, passado pelo normalizador: uma fonte que saiu do pacote
        ('font:chessmerida.ttf') vira a que ficou no lugar. Estilo desconhecido fica como
        esta, e o combo mantem o padrao."""
        try:
            return self.backend.chess_diagrams.normalize_diagram_style(value)
        except (ValueError, RuntimeError):
            return value

    def apply_user_settings(self, settings):
        """Poe nos controles as preferencias ja validadas por settings_schema.load (UI-RF-07)."""
        for combo, value in (
            (self.css_preset_combo, settings["theme"]),
            (self.comments_combo, settings["comments"]),
            (self.diagram_style_combo, self._saved_diagram_style(settings["diagram_style"])),
            (self.diagram_side_combo, settings["diagram_side"]),
            (self.exercise_mode_combo, settings["content"]),
            (self.book_index_combo, settings["book_index"]),
            (self.page_size_combo, settings["page_size"]),
            (self.viewer_mode_combo, settings["preview_mode"]),
            (self.viewer_zoom_combo, settings["preview_zoom"]),
        ):
            index = combo.findData(value)
            if index >= 0:
                combo.blockSignals(True)
                combo.setCurrentIndex(index)
                combo.blockSignals(False)
        self._css_preset_index = self.css_preset_combo.currentIndex()
        self._comments_index = self.comments_combo.currentIndex()
        self.dark_adapt_checkbox.blockSignals(True)
        self.dark_adapt_checkbox.setChecked(settings["book_dark_adapt"])
        self.dark_adapt_checkbox.blockSignals(False)
        self.auto_viewer_checkbox.setChecked(settings["preview_auto"])
        self.on_viewer_zoom_changed(self.viewer_zoom_combo.currentIndex())
        geometry = settings_schema.decode_bytes(settings["window_geometry"])
        if geometry:
            self.window.restoreGeometry(geometry)
        splitter = settings_schema.decode_bytes(settings["splitter_state"])
        if splitter:
            self.splitter.restoreState(splitter)
        state = settings_schema.decode_bytes(settings["window_state"])
        if state:
            self.window.restoreState(state)
        for title, (button, _content) in self.sections.items():
            button.setChecked(title not in settings["closed_sections"])
        self.set_css_text(self.build_selected_preset_css())

    def save_user_settings(self, *_args):
        """Grava 500 ms depois da ultima mudanca (UI-RF-07); flush_user_settings grava na hora."""
        if not hasattr(self, "inline_limit_spin") or not hasattr(self, "auto_viewer_checkbox"):  # montando
            return
        if not hasattr(self, "settings_timer"):
            self.settings_timer = QTimer()
            self.settings_timer.setSingleShot(True)
            self.settings_timer.setInterval(500)
            self.settings_timer.timeout.connect(self.flush_user_settings)
        self.settings_timer.start()

    def flush_user_settings(self):
        """Grava agora (ao fechar e quando um teste precisa ler o arquivo)."""
        if hasattr(self, "settings_timer"):
            self.settings_timer.stop()
        if not hasattr(self, "inline_limit_spin") or not hasattr(self, "auto_viewer_checkbox"):  # montando
            return
        data = settings_schema.dump(self.settings_data())
        try:
            ensure_settings_dir(self.settings_path)
            write_text(self.settings_path, json.dumps(data, indent=2))
        except OSError:
            pass

    def resolve_existing_dir(self, path):
        candidate = os.path.abspath(path or ".")
        if os.path.isfile(candidate):
            candidate = os.path.dirname(candidate)
        while candidate and not os.path.isdir(candidate):
            parent = os.path.dirname(candidate)
            if parent == candidate:
                return os.path.abspath(".")
            candidate = parent
        return candidate or os.path.abspath(".")

    def remember_file_dir(self, path):
        if not path:
            return
        self.last_dir = self.resolve_existing_dir(os.path.dirname(path) or path)
        self.save_user_settings()

    def initial_file_path(self, extension=""):
        if not extension:
            return self.last_dir
        return os.path.join(self.last_dir, extension)

    def export_file_path(self, extension):
        """Sugestao do dialogo de exportar: o nome do PGN aberto com a extensao do formato."""
        return os.path.join(self.last_dir, export_file_name(self.current_pgn_path, extension))

    def choose_engine_path(self):
        current = self.engine_path_edit.text().strip()
        start_dir = os.path.dirname(current) if current else ""
        path, _ = QFileDialog.getOpenFileName(
            self.window,
            "Escolher o executável do motor",
            start_dir,
            "Executáveis (*.exe);;Todos (*.*)",
        )
        if path:
            self.engine_path_edit.setText(path)
            self.engine_enabled_checkbox.setChecked(True)
            self.save_user_settings()

    def _conversion_options(self):
        return {
            "diagram_style": self.get_selected_diagram_style(),
            "diagram_side": self.get_selected_diagram_side(),
            "selected_game_indexes": self.selected_game_indexes,
            "exercise_mode": self.get_selected_exercise_mode(),
            "inline_comment_max": self.inline_limit_spin.value() if hasattr(self, "inline_limit_spin") else INLINE_COMMENT_MAX,
            **self.get_engine_options(),
        }

    def get_engine_options(self):
        enabled = self.engine_enabled_checkbox.isChecked() if hasattr(self, "engine_enabled_checkbox") else False
        engine_path = self.engine_path_edit.text().strip() if hasattr(self, "engine_path_edit") else ""
        engine_depth = self.engine_depth_spin.value() if hasattr(self, "engine_depth_spin") else 12
        return {
            "include_engine_analysis": bool(enabled and engine_path),
            "engine_path": engine_path,
            "engine_depth": engine_depth,
        }

    # ------------------------------------------------------------ acoes da barra e dos menus (G1, G2, G3 do MVP)

    def _initial_size(self):
        """Primeira abertura: 85% da area util, no minimo 800x560 (UI-RF-01)."""
        screen = self.qt_app.primaryScreen()
        if screen is None:
            self.window.resize(1280, 800)
            return
        area = screen.availableGeometry()
        self.window.resize(max(800, int(area.width() * 0.85)), max(560, int(area.height() * 0.85)))

    def update_games_chip(self, total=None):
        if self.selected_game_indexes is None:
            self.games_chip.setText("Partidas: todas" if total is None else f"Partidas: {total} de {total}")
        else:
            chosen = len(self.selected_game_indexes)
            self.games_chip.setText(f"Partidas: {chosen} de {total}" if total is not None else f"Partidas: {chosen}")
        self.games_chip.setAccessibleName(self.games_chip.text() + ". Escolher as partidas")

    def engine_problem(self):
        """Texto do erro do campo do motor, ou '' (UI-RF-08)."""
        if not self.engine_enabled_checkbox.isChecked():
            return ""
        path = self.engine_path_edit.text().strip()
        if not path or not os.path.isfile(path):
            return "Escolha o executável do motor, por exemplo stockfish.exe."
        return ""

    def validate_engine_path(self, *_args):
        problem = self.engine_problem()
        if problem and problem != self.engine_error_lbl.text():
            self.announce(problem, assertive=True)  # erro do campo interrompe (3.3.1)
        self.engine_error_lbl.setText(problem)
        self.engine_error_lbl.setVisible(bool(problem))
        self.engine_path_edit.setAccessibleDescription(problem)

    def engine_skip_warning(self):
        if self.engine_problem():
            return "Análise com motor pulada: executável não encontrado."
        return ""
