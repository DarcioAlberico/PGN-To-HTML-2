import json
import os
import re
import shutil
import sys
import tempfile
import time
import webbrowser
from datetime import datetime

from PySide6.QtCore import QTimer, QUrl, Qt, Signal
from PySide6.QtGui import (
    QAction,
    QDesktopServices,
    QColor,
    QFont,
    QFontDatabase,
    QKeySequence,
    QPalette,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextCursor,
    QTextFormat,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDockWidget,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QToolBar,
    QToolButton,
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
    from . import a11y, preview_html, settings_schema, theme_presets, ui_actions, ui_theme
    from .models import BookInfo
    from .ui_messages import parse_progress, plural, result_message, status_text
    from .worker import BackgroundWorker
except ImportError:
    import cover
    from app_settings import ensure_settings_dir, get_settings_load_candidates, get_settings_path, get_user_config_dir
    from game_html import INLINE_COMMENT_MAX
    from html_export import replace_cover_html
    import a11y
    import preview_html
    import settings_schema
    import theme_presets
    import ui_actions
    import ui_theme
    from models import BookInfo
    from ui_messages import parse_progress, plural, result_message, status_text
    from worker import BackgroundWorker


VIEWER_LINE_CLICK_PREFIX = "CODEx_VIEWER_LINE:"
VIEWER_CONTEXT_PREFIX = "CODEx_VIEWER_CONTEXT:"  # clique direito: linha para o menu de contexto (2.4)


def _build_dom_click_bridge_script():
    return f"""
(() => {{
    if (window.__codexViewerClickBridgeInstalled) return true;
    window.__codexViewerClickBridgeInstalled = true;

    const lineAt = (event) => {{
        let el = event.target;
        if (!el) return 0;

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

        if (!tagged) return 0;
        return parseInt(tagged.getAttribute('data-source-line'), 10) || 0;
    }};

    document.addEventListener('click', (event) => {{
        const line = lineAt(event);
        if (line > 0) console.info('{VIEWER_LINE_CLICK_PREFIX}' + line);
    }}, true);
    document.addEventListener('contextmenu', (event) => {{
        const line = lineAt(event);
        if (line > 0) console.info('{VIEWER_CONTEXT_PREFIX}' + line);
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
        self.context_line_callback = None

    def javaScriptConsoleMessage(self, level, message, line_number, source_id):
        if self.context_line_callback and isinstance(message, str) and message.startswith(VIEWER_CONTEXT_PREFIX):
            try:
                self.context_line_callback(int(message[len(VIEWER_CONTEXT_PREFIX):]))
            except (TypeError, ValueError):
                pass
            return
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

    menu_filler = None  # funcao(menu) que acrescenta as acoes da janela ao menu de contexto

    def contextMenuEvent(self, event):
        menu = self.createStandardContextMenu()
        if self.menu_filler is not None:
            self.menu_filler(menu)
        menu.exec(event.globalPos())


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
    extra_actions = ()  # acoes da janela no fim do menu de contexto (Inserir diagrama aqui, 2.4)

    def build_context_menu(self):
        menu = self.createStandardContextMenu()
        if self.extra_actions:
            menu.addSeparator()
            for action in self.extra_actions:
                menu.addAction(action)
        return menu

    def contextMenuEvent(self, event):
        self.build_context_menu().exec(event.globalPos())

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.LeftButton:
            self.leftClicked.emit()


class MainWindow(QMainWindow):
    """Janela principal: guarda de fechamento (UI-RF-06), largura (faixas da §4.2) e
    arquivos soltos sobre ela (UI-RF-10)."""

    close_guard = None
    resize_hook = None
    drop_hook = None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.resize_hook is not None:
            self.resize_hook(event.size().width())

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if paths and self.drop_hook is not None:
            self.drop_hook(paths)
            event.acceptProposedAction()

    def closeEvent(self, event):
        if self.close_guard is not None and not self.close_guard():
            event.ignore()
            return
        super().closeEvent(event)


class BookDock(QDockWidget):
    """Dock do painel do livro: avisa quando o usuario o fecha (o X), para a largura nao o reabrir."""

    closed_by_user = None

    def closeEvent(self, event):
        super().closeEvent(event)
        if self.closed_by_user is not None:
            self.closed_by_user()


APP_TITLE = "PGN → Livro de Xadrez"
CODE_FONT_FAMILIES = ("Cascadia Mono", "Consolas")


def code_font(point_size=10):
    """Fonte dos editores (A12, §5.2): Cascadia Mono, Consolas ou a monoespacada do sistema."""
    families = set(QFontDatabase.families())
    for family in CODE_FONT_FAMILIES:
        if family in families:
            return QFont(family, point_size)
    font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    font.setPointSize(point_size)
    return font


def set_variant(widget, variant):
    """Variante visual (primary, danger, chip) lida pela folha de estilo; repolir aplica na hora."""
    widget.setProperty("variant", variant)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def build_stylesheet(scheme=None):
    """Folha unica da janela: so as variantes; o resto vem do estilo do sistema (P5)."""
    colors = scheme or ui_theme.LIGHT
    return (
        f'QToolButton[variant="primary"] {{ background: {colors["accent.bg"]}; color: {colors["accent.fg"]};'
        f' font-weight: 600; border-radius: 6px; padding: 5px 14px; }}'
        f'QToolButton[variant="primary"]:hover {{ background: {colors["accent.bg"]}; }}'
        f'QToolButton[variant="primary"]:focus {{ outline: none; border: 2px solid {colors["focus.gap"]}; }}'
        f'QToolButton[variant="danger"] {{ background: {colors["danger.bg"]}; color: {colors["danger.fg"]};'
        f' font-weight: 600; border: 1px solid {colors["danger.fg"]}; border-radius: 6px; padding: 4px 13px; }}'
        f'QToolButton[variant="section"] {{ border: none; background: transparent; padding: 2px 0px; }}'
        f'QToolButton[variant="section"]:focus {{ border: 1px solid {colors["focus.ring"]}; border-radius: 4px; }}'
        f'QToolButton[variant="chip"] {{ background: {colors["accent.subtle"]}; color: {colors["text.primary"]};'
        f' border: 1px solid {colors["border.control"]}; border-radius: 6px; padding: 3px 10px; }}'
    )


class PgnEditor(QPlainTextEdit):
    """Editor do PGN: arquivo solto sobre ele abre o arquivo, em vez de colar o caminho."""

    files_dropped = None

    def canInsertFromMimeData(self, source):
        return source.hasUrls() or super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source):
        paths = [url.toLocalFile() for url in source.urls() if url.isLocalFile()] if source.hasUrls() else []
        if paths and self.files_dropped is not None:
            self.files_dropped(paths)
            return
        super().insertFromMimeData(source)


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
        self.window.setStyleSheet(build_stylesheet())
        self._initial_size()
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
            "Partidas comentadas": "book",
            "Só exercícios": "exercises",
            "Partidas e exercícios": "both",
        }
        self.last_export_path = None
        self._busy_since = 0.0
        self._generating = False
        self._preview_failed = False
        self._generated_inputs = None
        self._banner_action = None
        self._preview_context_line = None
        self._region_focus = {}
        self._progress_quarter = -1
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

    # ------------------------------------------------------------ montagem da janela (G1 1.11, G2 2.3)

    # id da acao (ui_actions) -> metodo
    ACTION_HANDLERS = {
        "open_pgn": "abrir",
        "save_pgn": "salvar_pgn",
        "save_pgn_as": "salvar_pgn_como",
        "export_html": "salvar_html",
        "export_epub": "salvar_epub",
        "export_docx": "salvar_docx",
        "export_pdf": "salvar_pdf",
        "open_browser": "preview",
        "open_last_folder": "open_last_export_folder",
        "quit": "quit_window",
        "find": "find_in_editor",
        "go_to_line": "go_to_line",
        "focus_book": "focus_book_panel",
        "focus_source": "focus_source",
        "focus_preview": "focus_preview",
        "toggle_wrap": "toggle_wrap",
        "next_region": "focus_next_region",
        "prev_region": "focus_prev_region",
        "generate": "on_generate",
        "cancel": "on_cancel_action",
        "validate": "validar_pgn",
        "choose_games": "selecionar_partidas",
        "insert_diagram": "gerar_diagrama_no_html",
        "cover": "open_cover_editor",
        "clear_temp": "limpar_cache_diagramas",
        "shortcuts_help": "show_shortcuts",
        "about": "show_about",
    }
    # separador antes destas acoes no menu
    MENU_SEPARATORS = {"export_html", "open_browser", "quit", "next_region", "toggle_wrap", "validate", "cover"}

    def _build_ui(self):
        self._build_actions()
        self._build_menus()
        self._build_toolbar()
        self._build_status_bar()

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setObjectName("main_splitter")
        self.splitter.setChildrenCollapsible(False)
        self.window.setCentralWidget(self.splitter)

        # Painel do livro como dock a esquerda (2.2): fechavel, nem flutuante nem movel (R2-04).
        self.book_panel = BookDock("Livro", self.window)
        self.book_panel.setObjectName("book_dock")
        self.book_panel.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.book_panel.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea)
        self.book_panel.setWidget(self._build_book_panel())
        self.book_panel.closed_by_user = self.on_book_panel_closed
        self.window.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.book_panel)
        self.left_tabs = QTabWidget()
        self.left_tabs.setDocumentMode(True)
        self.splitter.addWidget(self.left_tabs)
        self._build_tabs()
        self._build_preview_panel()
        self.splitter.addWidget(self.viewer_tab)
        self.preview_placement = "side"
        for index in range(2):
            self.splitter.setStretchFactor(index, 1)
        self.splitter.setSizes([560, 610])
        self.left_tabs.currentChanged.connect(self.on_left_tab_changed)

        insert = self.actions["insert_diagram"]
        for widget in (self.txt_html, self.viewer_tab):
            widget.addAction(insert)
        self.txt_html.extra_actions = (insert,)
        self.html_view.menu_filler = self.fill_preview_menu
        self.html_view.page().context_line_callback = self.on_viewer_context_line
        self.window.resize_hook = self.on_window_resized
        self.window.drop_hook = self.open_dropped
        self.window.setAcceptDrops(True)
        self.apply_user_settings(self.user_settings)
        for signal in (self.book_title_edit.editingFinished, self.book_author_edit.editingFinished,
                       self.book_footer_edit.editingFinished, self.inline_limit_spin.valueChanged,
                       self.diagram_style_combo.currentIndexChanged, self.exercise_mode_combo.currentIndexChanged,
                       self.engine_enabled_checkbox.toggled, self.engine_path_edit.editingFinished,
                       self.engine_depth_spin.valueChanged, self.txt_pgn.textChanged, self.txt_html.textChanged):
            signal.connect(self.update_preview_banner)
        self.update_preview_banner()

    def _build_actions(self):
        self.actions = {}
        for spec in ui_actions.ACTIONS:
            action = QAction(spec.text, self.window)
            action.setObjectName(f"action_{spec.id}")
            if spec.shortcuts:
                action.setShortcuts([QKeySequence(key) for key in spec.shortcuts])
            action.setToolTip(ui_actions.tooltip(spec))
            action.setStatusTip(ui_actions.tooltip(spec))
            action.setCheckable(spec.checkable)
            if spec.context == "html":
                action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            else:
                self.window.addAction(action)  # atalho vale com qualquer widget da janela em foco
            handler = getattr(self, self.ACTION_HANDLERS[spec.id])
            action.triggered.connect(lambda _checked=False, run=handler: run())
            self.actions[spec.id] = action
        # Acoes desligadas enquanto ha trabalho; Cancelar so liga durante o trabalho.
        self.action_buttons = [self.actions[spec.id] for spec in ui_actions.ACTIONS if spec.idle_only]
        self.cancel_button = self.actions["cancel"]
        self.cancel_button.setEnabled(False)

    def _build_menus(self):
        bar = self.window.menuBar()
        menus = {key: bar.addMenu(title) for key, title in ui_actions.MENUS}
        for spec in ui_actions.ACTIONS:
            menu = menus[spec.menu]
            if spec.id in self.MENU_SEPARATORS:
                menu.addSeparator()
            menu.addAction(self.actions[spec.id])
            if spec.id == "open_pgn":
                self.recent_menu = menu.addMenu("Abr&ir recente")
                self.recent_menu.aboutToShow.connect(self.populate_recent_menu)
        self.menus = menus

    def populate_recent_menu(self):
        self.recent_menu.clear()
        self.recent_files = settings_schema.existing_recent(self.recent_files, os.path.isfile)
        if not self.recent_files:
            empty = self.recent_menu.addAction("Nenhum arquivo recente")
            empty.setEnabled(False)
            return
        for number, path in enumerate(self.recent_files, start=1):
            action = self.recent_menu.addAction(f"&{number} {os.path.basename(path)}")
            action.setToolTip(path)
            action.triggered.connect(lambda _checked=False, p=path: self.open_pgn_path(p))

    def _build_toolbar(self):
        toolbar = QToolBar("Ações", self.window)
        toolbar.setObjectName("main_toolbar")
        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.window.addToolBar(toolbar)
        self.toolbar = toolbar
        # Painel recolhido em tela media: um botao visivel o traz de volta (alem de Ctrl+1).
        self.toolbar_show_panel = QAction("Dados do livro", self.window)
        self.toolbar_show_panel.setToolTip("Mostrar os dados do livro (Ctrl+1)")
        self.toolbar_show_panel.triggered.connect(self.focus_book_panel)
        self.toolbar_show_panel.setVisible(False)
        toolbar.addAction(self.toolbar_show_panel)
        toolbar.addAction(self.actions["open_pgn"])
        # Gerar e Cancelar ocupam o mesmo lugar (UI-RF-02): botoes proprios da barra, para o
        # menu continuar mostrando os dois.
        self.toolbar_generate = QAction("Gerar livro", self.window)
        self.toolbar_generate.setToolTip(self.actions["generate"].toolTip())
        self.toolbar_generate.triggered.connect(self.on_generate)
        self.toolbar_cancel = QAction("Cancelar", self.window)
        self.toolbar_cancel.setToolTip(self.actions["cancel"].toolTip())
        self.toolbar_cancel.triggered.connect(self.on_cancel_action)
        toolbar.addAction(self.toolbar_generate)
        toolbar.addAction(self.toolbar_cancel)
        self.toolbar_cancel.setVisible(False)
        set_variant(toolbar.widgetForAction(self.toolbar_generate), "primary")
        set_variant(toolbar.widgetForAction(self.toolbar_cancel), "danger")
        toolbar.addSeparator()

        self.export_menu = QMenu("Exportar", self.window)
        for action_id in ("export_html", "export_epub", "export_docx", "export_pdf"):
            self.export_menu.addAction(self.actions[action_id])
        self.export_button = QToolButton()
        self.export_button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.export_button.setMenu(self.export_menu)
        self.export_button.setDefaultAction(self.actions["export_pdf"])
        self.export_button.setAccessibleName("Exportar")
        toolbar.addWidget(self.export_button)
        toolbar.addAction(self.actions["open_browser"])

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)
        self.games_chip = QToolButton()
        self.games_chip.setText("Partidas: todas")
        self.games_chip.setToolTip("Escolher as partidas que entram no livro")
        self.games_chip.clicked.connect(self.selecionar_partidas)
        set_variant(self.games_chip, "chip")
        toolbar.addWidget(self.games_chip)
        for button in toolbar.findChildren(QToolButton):
            if button.objectName() == "qt_toolbar_ext_button":
                button.setAccessibleName("Mais ações")
                button.setToolTip("Mais ações")

    def _build_status_bar(self):
        bar = self.window.statusBar()
        self.status_lbl = QLabel("Abra, cole ou arraste um PGN para começar.")
        self.status_lbl.setAccessibleName("Status")
        bar.addWidget(self.status_lbl, 1)
        self.open_folder_button = QPushButton("Abrir pasta")
        self.open_folder_button.setFlat(True)
        self.open_folder_button.setToolTip("Abrir a pasta do último arquivo exportado")
        self.open_folder_button.clicked.connect(self.open_last_export_folder)
        self.open_folder_button.hide()
        bar.addPermanentWidget(self.open_folder_button)
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setMaximumWidth(220)
        self.progress_bar.setAccessibleName("Progresso")
        self.progress_bar.hide()  # ociosa ela nao aparece (A06)
        bar.addPermanentWidget(self.progress_bar)

    def _section_label(self, text):
        label = QLabel(text)
        font = label.font()
        font.setBold(True)
        label.setFont(font)
        label.setForegroundRole(QPalette.ColorRole.PlaceholderText)
        return label

    def _form(self, layout, title):
        """Secao recolhivel (2.2): botao com seta e nome que diz se esta aberta; recolhida, mostra o resumo."""
        button = QToolButton()
        button.setText(title)
        button.setCheckable(True)
        button.setChecked(True)
        button.setAutoRaise(True)
        button.setArrowType(Qt.ArrowType.DownArrow)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        font = button.font()
        font.setBold(True)
        button.setFont(font)
        button.setAccessibleName(f"{title}, aberta")
        set_variant(button, "section")
        layout.addWidget(button)
        content = QWidget()
        form = QFormLayout(content)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(4)
        layout.addWidget(content)
        button.toggled.connect(lambda checked, t=title: self.on_section_toggled(t, checked))
        self.sections[title] = (button, content)
        return form

    def section_summary(self, title):
        if title == "Aparência":
            return f"{self.css_preset_combo.currentText()}, {self.comments_combo.currentText().lower()}"
        if title == "Conteúdo e análise":
            motor = "motor ligado" if self.engine_enabled_checkbox.isChecked() else "motor desligado"
            return f"{self.exercise_mode_combo.currentText()}, {motor}"
        return self.get_book_title()

    def on_section_toggled(self, title, opened):
        button, content = self.sections[title]
        content.setVisible(opened)
        button.setArrowType(Qt.ArrowType.DownArrow if opened else Qt.ArrowType.RightArrow)
        button.setText(title if opened else f"{title}: {self.section_summary(title)}")
        button.setAccessibleName(f"{title}, {'aberta' if opened else 'recolhida'}")
        self.save_user_settings()

    def on_book_panel_closed(self):
        """Fechado pelo usuario (X): a largura da janela nao o reabre; o foco volta a fonte."""
        self._panel_user_closed = True
        self.toolbar_show_panel.setVisible(True)
        self.focus_source()

    def _build_book_panel(self):
        """Opcoes do livro num painel lateral (UI-RF-11): rotulo acima do campo, mnemonicos."""
        settings = self.user_settings
        self.sections = {}
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 8, 12, 12)
        layout.setSpacing(8)

        form = self._form(layout, "Dados do livro")
        self.book_title_edit = QLineEdit(settings.get("book_title") or DEFAULT_BOOK_TITLE)
        self.book_title_edit.editingFinished.connect(self.save_user_settings)
        form.addRow("&Título", self.book_title_edit)
        self.book_author_edit = QLineEdit(settings.get("book_author") or "")
        self.book_author_edit.setPlaceholderText("Opcional")
        self.book_author_edit.editingFinished.connect(self.save_user_settings)
        form.addRow("Aut&or", self.book_author_edit)
        self.book_footer_edit = QLineEdit(settings.get("book_footer") or "")
        self.book_footer_edit.setPlaceholderText("Texto no fim do livro")
        self.book_footer_edit.editingFinished.connect(self.save_user_settings)
        form.addRow("&Rodapé", self.book_footer_edit)
        self.inline_limit_spin = QSpinBox()
        self.inline_limit_spin.setRange(0, 1000)
        self.inline_limit_spin.setSuffix(" caracteres")
        self.inline_limit_spin.setSpecialValueText("nunca")
        self.inline_limit_spin.setValue(int(settings.get("inline_comment_max", INLINE_COMMENT_MAX)))
        self.inline_limit_spin.setToolTip("Comentários até este tamanho ficam no parágrafo dos lances")
        self.inline_limit_spin.valueChanged.connect(self.save_user_settings)
        form.addRow("Co&mentário curto na mesma linha até", self.inline_limit_spin)
        cover_row = QWidget()
        cover_layout = QHBoxLayout(cover_row)
        cover_layout.setContentsMargins(0, 0, 0, 0)
        self.cover_button = QPushButton("Ca&pa do livro…")
        self.cover_button.setToolTip("Criar ou editar a capa do livro (título e autor obrigatórios)")
        self.cover_button.clicked.connect(self.open_cover_editor)
        cover_layout.addWidget(self.cover_button)
        self.cover_status_lbl = QLabel()
        cover_layout.addWidget(self.cover_status_lbl, 1)
        form.addRow(cover_row)
        self.update_cover_status()

        form = self._form(layout, "Aparência")
        # Tema e estilo dos comentarios sao dois eixos (1.8, UI-RF-11); css_preset_combo e o tema.
        self.css_preset_combo = QComboBox()
        for preset_value, label_text in theme_presets.THEMES:
            self.css_preset_combo.addItem(label_text, preset_value)
        self.css_preset_combo.currentIndexChanged.connect(self.on_css_preset_changed)
        form.addRow("Tema &do livro", self.css_preset_combo)
        self.comments_combo = QComboBox()
        for style_value, label_text in theme_presets.COMMENT_STYLES:
            self.comments_combo.addItem(label_text, style_value)
        self.comments_combo.currentIndexChanged.connect(self.on_comments_changed)
        form.addRow("E&stilo dos comentários", self.comments_combo)
        self.diagram_style_combo = QComboBox()
        for label_text, style_value in self.diagram_style_options.items():
            self.diagram_style_combo.addItem(label_text, style_value)
        self.diagram_style_combo.currentIndexChanged.connect(self.on_diagram_style_changed)
        self.diagram_style_combo.currentIndexChanged.connect(self.save_user_settings)
        form.addRow("Dia&gramas", self.diagram_style_combo)

        form = self._form(layout, "Conteúdo e análise")
        self.exercise_mode_combo = QComboBox()
        for label_text, mode_value in self.exercise_mode_options.items():
            self.exercise_mode_combo.addItem(label_text, mode_value)
        self.exercise_mode_combo.currentIndexChanged.connect(self.save_user_settings)
        form.addRow("&Conteúdo", self.exercise_mode_combo)
        self.engine_enabled_checkbox = QCheckBox("Usar a&nálise com motor")
        self.engine_enabled_checkbox.setChecked(bool(settings.get("engine_enabled", False)))
        self.engine_enabled_checkbox.toggled.connect(self.save_user_settings)
        self.engine_enabled_checkbox.toggled.connect(self.validate_engine_path)
        form.addRow(self.engine_enabled_checkbox)
        engine_row = QWidget()
        engine_layout = QHBoxLayout(engine_row)
        engine_layout.setContentsMargins(0, 0, 0, 0)
        self.engine_path_edit = QLineEdit(settings.get("engine_path", ""))
        self.engine_path_edit.setPlaceholderText("stockfish.exe")
        self.engine_path_edit.setAccessibleName("Executável do motor")  # rotulo da linha nomeia o grupo
        self.engine_path_edit.editingFinished.connect(self.save_user_settings)
        self.engine_path_edit.editingFinished.connect(self.validate_engine_path)
        engine_layout.addWidget(self.engine_path_edit, 1)
        engine_browse_button = QPushButton("Escol&her…")
        engine_browse_button.setAccessibleName("Escolher o executável do motor")
        engine_browse_button.clicked.connect(self.choose_engine_path)
        engine_layout.addWidget(engine_browse_button)
        engine_label = QLabel("E&xecutável do motor")
        engine_label.setBuddy(self.engine_path_edit)
        form.addRow(engine_label, engine_row)
        self.engine_error_lbl = QLabel()
        self.engine_error_lbl.setWordWrap(True)
        self.engine_error_lbl.setForegroundRole(QPalette.ColorRole.BrightText)
        self.engine_error_lbl.hide()
        form.addRow(self.engine_error_lbl)
        self.engine_depth_spin = QSpinBox()
        self.engine_depth_spin.setRange(1, 30)
        self.engine_depth_spin.setValue(int(settings.get("engine_depth", 12) or 12))
        self.engine_depth_spin.valueChanged.connect(self.save_user_settings)
        form.addRow("Profund&idade (1 a 30)", self.engine_depth_spin)
        layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setObjectName("book_panel_scroll")
        scroll.setWidget(panel)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setMinimumWidth(240)
        scroll.setMaximumWidth(380)
        self.validate_engine_path()
        return scroll

    def _editor_bar(self, *buttons):
        bar = QHBoxLayout()
        bar.setContentsMargins(0, 0, 0, 0)
        for button in buttons:
            bar.addWidget(button)
        bar.addStretch(1)
        return bar

    def _build_tabs(self):
        pgn_tab = QWidget()
        pgn_layout = QVBoxLayout(pgn_tab)
        pgn_layout.setContentsMargins(8, 8, 8, 8)
        pgn_layout.setSpacing(6)
        self.txt_pgn = self._make_editor(editor_class=PgnEditor)
        self.txt_pgn.files_dropped = self.open_dropped
        self.txt_pgn.setPlaceholderText("Abra, cole ou arraste um arquivo .pgn para cá.")
        self.txt_pgn.setTabChangesFocus(True)  # sem armadilha de foco (2.1.2)
        self.txt_pgn.setAccessibleName("Editor do PGN")
        pgn_layout.addWidget(self.txt_pgn, 1)
        self.left_tabs.addTab(pgn_tab, "PGN")

        html_tab = self.html_tab = QWidget()
        html_layout = QVBoxLayout(html_tab)
        html_layout.setContentsMargins(8, 8, 8, 8)
        html_layout.setSpacing(6)
        self.insert_diagram_button = QToolButton()
        self.insert_diagram_button.setDefaultAction(self.actions["insert_diagram"])
        html_layout.addLayout(self._editor_bar(self.insert_diagram_button))
        self.txt_html = self._make_editor(editor_class=ClickAwarePlainTextEdit)
        self.txt_html.setAccessibleName("Editor do HTML")
        self.txt_html.setAccessibleDescription("Tab insere tabulação. Ctrl+2 ou Ctrl+3 sai do editor.")
        self.txt_html.textChanged.connect(self.on_html_modified)
        self.txt_html.leftClicked.connect(self.on_html_editor_clicked)
        self.html_highlighter = HtmlEditorHighlighter(self.txt_html.document())
        html_layout.addWidget(self.txt_html, 1)
        self.left_tabs.addTab(html_tab, "HTML")

        css_tab = QWidget()
        css_layout = QVBoxLayout(css_tab)
        css_layout.setContentsMargins(8, 8, 8, 8)
        css_layout.setSpacing(6)
        load_button = QPushButton("Abrir CSS…")
        load_button.clicked.connect(self.load_css_file)
        save_button = QPushButton("Salvar CSS…")
        save_button.clicked.connect(self.save_css_file)
        restore_button = QPushButton("Restaurar o tema")
        restore_button.setToolTip("Voltar ao CSS do tema e do estilo de comentários escolhidos")
        restore_button.clicked.connect(self.restore_theme_css)
        css_layout.addLayout(self._editor_bar(load_button, save_button, restore_button))
        self.txt_css = self._make_editor()
        self.txt_css.setAccessibleName("Editor do CSS")
        self.txt_css.setAccessibleDescription("Tab insere tabulação. Ctrl+2 ou Ctrl+3 sai do editor.")
        self.txt_css.textChanged.connect(self.on_css_modified)
        css_layout.addWidget(self.txt_css, 1)
        self.left_tabs.addTab(css_tab, "CSS")

    def _build_preview_panel(self):
        self.viewer_tab = QWidget()
        self.viewer_tab.setObjectName("preview_panel")
        viewer_layout = QVBoxLayout(self.viewer_tab)
        viewer_layout.setContentsMargins(8, 8, 8, 8)
        viewer_layout.setSpacing(6)

        first_row = QHBoxLayout()
        first_row.addWidget(self._section_label("Prévia"))
        go_label = QLabel("Ir para")
        first_row.addWidget(go_label)
        self.game_nav_combo = QComboBox()
        self.game_nav_combo.setMinimumWidth(140)
        self.game_nav_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.game_nav_combo.setMinimumContentsLength(14)
        self.game_nav_combo.addItem("Todas", "")
        self.game_nav_combo.currentIndexChanged.connect(self.on_game_nav_changed)
        go_label.setBuddy(self.game_nav_combo)
        first_row.addWidget(self.game_nav_combo, 1)
        viewer_layout.addLayout(first_row)

        second_row = QHBoxLayout()
        mode_label = QLabel("Simular")
        second_row.addWidget(mode_label)
        self.viewer_mode_combo = QComboBox()
        self.viewer_mode_combo.addItem("Navegador", "normal")
        self.viewer_mode_combo.addItem("Folha A4", "a4")
        self.viewer_mode_combo.addItem("Tela estreita", "ereader")
        self.viewer_mode_combo.currentIndexChanged.connect(self.on_viewer_mode_changed)
        self.viewer_mode_combo.currentIndexChanged.connect(self.save_user_settings)
        mode_label.setBuddy(self.viewer_mode_combo)
        second_row.addWidget(self.viewer_mode_combo)
        zoom_label = QLabel("Zoom")
        second_row.addWidget(zoom_label)
        self.viewer_zoom_combo = QComboBox()
        for label, factor in (("75%", 0.75), ("100%", 1.0), ("125%", 1.25), ("150%", 1.5), ("200%", 2.0)):
            self.viewer_zoom_combo.addItem(label, factor)
        self.viewer_zoom_combo.setCurrentIndex(1)
        self.viewer_zoom_combo.currentIndexChanged.connect(self.on_viewer_zoom_changed)
        self.viewer_zoom_combo.currentIndexChanged.connect(self.save_user_settings)
        zoom_label.setBuddy(self.viewer_zoom_combo)
        second_row.addWidget(self.viewer_zoom_combo)
        self.auto_viewer_checkbox = QCheckBox("Automático")
        self.auto_viewer_checkbox.setToolTip("Atualizar a prévia a cada mudança")
        self.auto_viewer_checkbox.setChecked(True)
        self.auto_viewer_checkbox.toggled.connect(self.on_auto_viewer_toggle)
        self.auto_viewer_checkbox.toggled.connect(self.save_user_settings)
        second_row.addWidget(self.auto_viewer_checkbox)
        second_row.addStretch(1)
        refresh_button = QPushButton("Atualizar")
        refresh_button.setToolTip("Atualizar a prévia agora")
        refresh_button.clicked.connect(self.refresh_html_viewer_now)
        second_row.addWidget(refresh_button)
        viewer_layout.addLayout(second_row)

        status_row = QHBoxLayout()
        self.viewer_status = QLabel("Preview aguardando HTML...")
        self.viewer_status.setForegroundRole(QPalette.ColorRole.PlaceholderText)
        self.viewer_status.setWordWrap(True)
        status_row.addWidget(self.viewer_status, 1)
        self.full_viewer_button = QPushButton("Carregar o documento inteiro")
        self.full_viewer_button.clicked.connect(self.refresh_full_html_viewer)
        self.full_viewer_button.hide()  # so com a previa parcial (UI-RF-12)
        status_row.addWidget(self.full_viewer_button)
        viewer_layout.addLayout(status_row)

        # Faixa de estado da previa (2.3, UI-RF-12): vazia, gerando, desatualizada, falha.
        self.preview_banner = QFrame()
        self.preview_banner.setObjectName("preview_banner")
        self.preview_banner.setFrameShape(QFrame.Shape.StyledPanel)
        banner_layout = QHBoxLayout(self.preview_banner)
        banner_layout.setContentsMargins(8, 4, 8, 4)
        self.preview_banner_label = QLabel()
        self.preview_banner_label.setWordWrap(True)
        banner_layout.addWidget(self.preview_banner_label, 1)
        self.preview_banner_button = QPushButton()
        self.preview_banner_button.clicked.connect(lambda: self._banner_action() if self._banner_action else None)
        banner_layout.addWidget(self.preview_banner_button)
        viewer_layout.addWidget(self.preview_banner)

        self.html_view = ClickAwareWebEngineView(self.on_html_viewer_line_click)
        self.html_view.setAccessibleName("Prévia do livro")
        self.html_view.loadFinished.connect(self.on_html_viewer_load_finished)
        viewer_layout.addWidget(self.html_view, 1)

    def _make_section_label(self, text):
        return self._section_label(text)

    def _make_editor(self, editor_class=QPlainTextEdit):
        editor = editor_class()
        editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        editor.setFont(code_font())  # A12: monoespacada, nunca Georgia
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
            "window_state": settings_schema.encode_bytes(self.window.saveState().data()),
            "closed_sections": [title for title, (button, _content) in self.sections.items() if not button.isChecked()],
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
        state = settings_schema.decode_bytes(settings["window_state"])
        if state:
            self.window.restoreState(state)
        for title, (button, _content) in self.sections.items():
            button.setChecked(title not in settings["closed_sections"])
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
                "Preview pendente. Documento grande: 'Atualizar' carrega a seção atual; "
                "'Carregar o documento inteiro', tudo."
            )
        elif not self.auto_viewer_checkbox.isChecked():
            self.viewer_status.setText("Preview pendente. Automático desligado; use 'Atualizar'.")
        else:
            self.viewer_status.setText("Preview pendente...")

    def get_html_insert_offset(self):
        return self.txt_html.textCursor().position()

    def get_current_html_line_number(self):
        return self.txt_html.textCursor().blockNumber() + 1

    def _inject_viewer_helper_style(self, html_text):
        mode = self.viewer_mode_combo.currentData() if hasattr(self, "viewer_mode_combo") else "normal"
        return preview_html.inject_helper_style(html_text, mode)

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
        self._preview_failed = not ok
        self.update_preview_banner()
        if not ok:
            self.viewer_status.setText("Falha ao carregar o HTML no viewer.")
            return
        self.html_view.install_click_bridge()
        self.html_viewer_dirty = False
        mode_label = "parcial" if self.viewer_last_mode == "parcial" else "completo"
        status = f"Preview {mode_label} atualizado em {datetime.now().strftime('%H:%M:%S')}"
        if self.viewer_last_mode == "parcial":
            status += " | só a seção atual (documento grande)"
        self.viewer_status.setText(status)
        self.full_viewer_button.setVisible(self.viewer_last_mode == "parcial")
        if self.pending_scroll_line is not None:
            self.scroll_viewer_to_source_line(self.pending_scroll_line)
        if self.pending_scroll_anchor is not None:
            self.scroll_viewer_to_anchor(self.pending_scroll_anchor)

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
        arq, _ = QFileDialog.getOpenFileName(self.window, "Abrir PGN", self.last_dir, "PGN (*.pgn *.txt)")
        if arq:
            self.open_pgn_path(arq)

    def open_pgn_path(self, arq):
        self.remember_file_dir(arq)
        try:
            text, warning = self.backend.read_pgn_file(arq)
            self.txt_pgn.setPlainText(text)
            self.txt_pgn.document().setModified(False)
            self.current_pgn_path = arq
            self.selected_game_indexes = None  # selecao era do arquivo anterior (R1-12)
            self.update_games_chip()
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
        self.update_games_chip(total)
        self.update_preview_banner()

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
                counts = parse_progress(data)  # "partida 12/300": barra determinada (A07)
                if counts:
                    self.progress_bar.setRange(0, counts[1])
                    self.progress_bar.setValue(counts[0])
                    quarter = counts[0] * 4 // counts[1]
                    if quarter != self._progress_quarter:  # anuncia a cada 25%, nao a cada partida
                        self._progress_quarter = quarter
                        self.announce(f"{counts[0]} de {counts[1]}")
                continue
            handler = self._job_handlers.pop(job_id, None)
            self.set_busy(self.worker.busy)
            if kind == "error":
                self.status_lbl.setText("Falha na tarefa.")
                self.announce("Falha na tarefa.", assertive=True)
                QMessageBox.critical(self.window, "Erro", data)
            elif handler is not None:
                handler(data)
        if not self.worker.busy and not self._job_handlers:
            self.queue_timer.stop()

    def show_result(self, message):
        """Sucesso nao abre caixa (UI-RF-05): o status ja diz. Avisos abrem a caixa com detalhes."""
        if message.tone == "info":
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
        inputs = self.generation_inputs()
        if self._start_job(status, convert, lambda result: self._on_processing_done(result, key, inputs)):
            self.announce(status)
            self._progress_quarter = -1
            self._generating = True
            self.update_preview_banner()

    def _on_processing_done(self, result, key, inputs=None):
        self._generating = False
        if self._cancel_requested:
            self._cancel_requested = False
            self.status_lbl.setText("Geração cancelada. O livro anterior foi mantido.")
            self.announce(self.status_lbl.text())
            self.update_preview_banner()
            return
        self._generated_inputs = inputs
        self.conversion_result = result
        self._result_key = key
        self.blocks = result.blocks
        self.populate_game_navigation(result.summaries)
        self.update_games_chip(len(result.summaries))
        engine_note = self.engine_skip_warning()
        if engine_note:
            result.warnings.append(engine_note)  # nunca em silencio (A11)
        self.status_lbl.setText(status_text(result))
        self.announce(self.status_lbl.text())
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

        self._set_default_export(label)
        self._start_job(
            f"Exportando {label}…",
            export,
            lambda result: self._on_export_done(result, label, path, note),
        )

    def _on_export_done(self, result, label, path, note):
        """Sucesso na barra de status, com Abrir pasta (UI-RF-05, 3.3); avisos na caixa."""
        self.mark_exported(path, f"Livro exportado: {os.path.basename(path)}")
        self.show_result(result_message(result, "Sucesso", f"{label} criado: {path}{note}"))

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
            self._set_default_export("HTML")
            self.mark_exported(arq, f"Livro exportado: {os.path.basename(arq)}")
        except Exception as exc:
            QMessageBox.critical(self.window, "Erro ao Salvar", str(exc))

    def salvar_epub(self):
        if not self.backend.HAS_EPUB:
            QMessageBox.information(self.window, "EPUB indisponível",
                                    "Esta instalação não tem suporte a EPUB (pacote ebooklib).")
            return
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
            return "Escolha o executável do Stockfish, por exemplo stockfish.exe."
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

    def salvar_pgn(self):
        if not self.current_pgn_path:
            self.salvar_pgn_como()
            return
        self.write_pgn(self.current_pgn_path)

    def salvar_pgn_como(self):
        start = self.current_pgn_path or self.initial_file_path("partidas.pgn")
        path, _ = QFileDialog.getSaveFileName(self.window, "Salvar PGN como", start, "PGN (*.pgn)")
        if path:
            self.write_pgn(path)

    def write_pgn(self, path):
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as file_obj:
                file_obj.write(self.txt_pgn.toPlainText())
        except OSError as exc:
            QMessageBox.critical(self.window, "Não foi possível salvar o PGN",
                                 f"Não foi possível gravar {os.path.basename(path)}. Verifique se a pasta "
                                 f"existe e se você tem permissão de escrita.\n\n{exc}")
            return
        self.current_pgn_path = path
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
        if self.pgn_edited() and not self.ask(
            "Substituir o PGN editado?", "Abrir outro arquivo descarta as edições do PGN atual.",
            "Abrir mesmo assim", "Manter o PGN",
        ):
            return
        self.open_pgn_path(pgn[0])
        if len(pgn) > 1:
            self.status_lbl.setText(f"PGN aberto: {os.path.basename(pgn[0])} (só o primeiro dos {len(pgn)} arquivos)")

    def open_last_export_folder(self):
        if not self.last_export_path:
            self.status_lbl.setText("Nada foi exportado nesta sessão.")
            return
        folder = os.path.dirname(os.path.abspath(self.last_export_path))
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def quit_window(self):
        self.window.close()

    def current_editor(self):
        """Editor da aba da Fonte em uso (PGN, HTML ou CSS)."""
        widget = self.left_tabs.currentWidget()
        for editor in (self.txt_pgn, self.txt_html, self.txt_css):
            if widget is not None and widget.isAncestorOf(editor):
                return editor
        return self.txt_pgn

    def find_in_editor(self):
        editor = self.current_editor()
        text, ok = QInputDialog.getText(self.window, "Localizar", "Localizar no editor:")
        if not ok or not text:
            return
        if not editor.find(text):
            cursor = editor.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.Start)
            editor.setTextCursor(cursor)
            if not editor.find(text):
                self.status_lbl.setText(f"Não encontrado: {text}")
                return
        editor.setFocus()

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

    def toggle_wrap(self):
        mode = (QPlainTextEdit.LineWrapMode.WidgetWidth if self.actions["toggle_wrap"].isChecked()
                else QPlainTextEdit.LineWrapMode.NoWrap)
        for editor in (self.txt_pgn, self.txt_html, self.txt_css):
            editor.setLineWrapMode(mode)

    def show_shortcuts(self):
        rows = "\n".join(f"{action}: {keys}" for _menu, action, keys in ui_actions.shortcut_rows())
        QMessageBox.information(self.window, "Atalhos de teclado", rows)

    def show_about(self):
        QMessageBox.about(self.window, "Sobre", f"{APP_TITLE}\n\nConverte partidas PGN em livro (HTML, EPUB, DOCX e PDF).")

    def restore_theme_css(self):
        if self.css_edited() and not self.ask(
            "Descartar o CSS editado?", "O CSS volta a ser o do tema e do estilo de comentários escolhidos.",
            "Restaurar o tema", "Manter meu CSS",
        ):
            return
        self.set_css_text(self.build_selected_preset_css())
        self.apply_css_changes()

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
            "content": self.get_selected_exercise_mode(),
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
        abaixo de ~1200 o painel do livro se recolhe (Ctrl+1 o traz de volta)."""
        if self.preview_placement == "side" and width < 980:
            self.set_preview_placement("tab")
        elif self.preview_placement == "tab" and width > 1020:
            self.set_preview_placement("side")
        forced = getattr(self, "_panel_forced", False)
        if width < 1180 and not forced:
            self.book_panel.hide()
        elif width > 1220 and not getattr(self, "_panel_user_closed", False):
            self._panel_forced = False
            self.book_panel.show()
        self.toolbar_show_panel.setVisible(self.book_panel.isHidden())
        # A janela guarda o minimo antigo ate o layout ser invalidado (painel some -> cabe em 800).
        self.splitter.updateGeometry()
        self.window.layout().invalidate()
        self.window.layout().activate()

    def run(self):
        self.window.show()
        return self.qt_app.exec()
