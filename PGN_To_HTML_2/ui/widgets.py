# -*- coding: utf-8 -*-
"""Widgets e ajudantes da janela: janela principal, dock do livro, editores, previa
e folha de estilo. Sem a logica do App (Interface Grafica 2.7)."""
import re

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import QDockWidget, QMainWindow, QPlainTextEdit
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView

try:
    from .. import ui_theme
except ImportError:  # rodando como script: PGN_To_HTML_2 no sys.path
    import ui_theme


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

    # Realce em lotes (UI-RNF-03): realcar 300 partidas de uma vez travava a janela ~140 ms.
    PROGRESSIVE_MIN_BLOCKS = 600  # documento menor: realca na hora
    CHUNK_BLOCKS = 300  # linhas por volta do laco de eventos (~10 ms)

    def __init__(self, document, scheme=None):
        super().__init__(document)
        self.formats = {}
        self.progressive = False  # True enquanto o realce em lotes nao chegou ao fim
        self._limit = None  # linhas a partir desta ainda esperam o lote delas (None: realca tudo)
        self._last_done = -1
        self._timer = QTimer(self)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self._step)
        self.set_scheme(scheme or ui_theme.LIGHT, rehighlight=False)
        # Strings cruas com barra simples: antes havia barra dupla ([\\w:-] em r"..."), e o
        # padrao casava "barra invertida ou w", nao "letra": so o 1o caractere da tag e nenhum atributo.
        self.tag_pattern = re.compile(r"<(/?)([A-Za-z][\w:-]*)([^<>]*?)(/?)>")
        self.attr_pattern = re.compile(r"""([A-Za-z_:][\w:.-]*)(\s*=\s*)(".*?"|'.*?'|[^\s"'>/=]+)""")
        self.comment_pattern = re.compile(r"<!--.*?-->")
        self.doctype_pattern = re.compile(r"<!DOCTYPE[^>]*>", re.IGNORECASE)
        self.css_rule_pattern = re.compile(r"([^{]+)\{([^}]*)\}")
        self.css_property_pattern = re.compile(r"([A-Za-z-]+)\s*:\s*([^;}{]+)")

    def set_scheme(self, scheme, rehighlight=True):
        """Cores do realce no modo de cor atual (4.2); refaz o documento inteiro, em lotes se grande."""
        self.formats = {part: self._make_format(scheme[token]) for part, token in self.TOKENS.items()}
        if rehighlight:
            self.begin_progressive()
            self.continue_progressive()

    def begin_progressive(self):
        """Antes de trocar o texto: cada linha espera o lote dela (highlightBlock sai na hora)."""
        self._timer.stop()
        self._limit, self._last_done = 0, -1

    def continue_progressive(self):
        """Depois de trocar o texto: realca em lotes a cada volta do laco; documento pequeno, na hora."""
        document = self.document()
        if document is None or document.blockCount() < self.PROGRESSIVE_MIN_BLOCKS:
            self._limit, self.progressive = None, False
            self._timer.stop()
            if document is not None:
                self.rehighlight()
            return
        self.progressive = True
        self._timer.start()

    def _step(self):
        document = self.document()
        if document is None or self._limit is None:
            self._timer.stop()
            self._limit, self.progressive = None, False
            return
        number = self._limit
        end = min(number + self.CHUNK_BLOCKS, document.blockCount())
        self._limit = end
        while number < end:
            self.rehighlightBlock(document.findBlockByNumber(number))
            # Com <style>, realcar uma linha faz o Qt refazer as seguintes: nao repetir o trabalho.
            number = max(number + 1, self._last_done + 1)
        if end >= document.blockCount():
            self._timer.stop()
            self._limit, self.progressive = None, False

    def _make_format(self, color):
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color))
        return fmt

    def highlightBlock(self, text):
        number = self.currentBlock().blockNumber()
        if self._limit is not None and number >= self._limit:
            return  # o lote desta linha ainda nao chegou
        self._last_done = number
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
