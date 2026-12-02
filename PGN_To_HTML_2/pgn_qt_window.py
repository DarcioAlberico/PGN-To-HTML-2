# -*- coding: utf-8 -*-
"""Fachada da janela do programa.

Desde a Interface Grafica 2.7 o codigo mora no pacote ui/ (main_window.App junta
os mixins de layout, settings, editing, preview, navigation, files, games e jobs;
widgets tem a janela principal, o dock, os editores e a folha de estilo). Este
modulo continua sendo a entrada (PGN_para_Livro_PERFEITO8.main) e reexporta os
nomes que os testes e as ferramentas usam.
"""
import webbrowser  # noqa: F401 (testes trocam webbrowser.open)

from PySide6.QtGui import QDesktopServices  # noqa: F401
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QInputDialog, QMessageBox  # noqa: F401

try:
    from .game_html import INLINE_COMMENT_MAX  # noqa: F401
    from .ui import preview, widgets  # noqa: F401
    from .ui.main_window import App  # noqa: F401
    from .ui.widgets import (  # noqa: F401
        APP_TITLE,
        DEFAULT_BOOK_TITLE,
        VIEWER_CONTEXT_PREFIX,
        VIEWER_LINE_CLICK_PREFIX,
        BookDock,
        HtmlEditorHighlighter,
        MainWindow,
        PgnEditor,
        _build_dom_click_bridge_script,
    )
except ImportError:  # rodando como script: PGN_To_HTML_2 no sys.path
    from game_html import INLINE_COMMENT_MAX  # noqa: F401
    from ui import preview, widgets  # noqa: F401
    from ui.main_window import App  # noqa: F401
    from ui.widgets import (  # noqa: F401
        APP_TITLE,
        DEFAULT_BOOK_TITLE,
        VIEWER_CONTEXT_PREFIX,
        VIEWER_LINE_CLICK_PREFIX,
        BookDock,
        HtmlEditorHighlighter,
        MainWindow,
        PgnEditor,
        _build_dom_click_bridge_script,
    )
