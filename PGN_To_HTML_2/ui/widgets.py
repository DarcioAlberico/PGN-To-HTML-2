# -*- coding: utf-8 -*-
"""Widgets e ajudantes da janela: janela principal, dock do livro, editores, previa
e folha de estilo. Sem a logica do App (Interface Grafica 2.7)."""
import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QDockWidget, QMainWindow
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView

from .code_editor import CodeEditor, PgnHighlighter, ProgressiveHighlighter  # noqa: F401 (reexportados)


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


class HtmlEditorHighlighter(ProgressiveHighlighter):
    STATE_IN_STYLE = 1

    # Parte do HTML/CSS -> token de realce (§5.1): as 9 cores fixas de antes viraram 6 tokens.
    TOKENS = {
        "tag_bracket": "code.tag",
        "tag_name": "code.tag",
        "attr_name": "code.attr",
        "attr_value": "code.value",
        "comment": "code.comment",
        "doctype": "code.comment",
        "css_selector": "code.css.selector",
        "css_property": "code.css.property",
        "css_value": "code.value",
    }

    def __init__(self, document, scheme=None):
        super().__init__(document, scheme)
        # Strings cruas com barra simples: antes havia barra dupla ([\\w:-] em r"..."), e o
        # padrao casava "barra invertida ou w", nao "letra": so o 1o caractere da tag e nenhum atributo.
        self.tag_pattern = re.compile(r"<(/?)([A-Za-z][\w:-]*)([^<>]*?)(/?)>")
        self.attr_pattern = re.compile(r"""([A-Za-z_:][\w:.-]*)(\s*=\s*)(".*?"|'.*?'|[^\s"'>/=]+)""")
        self.comment_pattern = re.compile(r"<!--.*?-->")
        self.doctype_pattern = re.compile(r"<!DOCTYPE[^>]*>", re.IGNORECASE)
        self.css_rule_pattern = re.compile(r"([^{]+)\{([^}]*)\}")
        self.css_property_pattern = re.compile(r"([A-Za-z-]+)\s*:\s*([^;}{]+)")

    def highlight_line(self, text):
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


class ClickAwarePlainTextEdit(CodeEditor):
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


# Lado do tabuleiro nos diagramas (opcao do livro): rotulo e valor de chess_diagrams.DIAGRAM_SIDES.
DIAGRAM_SIDE_OPTIONS = (("Brancas embaixo", "white"), ("Do lado de quem joga", "side_to_move"))

# Indices no fim do livro: rotulo e valor de book_index.KINDS.
BOOK_INDEX_OPTIONS = (("Sem índices", "none"), ("Jogadores e aberturas", "both"), ("Só jogadores", "players"),
                      ("Só aberturas", "openings"))


def fill_combo(combo, pairs):
    """Itens (rotulo, valor) num QComboBox, na ordem."""
    for label, value in pairs:
        combo.addItem(label, value)


def set_variant(widget, variant):
    """Variante visual (primary, danger, chip) lida pela folha de estilo; repolir aplica na hora."""
    widget.setProperty("variant", variant)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class PgnEditor(CodeEditor):
    """Editor do PGN: arquivo solto sobre ele abre o arquivo, em vez de colar o caminho."""

    files_dropped = None
    show_marks = True  # problemas na margem (UI-RF-05)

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
