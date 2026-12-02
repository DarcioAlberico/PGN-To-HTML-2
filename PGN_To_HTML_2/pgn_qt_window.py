import base64
import json
import os
import re
import shutil
import sys
import tempfile
import webbrowser
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat, QTextCursor, QTextFormat
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView

try:
    from . import cover
    from .app_settings import ensure_settings_dir, get_settings_load_candidates, get_settings_path, get_user_config_dir
    from .game_html import INLINE_COMMENT_MAX
    from .html_export import replace_cover_html
    from . import settings_schema, theme_presets
    from .models import BookInfo
    from .ui_messages import parse_progress, plural, result_message, status_text
    from .worker import BackgroundWorker
except ImportError:
    import cover
    from app_settings import ensure_settings_dir, get_settings_load_candidates, get_settings_path, get_user_config_dir
    from game_html import INLINE_COMMENT_MAX
    from html_export import replace_cover_html
    import settings_schema
    import theme_presets
    from models import BookInfo
    from ui_messages import parse_progress, plural, result_message, status_text
    from worker import BackgroundWorker


VIEWER_LINE_CLICK_PREFIX = "CODEx_VIEWER_LINE:"


def _build_dom_click_bridge_script():
    return f"""
(() => {{
    if (window.__codexViewerClickBridgeInstalled) return true;
    window.__codexViewerClickBridgeInstalled = true;

    document.addEventListener('click', (event) => {{
        let el = event.target;
        if (!el) return;

        let tagged = el.closest('[data-source-line]');
        if (!tagged) {{
            const elements = document.querySelectorAll('[data-source-line]');
            let best = null;
            let bestDistance = Infinity;
            const clickY = event.clientY;
            for (const candidate of elements) {{
                const rect = candidate.getBoundingClientRect();
                const dy = Math.abs(rect.top - clickY);
                if (dy < bestDistance) {{
                    best = candidate;
                    bestDistance = dy;
                }}
            }}
            tagged = best;
        }}

        if (!tagged) return;
        const line = parseInt(tagged.getAttribute('data-source-line'), 10) || 0;
        if (line > 0) console.info('{VIEWER_LINE_CLICK_PREFIX}' + line);
    }}, true);

    return true;
}})();
"""



DEFAULT_BOOK_TITLE = "Livro de Xadrez"
# M25: o realce de sintaxe do editor custa ~0,4 s por MB (uma chamada Python por linha).
# Acima disto (umas 2.500 partidas) o HTML aparece sem cores, e a janela nao trava.
HIGHLIGHT_MAX_CHARS = 1_000_000


class ClickAwareWebEnginePage(QWebEnginePage):
    def __init__(self, line_click_callback=None, parent=None):
        super().__init__(parent)
        self.line_click_callback = line_click_callback

    def javaScriptConsoleMessage(self, level, message, line_number, source_id):
        if self.line_click_callback and isinstance(message, str) and message.startswith(VIEWER_LINE_CLICK_PREFIX):
            try:
                self.line_click_callback(int(message[len(VIEWER_LINE_CLICK_PREFIX):]))
            except (TypeError, ValueError):
                pass
            return
        super().javaScriptConsoleMessage(level, message, line_number, source_id)


class ClickAwareWebEngineView(QWebEngineView):
    def __init__(self, line_click_callback=None, parent=None):
        super().__init__(parent)
        self._click_page = ClickAwareWebEnginePage(line_click_callback, self)
        self.setPage(self._click_page)

    def install_click_bridge(self):
        self.page().runJavaScript(_build_dom_click_bridge_script())


class HtmlEditorHighlighter(QSyntaxHighlighter):
    STATE_IN_STYLE = 1

    def __init__(self, document):
        super().__init__(document)
        self.formats = {
            "tag_bracket": self._make_format("#9a3412"),
            "tag_name": self._make_format("#1d4ed8"),
            "attr_name": self._make_format("#b45309"),
            "attr_value": self._make_format("#15803d"),
            "comment": self._make_format("#6b7280"),
            "doctype": self._make_format("#0f766e"),
            "css_selector": self._make_format("#7c2d12"),
            "css_property": self._make_format("#0369a1"),
            "css_value": self._make_format("#047857"),
        }
        # Strings cruas com barra simples: antes havia barra dupla ([\\w:-] em r"..."), e o
        # padrao casava "barra invertida ou w", nao "letra": so o 1o caractere da tag e nenhum atributo.
        self.tag_pattern = re.compile(r"<(/?)([A-Za-z][\w:-]*)([^<>]*?)(/?)>")
        self.attr_pattern = re.compile(r"""([A-Za-z_:][\w:.-]*)(\s*=\s*)(".*?"|'.*?'|[^\s"'>/=]+)""")
        self.comment_pattern = re.compile(r"<!--.*?-->")
        self.doctype_pattern = re.compile(r"<!DOCTYPE[^>]*>", re.IGNORECASE)
        self.css_rule_pattern = re.compile(r"([^{]+)\{([^}]*)\}")
        self.css_property_pattern = re.compile(r"([A-Za-z-]+)\s*:\s*([^;}{]+)")

    def _make_format(self, color):
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color))
        return fmt

    def highlightBlock(self, text):
        for match in self.comment_pattern.finditer(text):
            self.setFormat(match.start(), match.end() - match.start(), self.formats["comment"])

        for match in self.doctype_pattern.finditer(text):
            self.setFormat(match.start(), match.end() - match.start(), self.formats["doctype"])

        for match in self.tag_pattern.finditer(text):
            full_start, full_end = match.span()
            slash, tag_name, attrs, self_close = match.groups()
            tag_name_start = full_start + 1 + len(slash)
            tag_name_end = tag_name_start + len(tag_name)

            self.setFormat(full_start, 1 + len(slash), self.formats["tag_bracket"])
            self.setFormat(tag_name_start, tag_name_end - tag_name_start, self.formats["tag_name"])
            self.setFormat(full_end - 1 - len(self_close), 1 + len(self_close), self.formats["tag_bracket"])

            attrs_start = tag_name_end
            for attr_match in self.attr_pattern.finditer(attrs):
                name_start = attrs_start + attr_match.start(1)
                name_end = attrs_start + attr_match.end(1)
                value_start = attrs_start + attr_match.start(3)
                value_end = attrs_start + attr_match.end(3)
                self.setFormat(name_start, name_end - name_start, self.formats["attr_name"])
                self.setFormat(value_start, value_end - value_start, self.formats["attr_value"])

        self._highlight_css(text)

    def _highlight_css(self, text):
        lower_text = text.lower()
        ranges = []
        if self.previousBlockState() == self.STATE_IN_STYLE:
            end_idx = lower_text.find("</style>")
            if end_idx == -1:
                ranges.append((0, len(text)))
                self.setCurrentBlockState(self.STATE_IN_STYLE)
            else:
                ranges.append((0, end_idx))
                self.setCurrentBlockState(0)
        else:
            self.setCurrentBlockState(0)

        start_idx = lower_text.find("<style")
        if start_idx != -1:
            open_end = lower_text.find(">", start_idx)
            if open_end != -1:
                close_idx = lower_text.find("</style>", open_end + 1)
                if close_idx == -1:
                    ranges.append((open_end + 1, len(text)))
                    self.setCurrentBlockState(self.STATE_IN_STYLE)
                else:
                    ranges.append((open_end + 1, close_idx))

        for range_start, range_end in ranges:
            css_text = text[range_start:range_end]
            for rule_match in self.css_rule_pattern.finditer(css_text):
                selector_start = range_start + rule_match.start(1)
                selector_end = range_start + rule_match.end(1)
                self.setFormat(selector_start, selector_end - selector_start, self.formats["css_selector"])

                body_text = rule_match.group(2)
                body_start = range_start + rule_match.start(2)
                for prop_match in self.css_property_pattern.finditer(body_text):
                    prop_start = body_start + prop_match.start(1)
                    prop_end = body_start + prop_match.end(1)
                    value_start = body_start + prop_match.start(2)
                    value_end = body_start + prop_match.end(2)
                    self.setFormat(prop_start, prop_end - prop_start, self.formats["css_property"])
                    self.setFormat(value_start, value_end - value_start, self.formats["css_value"])


class ClickAwarePlainTextEdit(QPlainTextEdit):
    leftClicked = Signal()

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.LeftButton:
            self.leftClicked.emit()


class MainWindow(QMainWindow):
    """Janela principal com guarda de fechamento (UI-RF-06): close_guard() False cancela."""

    close_guard = None

    def closeEvent(self, event):
        if self.close_guard is not None and not self.close_guard():
            event.ignore()
            return
        super().closeEvent(event)


APP_TITLE = "PGN → Livro de Xadrez"


def _utf16_len(text):
    """Posicao de cursor do Qt (unidades UTF-16) para um trecho de texto Python."""
    return len(text.encode("utf-16-le")) // 2


class App:
    def __init__(self, backend):
        self.backend = backend
        self.qt_app = QApplication.instance() or QApplication(sys.argv)
        self.window = MainWindow()
        self.window.close_guard = lambda: self.confirm_close()
        self.window.setWindowTitle(APP_TITLE)
        self.current_pgn_path = None
        self._css_baseline = ""  # ultimo CSS posto pelo programa (tema ou livro gerado)
        self._css_exported = None  # CSS gravado na ultima exportacao HTML
        self._cancel_requested = False
        self.window.resize(1450, 920)
        self.project_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        self.settings_path = get_settings_path()

        self.blocks = None
        self.conversion_result = None
        # Chave das entradas que geraram conversion_result: exportar com as
        # mesmas entradas reaproveita a conversao (M20).
        self._result_key = None
        # Uma unica thread de fundo para todo trabalho pesado (C4, C5).
        self.worker = BackgroundWorker()
        self._job_handlers = {}
        self.action_buttons = []
        # Pasta da sessao: diagramas da conversao e preview. Antes iam para a
        # pasta do PGN (C1) e para um mkdtemp novo a cada preview (C3).
        self.session_temp = tempfile.TemporaryDirectory(prefix="pgn_sessao_")
        self.session_dir = self.session_temp.name
        self.manual_diagram_temp = tempfile.TemporaryDirectory(prefix="pgn_manual_diagrams_")
        self.manual_diagram_root = self.manual_diagram_temp.name
        self.html_viewer_dirty = False
        self.viewer_last_mode = "completo"
        self.force_full_viewer_load = False
        self.pending_scroll_line = None
        self.pending_scroll_anchor = None
        self.suspend_game_nav_change = False
        self.suspend_html_modified = False
        self.suspend_css_modified = False
        self.selected_game_indexes = None
        self.diagram_style_options = dict(self.backend.chess_diagrams.get_diagram_style_options())
        self.exercise_mode_options = {
            "Livro completo": "book",
            "Somente exercícios": "exercises",
            "Livro + exercícios": "both",
        }
        self.user_settings = settings_schema.load(self.load_user_settings())
        self.recent_files = settings_schema.existing_recent(self.user_settings["recent_files"], os.path.isfile)
        self.last_dir = self.resolve_existing_dir(self.user_settings.get("last_dir", "."))
        # Capa (cover.py): escolhas do editor de capas; None = livro sem capa.
        self.cover_settings = cover.CoverSettings.from_dict(self.user_settings.get("cover"))
        self.book_subtitle = str(self.user_settings.get("book_subtitle") or "")
        self.book_publisher = str(self.user_settings.get("book_publisher") or "")
        self._cover_cache = (None, None)  # (chave, BookCover)

        self.html_viewer_timer = QTimer()
        self.html_viewer_timer.setSingleShot(True)
        self.html_viewer_timer.timeout.connect(self.refresh_html_viewer)

        self.css_apply_timer = QTimer()
        self.css_apply_timer.setSingleShot(True)
        self.css_apply_timer.timeout.connect(self.apply_css_changes)

        self.queue_timer = QTimer()
        self.queue_timer.timeout.connect(self.check_queue)

        self._build_ui()
        for document in (self.txt_pgn.document(), self.txt_html.document()):
            document.modificationChanged.connect(self.update_title)
        self.txt_css.textChanged.connect(self.update_title)
        self.qt_app.aboutToQuit.connect(self.close_session)

    def _build_ui(self):
        central = QWidget()
        self.window.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        top = QWidget()
        top.setStyleSheet("background:#2c3e50; color:#ecf0f1;")
        top_layout = QVBoxLayout(top)
        top_layout.setContentsMargins(24, 20, 24, 16)
        top_layout.setSpacing(10)

        button_row = QHBoxLayout()
        button_row.addStretch(1)
        button_row.setSpacing(10)
        buttons = [
            ("Abrir PGN", self.abrir, "#3498db"),
            ("Validar PGN", self.validar_pgn, "#607d8b"),
            ("Selecionar Partidas", self.selecionar_partidas, "#546e7a"),
            ("Processar PGN", self.iniciar_processamento, "#27ae60"),
            ("Limpar Cache", self.limpar_cache_diagramas, "#795548"),
            ("Ver no Navegador", self.preview, "#e67e22"),
            ("SALVAR HTML", self.salvar_html, "#9b59b6"),
        ]
        if self.backend.HAS_EPUB:
            buttons.append(("Salvar EPUB", self.salvar_epub, "#1abc9c"))
        buttons.append(("Salvar DOCX", self.salvar_docx, "#8e6e53"))
        buttons.append(("Salvar PDF", self.salvar_pdf, "#455a64"))
        for text, callback, color in buttons:
            button = self._make_button(text, callback, color)
            self.action_buttons.append(button)
            button_row.addWidget(button)
        self.cancel_button = self._make_button("Cancelar", self.cancelar_processamento, "#c0392b")
        self.cancel_button.setEnabled(False)
        button_row.addWidget(self.cancel_button)
        button_row.addStretch(1)
        top_layout.addLayout(button_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setRange(0, 1)
        self.progress_bar.setValue(0)
        top_layout.addWidget(self.progress_bar)

        self.status_lbl = QLabel("Abra, cole ou arraste um PGN para começar.")
        self.status_lbl.setStyleSheet("color:#bdc3c7;")
        self.status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        top_layout.addWidget(self.status_lbl)

        options_row = QHBoxLayout()
        options_row.addStretch(1)
        diagram_label = QLabel("Diagramas:")
        diagram_label.setStyleSheet("font-weight:600;")
        options_row.addWidget(diagram_label)
        self.diagram_style_combo = QComboBox()
        for label_text, style_value in self.diagram_style_options.items():
            self.diagram_style_combo.addItem(label_text, style_value)
        self.diagram_style_combo.setMinimumWidth(180)
        self.diagram_style_combo.currentIndexChanged.connect(self.on_diagram_style_changed)
        self.diagram_style_combo.currentIndexChanged.connect(self.save_user_settings)
        options_row.addWidget(self.diagram_style_combo)
        theme_label = QLabel("Tema:")
        theme_label.setStyleSheet("font-weight:600;")
        options_row.addWidget(theme_label)
        # Tema e estilo dos comentarios sao dois eixos (1.8, UI-RF-11); css_preset_combo e o tema.
        self.css_preset_combo = QComboBox()
        for preset_value, label_text in theme_presets.THEMES:
            self.css_preset_combo.addItem(label_text, preset_value)
        self.css_preset_combo.setMinimumWidth(160)
        self.css_preset_combo.currentIndexChanged.connect(self.on_css_preset_changed)
        options_row.addWidget(self.css_preset_combo)
        comments_label = QLabel("Comentários:")
        comments_label.setStyleSheet("font-weight:600;")
        options_row.addWidget(comments_label)
        self.comments_combo = QComboBox()
        for style_value, label_text in theme_presets.COMMENT_STYLES:
            self.comments_combo.addItem(label_text, style_value)
        self.comments_combo.currentIndexChanged.connect(self.on_comments_changed)
        options_row.addWidget(self.comments_combo)
        exercise_label = QLabel("Exercícios:")
        exercise_label.setStyleSheet("font-weight:600;")
        options_row.addWidget(exercise_label)
        self.exercise_mode_combo = QComboBox()
        for label_text, mode_value in self.exercise_mode_options.items():
            self.exercise_mode_combo.addItem(label_text, mode_value)
        self.exercise_mode_combo.setMinimumWidth(160)
        self.exercise_mode_combo.currentIndexChanged.connect(self.save_user_settings)
        options_row.addWidget(self.exercise_mode_combo)
        title_label = QLabel("Título:")
        title_label.setStyleSheet("font-weight:600;")
        options_row.addWidget(title_label)
        self.book_title_edit = QLineEdit(self.user_settings.get("book_title") or DEFAULT_BOOK_TITLE)
        self.book_title_edit.setMinimumWidth(200)
        self.book_title_edit.editingFinished.connect(self.save_user_settings)
        options_row.addWidget(self.book_title_edit)
        options_row.addStretch(1)
        top_layout.addLayout(options_row)
        top_layout.addLayout(self._build_book_row())

        engine_row = QHBoxLayout()
        engine_row.addStretch(1)
        self.engine_enabled_checkbox = QCheckBox("Análise Stockfish")
        self.engine_enabled_checkbox.setChecked(bool(self.user_settings.get("engine_enabled", False)))
        self.engine_enabled_checkbox.toggled.connect(self.save_user_settings)
        engine_row.addWidget(self.engine_enabled_checkbox)
        self.engine_path_edit = QLineEdit()
        self.engine_path_edit.setPlaceholderText("Caminho do stockfish.exe")
        self.engine_path_edit.setText(self.user_settings.get("engine_path", ""))
        self.engine_path_edit.setMinimumWidth(340)
        self.engine_path_edit.editingFinished.connect(self.save_user_settings)
        engine_row.addWidget(self.engine_path_edit)
        engine_browse_button = QPushButton("Escolher")
        engine_browse_button.clicked.connect(self.choose_engine_path)
        engine_row.addWidget(engine_browse_button)
        engine_row.addWidget(QLabel("Profundidade:"))
        self.engine_depth_spin = QSpinBox()
        self.engine_depth_spin.setRange(1, 30)
        self.engine_depth_spin.setValue(int(self.user_settings.get("engine_depth", 12) or 12))
        self.engine_depth_spin.valueChanged.connect(self.save_user_settings)
        engine_row.addWidget(self.engine_depth_spin)
        engine_row.addStretch(1)
        top_layout.addLayout(engine_row)
        root_layout.addWidget(top)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        root_layout.addWidget(self.splitter, 1)

        self.left_tabs = QTabWidget()
        self.splitter.addWidget(self.left_tabs)

        self._build_tabs()
        self._build_tabs_corner_actions()
        self._build_html_panel()
        self.left_tabs.currentChanged.connect(self.on_left_tab_changed)
        self.splitter.setSizes([640, 810])
        self.apply_user_settings(self.user_settings)

    def _build_tabs(self):
        pgn_tab = QWidget()
        pgn_layout = QVBoxLayout(pgn_tab)
        pgn_layout.setContentsMargins(12, 12, 12, 12)
        pgn_layout.setSpacing(6)
        pgn_layout.addWidget(self._make_section_label("Cole ou abra o PGN aqui"))
        self.txt_pgn = self._make_editor("Consolas", 11)
        pgn_layout.addWidget(self.txt_pgn, 1)
        self.left_tabs.addTab(pgn_tab, "PGN")

        self.viewer_tab = QWidget()
        viewer_layout = QVBoxLayout(self.viewer_tab)
        viewer_layout.setContentsMargins(12, 12, 12, 12)
        viewer_layout.setSpacing(6)
        viewer_top = QHBoxLayout()
        viewer_top.addWidget(self._make_section_label("HTML Viewer"))
        viewer_top.addStretch(1)
        viewer_top.addWidget(QLabel("Partida:"))
        self.game_nav_combo = QComboBox()
        self.game_nav_combo.setMinimumWidth(210)
        self.game_nav_combo.addItem("Todas", "")
        self.game_nav_combo.currentIndexChanged.connect(self.on_game_nav_changed)
        viewer_top.addWidget(self.game_nav_combo)
        viewer_top.addWidget(QLabel("Modo:"))
        self.viewer_mode_combo = QComboBox()
        self.viewer_mode_combo.addItem("Normal", "normal")
        self.viewer_mode_combo.addItem("A4", "a4")
        self.viewer_mode_combo.addItem("E-reader", "ereader")
        self.viewer_mode_combo.currentIndexChanged.connect(self.on_viewer_mode_changed)
        self.viewer_mode_combo.currentIndexChanged.connect(self.save_user_settings)
        viewer_top.addWidget(self.viewer_mode_combo)
        viewer_top.addWidget(QLabel("Zoom:"))
        self.viewer_zoom_combo = QComboBox()
        for label, factor in (("75%", 0.75), ("100%", 1.0), ("125%", 1.25), ("150%", 1.5), ("200%", 2.0)):
            self.viewer_zoom_combo.addItem(label, factor)
        self.viewer_zoom_combo.setCurrentIndex(1)
        self.viewer_zoom_combo.currentIndexChanged.connect(self.on_viewer_zoom_changed)
        self.viewer_zoom_combo.currentIndexChanged.connect(self.save_user_settings)
        viewer_top.addWidget(self.viewer_zoom_combo)
        self.auto_viewer_checkbox = QCheckBox("Auto")
        self.auto_viewer_checkbox.setChecked(True)
        self.auto_viewer_checkbox.toggled.connect(self.on_auto_viewer_toggle)
        self.auto_viewer_checkbox.toggled.connect(self.save_user_settings)
        viewer_top.addWidget(self.auto_viewer_checkbox)
        refresh_button = QPushButton("Atualizar Viewer")
        refresh_button.clicked.connect(self.refresh_html_viewer_now)
        viewer_top.addWidget(refresh_button)
        self.full_viewer_button = QPushButton("Documento completo")
        self.full_viewer_button.clicked.connect(self.refresh_full_html_viewer)
        viewer_top.addWidget(self.full_viewer_button)
        viewer_layout.addLayout(viewer_top)
        self.viewer_status = QLabel("Preview aguardando HTML...")
        self.viewer_status.setStyleSheet("color:#666;")
        viewer_layout.addWidget(self.viewer_status)
        self.html_view = ClickAwareWebEngineView(self.on_html_viewer_line_click)
        self.html_view.loadFinished.connect(self.on_html_viewer_load_finished)
        viewer_layout.addWidget(self.html_view, 1)
        self.left_tabs.addTab(self.viewer_tab, "HTML Viewer")

        css_tab = QWidget()
        css_layout = QVBoxLayout(css_tab)
        css_layout.setContentsMargins(12, 12, 12, 12)
        css_layout.setSpacing(6)
        css_top = QHBoxLayout()
        css_top.addWidget(self._make_section_label("CSS"))
        css_top.addStretch(1)
        load_button = QPushButton("Carregar CSS")
        load_button.clicked.connect(self.load_css_file)
        css_top.addWidget(load_button)
        save_button = QPushButton("Salvar CSS")
        save_button.clicked.connect(self.save_css_file)
        css_top.addWidget(save_button)
        css_layout.addLayout(css_top)
        self.txt_css = self._make_editor("Consolas", 10)
        self.txt_css.textChanged.connect(self.on_css_modified)
        css_layout.addWidget(self.txt_css, 1)
        self.left_tabs.addTab(css_tab, "CSS")

    def _build_tabs_corner_actions(self):
        self.generate_diagram_tab_button = QPushButton("Gerar Diagrama")
        self.generate_diagram_tab_button.setToolTip(
            "Insere um diagrama no HTML gerado usando a posição do cursor."
        )
        self.generate_diagram_tab_button.clicked.connect(self.gerar_diagrama_no_html)
        self.left_tabs.setCornerWidget(
            self.generate_diagram_tab_button,
            Qt.Corner.TopRightCorner,
        )

    def _build_html_panel(self):
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(12, 12, 12, 12)
        right_layout.setSpacing(6)
        right_layout.addWidget(self._make_section_label("HTML gerado"))
        self.txt_html = self._make_editor("Georgia", 12, editor_class=ClickAwarePlainTextEdit)
        self.txt_html.textChanged.connect(self.on_html_modified)
        self.txt_html.leftClicked.connect(self.on_html_editor_clicked)
        self.html_highlighter = HtmlEditorHighlighter(self.txt_html.document())
        right_layout.addWidget(self.txt_html, 1)
        self.splitter.addWidget(right_panel)

    def _make_button(self, text, callback, color):
        button = QPushButton(text)
        button.clicked.connect(callback)
        button.setMinimumSize(165, 48)
        button.setStyleSheet(
            f"QPushButton {{ background:{color}; color:white; font-weight:700; border:none; padding:10px 18px; }}"
        )
        return button

    def _make_section_label(self, text):
        label = QLabel(text)
        font = QFont("Arial", 12)
        font.setBold(True)
        label.setFont(font)
        return label

    def _make_editor(self, family, size, editor_class=QPlainTextEdit):
        editor = editor_class()
        editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        editor.setFont(QFont(family, size))
        editor.setStyleSheet("background:white; color:#111;")
        return editor

    def get_selected_diagram_style(self):
        return self.diagram_style_combo.currentData()

    def get_selected_css_preset(self):
        if not hasattr(self, "comments_combo"):
            return "classic"
        return theme_presets.join_preset(self.css_preset_combo.currentData(), self.comments_combo.currentData())

    def get_selected_exercise_mode(self):
        return self.exercise_mode_combo.currentData() if hasattr(self, "exercise_mode_combo") else "book"

    def get_book_title(self):
        title = self.book_title_edit.text().strip() if hasattr(self, "book_title_edit") else ""
        return title or DEFAULT_BOOK_TITLE

    def _build_book_row(self):
        """Autor, rodape e limite do comentario em linha (6.6): valem para todos os formatos."""
        row = QHBoxLayout()
        settings = self.user_settings
        self.book_author_edit = QLineEdit(settings.get("book_author") or "")
        self.book_footer_edit = QLineEdit(settings.get("book_footer") or "")
        self.book_footer_edit.setPlaceholderText("texto no fim do livro")
        self.inline_limit_spin = QSpinBox()
        self.inline_limit_spin.setRange(0, 1000)
        self.inline_limit_spin.setValue(int(settings.get("inline_comment_max", INLINE_COMMENT_MAX)))
        self.inline_limit_spin.setToolTip("0: todo comentário em parágrafo próprio")
        for label_text, widget, width in (("Autor:", self.book_author_edit, 180), ("Rodapé:", self.book_footer_edit, 220),
                                          ("Comentário em linha até:", self.inline_limit_spin, 70)):
            label = QLabel(label_text)
            label.setStyleSheet("font-weight:600;")
            row.addWidget(label)
            widget.setMinimumWidth(width)
            row.addWidget(widget)
        self.book_author_edit.editingFinished.connect(self.save_user_settings)
        self.book_footer_edit.editingFinished.connect(self.save_user_settings)
        self.inline_limit_spin.valueChanged.connect(self.save_user_settings)
        row.addWidget(QLabel("caracteres"))
        self.cover_button = QPushButton("&Capa…")
        self.cover_button.setToolTip("Criar ou editar a capa do livro (título e autor obrigatórios)")
        self.cover_button.clicked.connect(self.open_cover_editor)
        row.addWidget(self.cover_button)
        self.cover_status_lbl = QLabel()
        row.addWidget(self.cover_status_lbl)
        self.update_cover_status()
        row.addStretch(1)
        return row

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
                from .cover_raster import build_book_cover
            except ImportError:
                from cover_raster import build_book_cover
            self._cover_cache = (key, build_book_cover(self.cover_settings, info))
        return self._cover_cache[1]

    def require_cover_text(self):
        """Com capa, titulo e autor sao obrigatorios: avisa, abre o editor e devolve False."""
        missing = self.cover_missing_fields()
        if not missing:
            return True
        QMessageBox.warning(self.window, "Capa do livro",
                            "A capa exige título e autor.\n\n" + "\n".join(missing))
        self.open_cover_editor()
        return not self.cover_missing_fields()

    def open_cover_editor(self):
        try:
            from .cover_dialog import CoverEditorDialog
        except ImportError:
            from cover_dialog import CoverEditorDialog
        info = BookInfo(title=self.book_title_edit.text().strip(), author=self.book_author_edit.text().strip(),
                        subtitle=self.book_subtitle, publisher=self.book_publisher)
        dialog = CoverEditorDialog(self.window, info, self.cover_settings, self.last_dir,
                                   os.path.join(get_user_config_dir(), "capas"))
        if not dialog.exec():
            return False
        self.apply_cover_choice(dialog.accepted_info, None if dialog.removed else dialog.accepted_settings)
        self.last_dir = self.resolve_existing_dir(dialog.last_dir)
        return True

    def apply_cover_choice(self, text, settings):
        """Resultado do editor: textos do livro, capa (None = sem capa) e a capa no HTML ja gerado."""
        self.book_title_edit.setText(text.title)
        self.book_author_edit.setText(text.author)
        self.book_subtitle = text.subtitle
        self.book_publisher = text.publisher
        self.cover_settings = settings
        self.update_cover_status()
        self.save_user_settings()
        html_text = self.txt_html.toPlainText() if hasattr(self, "txt_html") else ""
        if html_text.strip():
            self.set_html_text(replace_cover_html(self.get_current_html_text(), self.current_book_cover()))
        self.status_lbl.setText("Capa atualizada." if settings else "Livro sem capa.")

    def get_book_info(self, with_cover=True):
        return BookInfo(
            title=self.get_book_title(),
            author=self.book_author_edit.text().strip(),
            footer=self.book_footer_edit.text().strip(),
            subtitle=self.book_subtitle,
            publisher=self.book_publisher,
            cover=self.current_book_cover() if with_cover else None,
        )

    def load_user_settings(self):
        for settings_path in get_settings_load_candidates(self.project_dir):
            try:
                with open(settings_path, "r", encoding="utf-8") as file_obj:
                    data = json.load(file_obj)
                return data if isinstance(data, dict) else {}
            except FileNotFoundError:
                continue
            except (OSError, json.JSONDecodeError):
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
            "book_footer": info.footer,
            "inline_comment_max": self.inline_limit_spin.value(),
            "book_subtitle": self.book_subtitle,
            "book_publisher": self.book_publisher,
            "cover": self.cover_settings.to_dict() if self.cover_settings else None,
            "theme": self.css_preset_combo.currentData(),
            "comments": self.comments_combo.currentData(),
            "diagram_style": self.get_selected_diagram_style(),
            "content": self.get_selected_exercise_mode(),
            "preview_mode": self.viewer_mode_combo.currentData(),
            "preview_zoom": self.viewer_zoom_combo.currentData(),
            "preview_auto": self.auto_viewer_checkbox.isChecked(),
            "color_mode": self.user_settings.get("color_mode", "system"),
            "recent_files": list(self.recent_files),
            "window_geometry": settings_schema.encode_bytes(self.window.saveGeometry().data()),
            "splitter_state": settings_schema.encode_bytes(self.splitter.saveState().data()),
        }

    def apply_user_settings(self, settings):
        """Poe nos controles as preferencias ja validadas por settings_schema.load (UI-RF-07)."""
        for combo, value in (
            (self.css_preset_combo, settings["theme"]),
            (self.comments_combo, settings["comments"]),
            (self.diagram_style_combo, settings["diagram_style"]),
            (self.exercise_mode_combo, settings["content"]),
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
        self.auto_viewer_checkbox.setChecked(settings["preview_auto"])
        self.on_viewer_zoom_changed(self.viewer_zoom_combo.currentIndex())
        geometry = settings_schema.decode_bytes(settings["window_geometry"])
        if geometry:
            self.window.restoreGeometry(geometry)
        splitter = settings_schema.decode_bytes(settings["splitter_state"])
        if splitter:
            self.splitter.restoreState(splitter)
        self.set_css_text(self.build_selected_preset_css())

    def save_user_settings(self, *_args):
        if not hasattr(self, "inline_limit_spin") or not hasattr(self, "auto_viewer_checkbox"):  # montando
            return
        data = settings_schema.dump(self.settings_data())
        try:
            ensure_settings_dir(self.settings_path)
            with open(self.settings_path, "w", encoding="utf-8") as file_obj:
                json.dump(data, file_obj, indent=2)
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

    def choose_engine_path(self):
        current = self.engine_path_edit.text().strip()
        start_dir = os.path.dirname(current) if current else ""
        path, _ = QFileDialog.getOpenFileName(
            self.window,
            "Selecionar Stockfish",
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

    def build_selected_preset_css(self):
        return self.backend.load_css_preset(
            self.get_selected_css_preset(),
            diagram_style=self.get_selected_diagram_style(),
        )

    def get_current_css_text(self):
        css_text = self.txt_css.toPlainText()
        return css_text if css_text.strip() else self.build_selected_preset_css()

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

    def warn_no_pgn(self):
        QMessageBox.warning(self.window, "Sem PGN", "Abra ou cole um PGN primeiro.")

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

    def set_html_text(self, html_text):
        css_text = self.extract_css_from_html(html_text)
        if css_text:
            self.set_css_text(css_text)

        formatted_html = self.format_html_for_editor(html_text)
        self._set_highlighting(len(formatted_html or "") <= HIGHLIGHT_MAX_CHARS)

        self.suspend_html_modified = True
        try:
            self.txt_html.setPlainText(formatted_html or "")
            self.txt_html.document().setModified(False)
        finally:
            self.suspend_html_modified = False

        self.html_viewer_dirty = True
        if not formatted_html.strip():
            self.html_view.setHtml("<!DOCTYPE html><html><body></body></html>", QUrl())
            self.viewer_status.setText("Preview aguardando HTML...")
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
        match = re.search(r"<style\b[^>]*>(.*?)</style>", html_text, re.IGNORECASE | re.DOTALL)
        return match.group(1).strip() if match else ""

    def merge_css_into_html(self, html_text, css_text):
        css_text = css_text or ""
        style_block = f"<style>{css_text}</style>"
        if re.search(r"<style\b[^>]*>.*?</style>", html_text, re.IGNORECASE | re.DOTALL):
            return re.sub(
                r"<style\b[^>]*>.*?</style>",
                style_block,
                html_text,
                count=1,
                flags=re.IGNORECASE | re.DOTALL,
            )
        if re.search(r"</head>", html_text, re.IGNORECASE):
            return re.sub(r"</head>", style_block + "</head>", html_text, count=1, flags=re.IGNORECASE)
        return style_block + html_text

    def format_html_for_editor(self, html_text):
        if not html_text.strip():
            return html_text

        lines = html_text.splitlines()
        formatted_lines = []
        previous_nonempty = ""
        in_style_block = False

        for line in lines:
            stripped = line.strip()
            if not stripped:
                if formatted_lines and formatted_lines[-1] != "":
                    formatted_lines.append("")
                continue

            lower_stripped = stripped.lower()
            starts_style = "<style" in lower_stripped
            ends_style = "</style>" in lower_stripped

            if (
                formatted_lines
                and formatted_lines[-1] != ""
                and not in_style_block
                and stripped.startswith("<")
                and previous_nonempty.endswith(">")
            ):
                formatted_lines.append("")

            formatted_lines.append(line)

            if starts_style and not ends_style:
                in_style_block = True
            elif in_style_block and ends_style:
                in_style_block = False

            previous_nonempty = stripped

        return "\n".join(formatted_lines)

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

    def is_viewer_tab_active(self):
        if not hasattr(self, "viewer_tab"):
            return False
        return self.left_tabs.currentWidget() is self.viewer_tab

    def is_large_html_document(self):
        html_text = self.txt_html.toPlainText()
        return len(html_text) > 45000 or self.txt_html.document().blockCount() > 900

    def should_auto_refresh_viewer(self):
        return self.auto_viewer_checkbox.isChecked() and self.is_viewer_tab_active() and not self.is_large_html_document()

    def update_viewer_pending_status(self):
        if self.is_large_html_document():
            self.viewer_status.setText(
                "Preview pendente. HTML grande: 'Atualizar Viewer' carrega a secao atual; "
                "'Documento completo' carrega tudo."
            )
        elif not self.auto_viewer_checkbox.isChecked():
            self.viewer_status.setText("Preview pendente. Auto desligado; use 'Atualizar Viewer'.")
        else:
            self.viewer_status.setText("Preview pendente...")

    def get_html_insert_offset(self):
        return self.txt_html.textCursor().position()

    def get_current_html_line_number(self):
        return self.txt_html.textCursor().blockNumber() + 1

    def _inject_viewer_helper_style(self, html_text):
        mode = self.viewer_mode_combo.currentData() if hasattr(self, "viewer_mode_combo") else "normal"
        mode_css = ""
        if mode == "a4":
            mode_css = (
                "html{background:#9aa5b1;}"
                "body{background:#fff;max-width:794px;min-height:1123px;"
                "margin:28px auto;padding:56px;box-shadow:0 3px 18px rgba(0,0,0,.24);}"
            )
        elif mode == "ereader":
            mode_css = (
                "body{max-width:620px;margin:28px auto;padding:0 18px;"
                "font-size:20px;line-height:1.9;background:#fffdf7;}"
                "p.mainline{text-align:left;}"
            )
        helper_style = (
            '<style id="codex-viewer-helper-style">'
            '[data-source-selected="1"]{outline:2px solid #eab308;'
            'background:rgba(255,243,163,0.25);}'
            f'{mode_css}'
            '</style>'
        )
        if "codex-viewer-helper-style" in html_text:
            return html_text
        if re.search(r"</head>", html_text, re.IGNORECASE):
            return re.sub(r"</head>", helper_style + "</head>", html_text, count=1, flags=re.IGNORECASE)
        return helper_style + html_text

    def _inject_source_line_markers(self, html_text):
        marked_lines = []
        tag_pattern = re.compile(r"<([A-Za-z][\w:-]*)(?=[\s>/])")
        for line_number, line in enumerate(html_text.splitlines(), start=1):
            def add_marker(match):
                tag_name = match.group(1).lower()
                if tag_name in {"html", "head", "body", "meta", "link", "style", "script", "title"}:
                    return match.group(0)
                return f'<{match.group(1)} data-source-line="{line_number}"'

            marked_lines.append(tag_pattern.sub(add_marker, line))
        return "\n".join(marked_lines)

    def find_html_line_for_anchor(self, anchor):
        if not anchor:
            return None
        pattern = re.compile(rf'\bid=(["\']){re.escape(anchor)}\1')
        for block_number, line in enumerate(self.txt_html.toPlainText().splitlines(), start=1):
            if pattern.search(line):
                return block_number
        return None

    def _rewrite_viewer_font_urls(self, html_text):
        font_dir = self.backend.chess_diagrams.font_dir()  # as fontes sao do pacote desde F8.1

        def replace_font_url(match):
            quote = match.group(1) or '"'
            file_name = match.group(2)
            font_path = os.path.join(font_dir, file_name)
            extension = os.path.splitext(file_name)[1].lower()
            media_type = self.backend.chess_diagrams.get_support_file_media_type(file_name)
            font_format = "opentype" if extension == ".otf" else "truetype"

            if os.path.isfile(font_path):
                try:
                    with open(font_path, "rb") as file_obj:
                        encoded = base64.b64encode(file_obj.read()).decode("ascii")
                    return f'url({quote}data:{media_type};base64,{encoded}{quote}) format("{font_format}")'
                except Exception:
                    pass

            font_uri = Path(font_path).as_uri()
            return f'url({quote}{font_uri}{quote}) format("{font_format}")'

        # O format(...) que ja vier depois da url e consumido: a troca escreve o seu, e
        # dois format seguidos invalidam a declaracao src do @font-face.
        return re.sub(
            r'url\((["\']?)Fonts/([^"\')]+)\1\)(?:\s*format\([^)]*\))?',
            replace_font_url,
            html_text,
            flags=re.IGNORECASE,
        )

    def _rewrite_viewer_diagram_urls(self, html_text):
        if self.conversion_result is None or not self.conversion_result.diagram_assets:
            return html_text

        asset_paths = {}
        for asset in self.conversion_result.diagram_assets:
            for asset_path in (asset.svg_path, asset.png_path):
                if not asset_path or not os.path.isfile(asset_path):
                    continue
                file_name = os.path.basename(asset_path)
                asset_paths[f"Diagrams/{file_name}"] = asset_path
                asset_paths[file_name] = asset_path
            if asset.web_path and asset.svg_path and os.path.isfile(asset.svg_path):
                asset_paths[asset.web_path.replace("\\", "/")] = asset.svg_path

        def replace_src(match):
            quote = match.group(1)
            src = match.group(2).replace("\\", "/")
            asset_path = asset_paths.get(src)
            if not asset_path:
                asset_path = asset_paths.get(os.path.basename(src))
            if not asset_path:
                return match.group(0)

            extension = os.path.splitext(asset_path)[1].lower()
            media_type = "image/svg+xml" if extension == ".svg" else "image/png"
            try:
                with open(asset_path, "rb") as file_obj:
                    encoded = base64.b64encode(file_obj.read()).decode("ascii")
                return f'src={quote}data:{media_type};base64,{encoded}{quote}'
            except Exception:
                return match.group(0)

        return re.sub(
            r'src=(["\'])(Diagrams/[^"\']+\.(?:svg|png))\1',
            replace_src,
            html_text,
            flags=re.IGNORECASE,
        )

    def _split_html_body(self, html_text):
        body_match = re.search(r"(<body\b[^>]*>)(.*?)(</body>)", html_text, re.IGNORECASE | re.DOTALL)
        if not body_match:
            return None

        prefix = html_text[:body_match.start(2)]
        body_content = body_match.group(2)
        suffix = html_text[body_match.end(2):]
        parts = []
        separators = []
        part_starts = []
        last_end = 0

        for match in re.finditer(r"<hr\b[^>]*>", body_content, re.IGNORECASE):
            part_starts.append(last_end)
            parts.append(body_content[last_end:match.start()])
            separators.append(match.group(0))
            last_end = match.end()

        part_starts.append(last_end)
        parts.append(body_content[last_end:])
        return {
            "prefix": prefix,
            "suffix": suffix,
            "parts": parts,
            "separators": separators,
            "part_starts": part_starts,
            "body_start": body_match.start(2),
        }

    def build_viewer_html(self, html_text, force_full_document=False):
        marked_html = self._inject_viewer_helper_style(self._inject_source_line_markers(html_text))
        marked_html = self._rewrite_viewer_diagram_urls(marked_html)
        if force_full_document or not self.is_large_html_document():
            return self._rewrite_viewer_font_urls(marked_html), "completo"

        original_split = self._split_html_body(html_text)
        marked_split = self._split_html_body(marked_html)
        if not original_split or not marked_split:
            return self._rewrite_viewer_font_urls(marked_html), "completo"
        if len(original_split["parts"]) != len(marked_split["parts"]):
            return self._rewrite_viewer_font_urls(marked_html), "completo"

        cursor_offset = max(0, self.get_html_insert_offset() - original_split["body_start"])
        current_part_index = 0
        for idx, part_start in enumerate(original_split["part_starts"]):
            if part_start <= cursor_offset:
                current_part_index = idx
            else:
                break

        target_chars = 6000
        start_part = current_part_index
        end_part = current_part_index
        current_size = len(original_split["parts"][current_part_index].strip())

        def left_addition_size(index):
            return len(original_split["separators"][index]) + len(original_split["parts"][index].strip())

        def right_addition_size(index):
            return len(original_split["separators"][index - 1]) + len(original_split["parts"][index].strip())

        while current_size < target_chars and (start_part > 0 or end_part < len(original_split["parts"]) - 1):
            candidates = []
            if start_part > 0:
                left_size = left_addition_size(start_part - 1)
                candidates.append((abs(target_chars - (current_size + left_size)), left_size, "left"))
            if end_part < len(original_split["parts"]) - 1:
                right_size = right_addition_size(end_part + 1)
                candidates.append((abs(target_chars - (current_size + right_size)), right_size, "right"))
            if not candidates:
                break
            _, added_size, side = min(candidates, key=lambda item: (item[0], item[1]))
            current_size += added_size
            if side == "left":
                start_part -= 1
            else:
                end_part += 1

        selected_parts = []
        for idx in range(start_part, end_part + 1):
            if selected_parts and idx - 1 < len(marked_split["separators"]):
                selected_parts.append(marked_split["separators"][idx - 1])
            selected_parts.append(marked_split["parts"][idx])

        partial_body = "".join(selected_parts).strip() or marked_split["parts"][current_part_index]
        partial_html = marked_split["prefix"] + partial_body + marked_split["suffix"]
        return self._rewrite_viewer_font_urls(partial_html), "parcial"

    def refresh_html_viewer(self):
        html_text = self.txt_html.toPlainText().strip()
        if not html_text:
            self.html_view.setHtml("<!DOCTYPE html><html><body></body></html>", QUrl())
            self.html_viewer_dirty = False
            self.viewer_status.setText("Preview aguardando HTML...")
            return

        if self.force_full_viewer_load:
            self.viewer_status.setText("Carregando documento completo...")
        else:
            self.viewer_status.setText("Atualizando preview...")
        try:
            viewer_html, viewer_mode = self.build_viewer_html(
                html_text,
                force_full_document=self.force_full_viewer_load,
            )
            self.viewer_last_mode = viewer_mode
            base_url = QUrl.fromLocalFile(os.path.join(os.path.abspath(self.session_dir), ""))
            self.on_viewer_zoom_changed(self.viewer_zoom_combo.currentIndex())
            self.html_view.setHtml(viewer_html, base_url)
        except Exception as exc:
            self.viewer_status.setText(f"Falha no preview: {exc}")
        finally:
            self.force_full_viewer_load = False

    def on_html_viewer_load_finished(self, ok):
        if not ok:
            self.viewer_status.setText("Falha ao carregar o HTML no viewer.")
            return
        self.html_view.install_click_bridge()
        self.html_viewer_dirty = False
        mode_label = "parcial" if self.viewer_last_mode == "parcial" else "completo"
        status = f"Preview {mode_label} atualizado em {datetime.now().strftime('%H:%M:%S')}"
        if self.viewer_last_mode == "parcial":
            status += " | use 'Documento completo' para carregar tudo"
        self.viewer_status.setText(status)
        if self.pending_scroll_line is not None:
            self.scroll_viewer_to_source_line(self.pending_scroll_line)
        if self.pending_scroll_anchor is not None:
            self.scroll_viewer_to_anchor(self.pending_scroll_anchor)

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
        selection.format.setBackground(QColor("#fff3a3"))
        selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        self.txt_html.setExtraSelections([selection])
        self.txt_html.setTextCursor(cursor)
        self.txt_html.centerCursor()
        self.pending_scroll_line = line_number
        self.viewer_status.setText(
            f"Preview atualizado em {datetime.now().strftime('%H:%M:%S')} | linha {line_number}"
        )

    def copy_current_support_files(self, output_dir):
        if self.conversion_result is None:
            return

        if self.backend.chess_diagrams.uses_merida_style(self.conversion_result.diagram_style):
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

        with open(html_path, "w", encoding="utf-8") as file_obj:
            file_obj.write(html_text)

        with open(os.path.join(output_dir, "style.css"), "w", encoding="utf-8") as file_obj:
            file_obj.write(self.get_current_css_text())

    def get_manual_diagram_dir(self):
        diagram_dir = os.path.join(self.manual_diagram_root, "Diagrams")
        os.makedirs(diagram_dir, exist_ok=True)
        return diagram_dir

    def gerar_diagrama_no_html(self):
        pgn_text = self.txt_pgn.toPlainText().strip()
        html_text = self.txt_html.toPlainText()
        if not pgn_text or not html_text.strip():
            QMessageBox.warning(self.window, "Gerar Diagrama", "Gere o livro antes de inserir um diagrama.")
            return

        cursor = self.txt_html.textCursor()
        if cursor.hasSelection():  # A27: nunca substituir a linha selecionada
            cursor.setPosition(cursor.selectionEnd())
        insert_pos = cursor.position()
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
            QMessageBox.warning(self.window, "Gerar Diagrama", str(exc))

    def abrir(self):
        arq, _ = QFileDialog.getOpenFileName(self.window, "Abrir PGN", self.last_dir, "PGN (*.pgn)")
        if not arq:
            return
        self.remember_file_dir(arq)
        try:
            text, warning = self.backend.read_pgn_file(arq)
            self.txt_pgn.setPlainText(text)
            self.txt_pgn.document().setModified(False)
            self.current_pgn_path = arq
            self.recent_files = settings_schema.add_recent(self.recent_files, arq)
            self.save_user_settings()
            self.update_title()
            self.status_lbl.setText(f"PGN aberto: {os.path.basename(arq)}")
            if warning:
                QMessageBox.warning(self.window, "Codificação do arquivo", warning)
        except Exception as exc:
            QMessageBox.critical(self.window, "Erro", f"Não foi possível ler o arquivo: {exc}")

    def validar_pgn(self):
        texto = self.txt_pgn.toPlainText().strip()
        if not texto:
            self.warn_no_pgn()
            return

        issues = self.backend.validate_pgn(texto)
        report = self.backend.format_validation_report(issues)
        if issues:
            QMessageBox.warning(self.window, "Validação PGN", report)
            error_count = sum(1 for issue in issues if issue.severity == "error")
            warning_count = len(issues) - error_count
            self.status_lbl.setText(f"Validação: {plural(error_count, 'erro', 'erros')}, {plural(warning_count, 'aviso', 'avisos')}.")
        else:
            QMessageBox.information(self.window, "Validação PGN", report)
            self.status_lbl.setText("Validação: nenhum problema encontrado.")

    def selecionar_partidas(self):
        texto = self.txt_pgn.toPlainText().strip()
        if not texto:
            self.warn_no_pgn()
            return

        summaries = self.backend.scan_pgn_headers(texto)
        if not summaries:
            QMessageBox.warning(self.window, "Selecionar Partidas", "Nenhuma partida PGN foi encontrada.")
            return

        dialog = QDialog(self.window)
        dialog.setWindowTitle("Selecionar Partidas")
        dialog.resize(860, 520)
        layout = QVBoxLayout(dialog)

        filter_row = QHBoxLayout()
        player_input = QLineEdit()
        player_input.setPlaceholderText("Jogador")
        eco_input = QLineEdit()
        eco_input.setPlaceholderText("ECO")
        result_input = QLineEdit()
        result_input.setPlaceholderText("Resultado")
        filter_row.addWidget(QLabel("Filtros:"))
        filter_row.addWidget(player_input)
        filter_row.addWidget(eco_input)
        filter_row.addWidget(result_input)
        layout.addLayout(filter_row)

        table = QTableWidget(0, 7)
        table.setHorizontalHeaderLabels(["Usar", "#", "Brancas", "Pretas", "ECO", "Resultado", "Evento"])
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        layout.addWidget(table, 1)

        selected = set(self.selected_game_indexes or [summary.index for summary in summaries])
        visible_summaries = []

        def populate():
            nonlocal visible_summaries
            visible_summaries = self.backend.filter_game_summaries(
                summaries,
                player=player_input.text(),
                eco=eco_input.text(),
                result=result_input.text(),
            )
            table.setRowCount(len(visible_summaries))
            for row, summary in enumerate(visible_summaries):
                check_item = QTableWidgetItem()
                check_item.setFlags(
                    Qt.ItemFlag.ItemIsUserCheckable
                    | Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                )
                check_item.setCheckState(
                    Qt.CheckState.Checked if summary.index in selected else Qt.CheckState.Unchecked
                )
                table.setItem(row, 0, check_item)
                values = [
                    str(summary.index),
                    summary.white,
                    summary.black,
                    summary.eco,
                    summary.result,
                    summary.event,
                ]
                for col, value in enumerate(values, start=1):
                    table.setItem(row, col, QTableWidgetItem(value or ""))
            table.resizeColumnsToContents()

        def sync_visible_selection():
            for row, summary in enumerate(visible_summaries):
                item = table.item(row, 0)
                if item and item.checkState() == Qt.CheckState.Checked:
                    selected.add(summary.index)
                else:
                    selected.discard(summary.index)

        def apply_filters():
            sync_visible_selection()
            populate()

        player_input.textChanged.connect(lambda _text: apply_filters())
        eco_input.textChanged.connect(lambda _text: apply_filters())
        result_input.textChanged.connect(lambda _text: apply_filters())

        action_row = QHBoxLayout()
        select_visible_button = QPushButton("Marcar visíveis")
        clear_visible_button = QPushButton("Desmarcar visíveis")
        all_button = QPushButton("Marcar todas")
        none_button = QPushButton("Desmarcar todas")
        action_row.addWidget(select_visible_button)
        action_row.addWidget(clear_visible_button)
        action_row.addWidget(all_button)
        action_row.addWidget(none_button)
        action_row.addStretch(1)
        layout.addLayout(action_row)

        def set_visible_checked(checked):
            for row in range(table.rowCount()):
                item = table.item(row, 0)
                if item:
                    item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            sync_visible_selection()

        select_visible_button.clicked.connect(lambda: set_visible_checked(True))
        clear_visible_button.clicked.connect(lambda: set_visible_checked(False))
        all_button.clicked.connect(lambda: (selected.update(summary.index for summary in summaries), populate()))
        none_button.clicked.connect(lambda: (selected.clear(), populate()))

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        populate()
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        sync_visible_selection()
        self.selected_game_indexes = sorted(selected)
        total = len(summaries)
        chosen = len(self.selected_game_indexes)
        if chosen == total:
            self.selected_game_indexes = None
            self.status_lbl.setText(f"Seleção: todas as {plural(total, 'partida', 'partidas')}.")
        else:
            self.status_lbl.setText(f"Seleção: {chosen} de {plural(total, 'partida', 'partidas')}.")

    def limpar_cache_diagramas(self):
        diagram_dir = os.path.join(self.session_dir, "Diagrams")
        removed = self.backend.chess_diagrams.clear_diagram_cache(diagram_dir)
        QMessageBox.information(
            self.window,
            "Cache de Diagramas",
            f"{removed} arquivo(s) de cache removido(s) em:\n{diagram_dir}",
        )
        self.status_lbl.setText(f"Cache de diagramas limpo: {removed} arquivo(s).")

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
        if busy:
            self.progress_bar.setRange(0, 0)
        else:
            self.progress_bar.setRange(0, 1)
            self.progress_bar.setValue(1)

    def _start_job(self, status, fn, on_done):
        """Roda fn(progress, cancel_event) no worker; on_done(resultado) volta na thread da UI."""
        if self.worker.busy:
            QMessageBox.information(self.window, "Processamento", "Já existe uma tarefa em andamento.")
            return False
        self.set_busy(True)
        self.status_lbl.setText(status)
        self._job_handlers[self.worker.submit(fn)] = on_done
        self.queue_timer.start(100)
        return True

    def check_queue(self):
        for kind, job_id, data in self.worker.drain():
            if kind == "status":
                self.status_lbl.setText(data)
                continue
            handler = self._job_handlers.pop(job_id, None)
            self.set_busy(self.worker.busy)
            if kind == "error":
                self.status_lbl.setText("Falha na tarefa.")
                QMessageBox.critical(self.window, "Erro", data)
            elif handler is not None:
                handler(data)
        if not self.worker.busy and not self._job_handlers:
            self.queue_timer.stop()

    def show_result(self, message):
        if message.tone == "info":
            QMessageBox.information(self.window, message.title, message.text)
            return
        box = QMessageBox(QMessageBox.Warning, message.title, message.text, parent=self.window)
        box.setDetailedText(message.details)
        box.exec()

    def iniciar_processamento(self):
        texto = self.txt_pgn.toPlainText().strip()
        if not texto:
            # UI-RF-02: sem caixa; o foco vai ao editor e o motivo aparece no status.
            self.status_lbl.setText("Abra ou cole um PGN para gerar o livro.")
            self.txt_pgn.setFocus()
            return
        if self.worker.busy:
            QMessageBox.information(self.window, "Processamento", "Já existe uma tarefa em andamento.")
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

        def convert(progress, cancel):
            return self.backend.convert_pgn(
                texto, output_dir=output_dir, progress_callback=progress, cancel_event=cancel, **options
            )

        status = "Gerando o livro… A prévia mostra a versão anterior." if self.txt_html.toPlainText().strip() else "Gerando o livro…"
        self._start_job(status, convert, lambda result: self._on_processing_done(result, key))

    def _on_processing_done(self, result, key):
        if self._cancel_requested:
            self._cancel_requested = False
            self.status_lbl.setText("Geração cancelada. O livro anterior foi mantido.")
            return
        self.conversion_result = result
        self._result_key = key
        self.blocks = result.blocks
        self.populate_game_navigation(result.summaries)
        self.status_lbl.setText(status_text(result))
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
        self.status_lbl.setText("Cancelando ao fim da etapa atual...")

    def _export(self, texto, path, writer, label):
        """Grava path no worker; reaproveita a conversao se as entradas nao mudaram."""
        key = self._conversion_key(texto)
        cached = self.conversion_result if key == self._result_key else None
        options = self._conversion_options()
        # D7: EPUB, DOCX e PDF saem sempre do modelo; edicoes do HTML nao entram (1.7).
        note = (f"\n\nO {label} foi feito a partir do PGN; as edições do HTML não entram nele."
                if self.html_edited() else "")

        def export(progress, cancel):
            if cached is not None:
                writer(path, cached)
                return cached
            return self.backend.export_book(texto, path, writer, **options)

        self._start_job(
            f"Gerando {label}...",
            export,
            lambda result: self.show_result(result_message(result, "Sucesso", f"{label} criado: {path}{note}")),
        )

    def close_session(self):
        """Encerra o worker e apaga as pastas temporarias da sessao (C3, M21)."""
        self.worker.shutdown()
        for temp in (self.session_temp, self.manual_diagram_temp):
            temp.cleanup()

    def preview(self):
        if not self.txt_html.toPlainText().strip():
            QMessageBox.warning(self.window, "Sem livro", "Gere o livro primeiro (F5).")
            return

        try:
            html_path = os.path.join(self.session_dir, "preview.html")
            self.write_current_html_bundle(html_path)
            webbrowser.open("file://" + html_path)
        except Exception as exc:
            QMessageBox.critical(self.window, "Erro no Preview", str(exc))

    def salvar_html(self):
        if not self.txt_html.toPlainText().strip():
            QMessageBox.warning(self.window, "Sem livro", "Gere o livro primeiro (F5).")
            return
        if not self.require_cover_text():
            return

        arq, _ = QFileDialog.getSaveFileName(
            self.window,
            "Salvar HTML",
            self.initial_file_path("livro.html"),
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
            QMessageBox.information(self.window, "OK!", "HTML + CSS salvos com sucesso!")
        except Exception as exc:
            QMessageBox.critical(self.window, "Erro ao Salvar", str(exc))

    def salvar_epub(self):
        texto = self.txt_pgn.toPlainText().strip()
        if not texto:
            self.warn_no_pgn()
            return
        arq, _ = QFileDialog.getSaveFileName(
            self.window,
            "Salvar EPUB",
            self.initial_file_path("livro.epub"),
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
            lambda path, book: self.backend.write_epub_file(path, book, css_text=css_text, info=info),
            "EPUB",
        )

    def salvar_docx(self):
        if not self.backend.HAS_DOCX:
            python_exe = sys.executable or "python"
            QMessageBox.critical(
                self.window,
                "DOCX indisponível",
                "A exportação DOCX exige o pacote 'python-docx' no mesmo Python que executa o programa.\n\n"
                f"Python em uso:\n{python_exe}\n\n"
                "Instale com:\n"
                f"\"{python_exe}\" -m pip install python-docx",
            )
            return

        texto = self.txt_pgn.toPlainText().strip()
        if not texto:
            self.warn_no_pgn()
            return

        arq, _ = QFileDialog.getSaveFileName(
            self.window,
            "Salvar DOCX",
            self.initial_file_path("livro.docx"),
            "DOCX (*.docx)",
        )
        if not arq:
            return
        if not self.require_cover_text():
            return
        self.remember_file_dir(arq)
        info = self.get_book_info()
        self._export(texto, arq, lambda path, book: self.backend.write_docx_file(path, book, info=info), "DOCX")

    def salvar_pdf(self):
        texto = self.txt_pgn.toPlainText().strip()
        if not texto:
            self.warn_no_pgn()
            return

        arq, _ = QFileDialog.getSaveFileName(
            self.window,
            "Salvar PDF",
            self.initial_file_path("livro.pdf"),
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
            texto, arq, lambda path, book: self.backend.write_pdf_file(path, book, css_text=css_text, info=info),
            "PDF",
        )

    def load_css_file(self):
        arq, _ = QFileDialog.getOpenFileName(
            self.window,
            "Carregar CSS",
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
            QMessageBox.critical(self.window, "Erro CSS", str(exc))

    def save_css_file(self):
        css_text = self.get_current_css_text()
        if not css_text.strip():
            QMessageBox.warning(self.window, "Sem CSS", "Não há CSS para salvar.")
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
            QMessageBox.critical(self.window, "Erro CSS", str(exc))

    def run(self):
        self.window.show()
        return self.qt_app.exec()
