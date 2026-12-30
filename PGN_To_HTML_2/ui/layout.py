# -*- coding: utf-8 -*-
"""Montagem da janela: acoes, menus, barra, status, painel do livro, abas e previa.

Mixin do App (pgn_qt_window). Saiu do arquivo unico na Interface Grafica 2.7."""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence, QPalette
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDockWidget,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

try:
    from .. import page_size, settings_schema, theme_presets, ui_actions
    from ..game_html import INLINE_COMMENT_MAX
except ImportError:  # rodando como script: PGN_To_HTML_2 no sys.path
    import settings_schema
    import page_size
    import theme_presets
    import ui_actions
    from game_html import INLINE_COMMENT_MAX
from .widgets import DEFAULT_BOOK_TITLE, CodeEditor, ClickAwareWebEngineView, HtmlEditorHighlighter, ClickAwarePlainTextEdit, BookDock, code_font, fill_combo, set_variant, PgnEditor, BOOK_INDEX_OPTIONS, DIAGRAM_SIDE_OPTIONS


class LayoutMixin:
    # ------------------------------------------------------------ montagem da janela (G1 1.11, G2 2.3)

    # id da acao (ui_actions) -> metodo
    ACTION_HANDLERS = {
        "open_pgn": "abrir",
        "open_example": "open_example",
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
        "focus_problems": "focus_problems",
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
    MENU_SEPARATORS = {"export_html", "open_browser", "quit", "next_region", "toggle_wrap", "split_source", "validate", "cover"}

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
        self.left_tabs.setAccessibleName("Fonte: PGN, HTML e CSS")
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
        self._build_problems_dock()
        self.apply_user_settings(self.user_settings)
        for signal in (self.book_title_edit.editingFinished, self.book_author_edit.editingFinished,
                       self.book_footer_edit.editingFinished, self.inline_limit_spin.valueChanged,
                       self.diagram_style_combo.currentIndexChanged, self.diagram_side_combo.currentIndexChanged,
                       self.exercise_mode_combo.currentIndexChanged, self.book_index_combo.currentIndexChanged,
                       self.page_size_combo.currentIndexChanged,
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
            action.triggered.connect(lambda _checked=False, p=path: self.open_recent(p))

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
        fill_combo(self.css_preset_combo, ((label, value) for value, label in theme_presets.THEMES))
        self.css_preset_combo.currentIndexChanged.connect(self.on_css_preset_changed)
        form.addRow("Tema &do livro", self.css_preset_combo)
        self.comments_combo = QComboBox()
        fill_combo(self.comments_combo, ((label, value) for value, label in theme_presets.COMMENT_STYLES))
        self.comments_combo.currentIndexChanged.connect(self.on_comments_changed)
        form.addRow("E&stilo dos comentários", self.comments_combo)
        self._add_dark_adapt_row(form)
        self.diagram_style_combo = QComboBox()
        fill_combo(self.diagram_style_combo, self.diagram_style_options.items())
        self.diagram_style_combo.currentIndexChanged.connect(self.on_diagram_style_changed)
        self.diagram_style_combo.currentIndexChanged.connect(self.save_user_settings)
        form.addRow("Dia&gramas", self.diagram_style_combo)
        self.diagram_side_combo = QComboBox()
        fill_combo(self.diagram_side_combo, DIAGRAM_SIDE_OPTIONS)
        self.diagram_side_combo.currentIndexChanged.connect(self.save_user_settings)
        form.addRow("Lado do ta&buleiro", self.diagram_side_combo)
        self.page_size_combo = QComboBox()
        fill_combo(self.page_size_combo, ((size.label, key) for key, size in page_size.PAGE_SIZES.items()))
        self.page_size_combo.setToolTip("Tamanho da página no PDF e no DOCX; a prévia em Folha impressa mostra o escolhido")
        self.page_size_combo.currentIndexChanged.connect(self.save_user_settings)
        form.addRow("&Formato da página", self.page_size_combo)

        form = self._form(layout, "Conteúdo e análise")
        self.exercise_mode_combo = QComboBox()
        fill_combo(self.exercise_mode_combo, self.exercise_mode_options.items())
        self.exercise_mode_combo.currentIndexChanged.connect(self.save_user_settings)
        form.addRow("&Conteúdo", self.exercise_mode_combo)
        self.book_index_combo = QComboBox()
        fill_combo(self.book_index_combo, BOOK_INDEX_OPTIONS)
        self.book_index_combo.setToolTip("Lista de jogadores e de aberturas (ECO) no fim do livro, com links para as "
                                         "partidas; no PDF, com o número da página")
        self.book_index_combo.currentIndexChanged.connect(self.save_user_settings)
        form.addRow("Índic&es no fim do livro", self.book_index_combo)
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
        scroll.setAccessibleName("Dados do livro, aparência, conteúdo e análise")
        scroll.setWidget(panel)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setMinimumWidth(240)
        scroll.setMaximumWidth(380)
        self.validate_engine_path()
        # O campo de texto interno do QSpinBox recebe o foco e nao herda o rotulo: mesmo nome.
        for spin, name in ((self.inline_limit_spin, "Comentário curto na mesma linha até"),
                           (self.engine_depth_spin, "Profundidade (1 a 30)")):
            spin.setAccessibleName(name)
            spin.findChild(QLineEdit).setAccessibleName(name)
        return scroll

    def _build_empty_state(self):
        """Estado vazio do PGN (UI-RF-10, 3.5): o que fazer e dois caminhos."""
        self.empty_state = QFrame()
        self.empty_state.setObjectName("empty_state")
        layout = QVBoxLayout(self.empty_state)
        layout.setContentsMargins(4, 8, 4, 8)
        self.empty_state_title = QLabel("Comece com um arquivo PGN")
        font = self.empty_state_title.font()
        font.setPointSize(12)
        font.setBold(True)
        self.empty_state_title.setFont(font)
        layout.addWidget(self.empty_state_title)
        layout.addWidget(QLabel("Abra, cole ou arraste um arquivo .pgn para cá."))
        open_button = QPushButton("Abrir PGN…")
        open_button.clicked.connect(self.abrir)
        example_button = QPushButton("Abrir exemplo")
        example_button.clicked.connect(self.open_example)
        self.empty_state_buttons = (open_button, example_button)
        layout.addLayout(self._editor_bar(*self.empty_state_buttons))
        return self.empty_state

    def update_empty_state(self):
        self.empty_state.setVisible(not self.txt_pgn.toPlainText().strip())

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
        pgn_layout.addWidget(self._build_empty_state())
        pgn_layout.addWidget(self.txt_pgn, 1)
        self.txt_pgn.textChanged.connect(self.update_empty_state)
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
        self.viewer_mode_combo.addItem("Folha impressa", "a4")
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
        self.viewer_status = QLabel("Prévia vazia: gere o livro (F5).")
        self.viewer_status.setForegroundRole(QPalette.ColorRole.PlaceholderText)
        self.viewer_status.setWordWrap(True)
        status_row.addWidget(self.viewer_status, 1)
        self.full_viewer_button = QPushButton("Mostrar o documento inteiro")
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

    def _make_editor(self, editor_class=CodeEditor):
        editor = editor_class()
        editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        editor.setFont(code_font())  # A12: monoespacada, nunca Georgia
        return editor
