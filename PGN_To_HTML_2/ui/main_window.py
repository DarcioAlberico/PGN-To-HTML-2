# -*- coding: utf-8 -*-
"""A janela do programa: App junta os mixins de ui/ (Interface Grafica 2.7)."""
import os
import sys
import tempfile

from PySide6.QtCore import QLibraryInfo, QLocale, Qt, QTimer, QTranslator
from PySide6.QtWidgets import QApplication

try:
    from .. import cover, settings_schema
    from ..app_settings import get_settings_path
    from ..worker import BackgroundWorker
except ImportError:  # rodando como script: PGN_To_HTML_2 no sys.path
    import cover
    import settings_schema
    from app_settings import get_settings_path
    from worker import BackgroundWorker
from .widgets import MainWindow, APP_TITLE
from .appearance import AppearanceMixin, program_icon, use_own_taskbar_button
from .code_editor import PgnHighlighter
from .find_bar import FindMixin
from .layout import LayoutMixin
from .settings import SettingsMixin
from .editing import EditingMixin
from .preview import PreviewMixin
from .problems import ProblemsMixin
from .navigation import NavigationMixin
from .files import FilesMixin
from .games import GamesMixin
from .jobs import JobsMixin


_QT_TRANSLATORS = []  # vivos enquanto a aplicacao existir


class PlainTranslator(QTranslator):
    """Por cima da traducao do Qt: os botoes do titulo dos paineis diziam "Fecha o widget de
    acoplável". O Qt refaz nome e descricao desses botoes sozinho, entao a troca e na traducao."""

    TEXTS = {
        ("QDockWidget", "Close"): "Fechar o painel",
        ("QDockWidget", "Closes the dock widget"): "Fecha o painel; Ctrl+1 ou Ctrl+4 o abrem de novo",
        ("QDockWidget", "Float"): "Soltar o painel",
        ("QDockWidget", "Undocks and re-attaches the dock widget"): "Solta o painel da janela",
    }

    def translate(self, context, source, disambiguation=None, count=-1):
        return self.TEXTS.get((context, source))  # None: o Qt segue para a traducao dele ("" pararia ali)


def install_qt_translation(qt_app):
    """Textos do proprio Qt em portugues (6.1): botoes dos paineis, menu de contexto dos editores
    (Desfazer, Copiar, Colar), "Mostrar detalhes" das caixas. O executavel ja leva o pt_BR."""
    if _QT_TRANSLATORS:
        return True
    folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    for name in ("qtbase", "qtwebengine"):
        translator = QTranslator(qt_app)
        if translator.load(QLocale(QLocale.Language.Portuguese, QLocale.Country.Brazil), name, "_", folder):
            qt_app.installTranslator(translator)
            _QT_TRANSLATORS.append(translator)
    plain = PlainTranslator(qt_app)
    qt_app.installTranslator(plain)  # o ultimo instalado e consultado primeiro
    _QT_TRANSLATORS.append(plain)
    return True


def pgn_argument(argv):
    """Primeiro argumento que e um arquivo .pgn ou .txt existente; None se nao houver."""
    for arg in argv[1:]:
        if arg.lower().endswith((".pgn", ".txt")) and os.path.isfile(arg):
            return arg
    return None


class App(FindMixin, LayoutMixin, SettingsMixin, EditingMixin, PreviewMixin, ProblemsMixin, NavigationMixin, FilesMixin, GamesMixin,
          JobsMixin, AppearanceMixin):
    ACTION_HANDLERS = {**LayoutMixin.ACTION_HANDLERS,  # G7 7.2: o layout esta no limite de linhas
                       "split_source": "split_source", "split_preview": "split_preview", "split_even": "split_even"}

    def __init__(self, backend):
        self.backend = backend
        use_own_taskbar_button()  # antes da primeira janela
        self.qt_app = QApplication.instance() or QApplication(sys.argv)
        self.qt_app.setWindowIcon(program_icon())  # janela, dialogos e barra de tarefas
        install_qt_translation(self.qt_app)  # antes de montar a janela: os widgets do Qt nascem traduzidos
        self.window = MainWindow()
        self.window.close_guard = lambda: self.confirm_close()
        self.window.setWindowTitle(APP_TITLE)
        self.current_pgn_path = None
        self._css_baseline = ""  # ultimo CSS posto pelo programa (tema ou livro gerado)
        self._css_exported = None  # CSS gravado na ultima exportacao HTML
        self._cancel_requested = False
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
        self._build_find_bar()  # Localizar embutido embaixo da Fonte (UI-RF-09)
        self.pgn_highlighter = PgnHighlighter(self.txt_pgn.document())
        self.apply_wrap_editors(self.user_settings["wrap_editors"])
        self.left_tabs.currentChanged.connect(self.sync_wrap_action)
        for widget in (self.export_button, self.games_chip):  # a barra nao entra no Tab (UI-RF-03)
            widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mark_next_generation_options()  # 7.4
        self._game_count_timer = QTimer()  # 7.3: a selecao segue o numero de partidas do PGN
        self._game_count_timer.setSingleShot(True)
        self._game_count_timer.timeout.connect(self.check_game_count)
        self.txt_pgn.textChanged.connect(lambda: self._game_count_timer.start(500))
        for action_id in ("export_html", "export_epub", "export_docx", "export_pdf"):  # 7.5
            action = self.actions[action_id]
            action.setIconText(action.iconText())  # fixa o rotulo curto da barra antes do texto mudar
        self.txt_html.document().modificationChanged.connect(self.update_export_labels)
        for menu in (self.menus["file"], self.export_menu):  # rotulos certos ao abrir o menu, sempre
            menu.aboutToShow.connect(self.update_export_labels)
        self.init_book_info_suggestion()  # titulo e autor sugeridos ao abrir um PGN
        self._build_appearance()  # depois da janela montada: modo de cor, icones, tamanho do texto (G4)
        for document in (self.txt_pgn.document(), self.txt_html.document()):
            document.modificationChanged.connect(self.update_title)
        self.txt_css.textChanged.connect(self.update_title)
        self.qt_app.aboutToQuit.connect(self.close_session)

    def run(self, argv=None):
        """Mostra a janela. Um .pgn ou .txt na linha de comando abre junto: e assim que o
        Windows passa o arquivo em "Abrir com" (o instalador registra o programa la)."""
        self.window.show()
        path = pgn_argument(sys.argv if argv is None else argv)
        if path:
            self.open_pgn_path(path)
        return self.qt_app.exec()
