# -*- coding: utf-8 -*-
"""Editores de codigo da Fonte (UI-RF-09): numeros de linha, linha atual destacada e o
realce em lotes (UI-RNF-03) comum ao HTML e ao PGN, com o realce do PGN."""
import re

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPolygonF, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import QPlainTextEdit, QToolTip, QWidget

try:
    from .. import ui_theme
except ImportError:  # rodando como script: PGN_To_HTML_2 no sys.path
    import ui_theme


class ProgressiveHighlighter(QSyntaxHighlighter):
    """Realce com cores dos tokens (TOKENS: parte -> token) e em lotes para documento grande:
    realcar 300 partidas de uma vez travava a janela ~140 ms (UI-RNF-03). As subclasses
    escrevem highlight_line(text)."""

    TOKENS = {}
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

    def set_scheme(self, scheme, rehighlight=True):
        """Cores do realce no modo de cor atual (4.2); refaz o documento inteiro, em lotes se grande."""
        self.formats = {part: self._make_format(scheme[token]) for part, token in self.TOKENS.items()}
        if rehighlight:
            self.begin_progressive()
            self.continue_progressive()

    @staticmethod
    def _make_format(color):
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color))
        return fmt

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
            # Com estado de linha (<style>, comentario do PGN), realcar uma linha faz o Qt
            # refazer as seguintes: nao repetir o trabalho.
            number = max(number + 1, self._last_done + 1)
        if end >= document.blockCount():
            self._timer.stop()
            self._limit, self.progressive = None, False

    def highlightBlock(self, text):
        number = self.currentBlock().blockNumber()
        if self._limit is not None and number >= self._limit:
            return  # o lote desta linha ainda nao chegou
        self._last_done = number
        self.highlight_line(text)

    def highlight_line(self, text):
        raise NotImplementedError


class PgnHighlighter(ProgressiveHighlighter):
    """Realce do PGN (UI-RF-09): tags, comentarios ({...} em varias linhas e ;), NAGs ($1, !?)
    e numeros de lance. Os lances ficam na cor do texto."""

    STATE_IN_COMMENT = 1
    TOKENS = {"tag": "pgn.tag", "comment": "pgn.comment", "nag": "pgn.nag", "moveno": "pgn.moveno"}
    _TAG = re.compile(r"^\s*\[.*\]\s*$")
    _NAG = re.compile(r"\$\d+|(?<=[\w+#=])[!?]{1,2}")
    _MOVENO = re.compile(r"(?<![\w.])\d+\.(?:\.\.)?")

    def highlight_line(self, text):
        self.setCurrentBlockState(0)
        if self.previousBlockState() != self.STATE_IN_COMMENT and self._TAG.match(text):
            self.setFormat(0, len(text), self.formats["tag"])
            return
        comments = self._comment_ranges(text)
        for start, end in comments:
            self.setFormat(start, end - start, self.formats["comment"])
        for pattern, part in ((self._NAG, "nag"), (self._MOVENO, "moveno")):
            for match in pattern.finditer(text):
                if not any(start <= match.start() < end for start, end in comments):
                    self.setFormat(match.start(), match.end() - match.start(), self.formats[part])

    def _comment_ranges(self, text):
        """[(inicio, fim)] dos comentarios na linha; comentario aberto passa para a seguinte."""
        ranges, still_open = comment_ranges(text, self.previousBlockState() == self.STATE_IN_COMMENT)
        if still_open:
            self.setCurrentBlockState(self.STATE_IN_COMMENT)
        return ranges


def comment_ranges(text, continues):
    """([(inicio, fim)], aberto) dos comentarios PGN numa linha. continues: a linha comeca
    dentro de um {comentario} aberto na anterior. aberto: um { ficou sem } ate o fim."""
    ranges, index = [], 0
    if continues:
        close = text.find("}")
        if close == -1:
            return [(0, len(text))], True
        ranges.append((0, close + 1))
        index = close + 1
    while index < len(text):
        brace, semicolon = text.find("{", index), text.find(";", index)
        if semicolon != -1 and (brace == -1 or semicolon < brace):
            ranges.append((semicolon, len(text)))  # ; comenta o resto da linha
            return ranges, False
        if brace == -1:
            break
        close = text.find("}", brace)
        if close == -1:
            ranges.append((brace, len(text)))
            return ranges, True
        ranges.append((brace, close + 1))
        index = close + 1
    return ranges, False


class LineNumberArea(QWidget):
    """Margem com os numeros de linha; o desenho fica no editor."""

    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        self.setAccessibleName("Números de linha")

    def sizeHint(self):
        return QSize(self.editor.line_number_width(), 0)

    def paintEvent(self, event):
        self.editor.paint_line_numbers(event)

    def event(self, event):
        """Dica com o problema da linha ao parar o mouse na marca (UI-RF-05)."""
        if event.type() == QEvent.Type.ToolTip:
            mark = self.editor.mark_at(event.pos().y())
            if mark:
                QToolTip.showText(event.globalPos(), mark[1], self)
            else:
                QToolTip.hideText()
                event.ignore()
            return True
        return super().event(event)


class CodeEditor(QPlainTextEdit):
    """Editor da Fonte: numeros de linha na margem e a linha do cursor destacada (UI-RF-09)."""

    GUTTER_PADDING = 6
    MARK_WIDTH = 12  # coluna das marcas de problema (so no editor com show_marks)
    show_marks = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.scheme = ui_theme.LIGHT
        self.line_marks = {}  # linha (0 = primeira) -> (gravidade, texto)
        self.line_number_area = LineNumberArea(self)
        self.blockCountChanged.connect(self._update_margin)
        self.updateRequest.connect(self._update_area)
        self.cursorPositionChanged.connect(self._on_cursor_moved)
        self._update_margin()

    def set_scheme(self, scheme):
        self.scheme = scheme
        self.viewport().update()
        self.line_number_area.update()

    def line_number_width(self):
        digits = max(2, len(str(max(1, self.blockCount()))))
        marks = self.MARK_WIDTH if self.show_marks else 0
        return marks + 2 * self.GUTTER_PADDING + self.fontMetrics().horizontalAdvance("9") * digits

    def set_line_marks(self, marks):
        """Marcas de problema na margem (UI-RF-05): {linha: (gravidade, texto)}; {} apaga."""
        self.line_marks = dict(marks)
        self.line_number_area.update()

    def mark_at(self, y):
        """(gravidade, texto) da marca na altura y da margem, ou None. A margem e a area do texto
        comecam na mesma altura, entao o y da margem e o y do texto."""
        block = self.cursorForPosition(QPoint(0, y)).block()
        return self.line_marks.get(block.blockNumber())

    def _update_margin(self, *_args):
        self.setViewportMargins(self.line_number_width(), 0, 0, 0)

    def _update_area(self, rect, dy):
        if dy:
            self.line_number_area.scroll(0, dy)
        else:
            self.line_number_area.update(0, rect.y(), self.line_number_area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_margin()

    def _on_cursor_moved(self):
        self.viewport().update()
        self.line_number_area.update()

    def _place_area(self):
        area = self.contentsRect()
        self.line_number_area.setGeometry(QRect(area.left(), area.top(), self.line_number_width(), area.height()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_area()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == event.Type.FontChange:  # tamanho do texto (4.6): a margem acompanha
            self._update_margin()
            self._place_area()

    def paintEvent(self, event):
        # A linha do cursor antes do texto: as selecoes extras (sublinhado de problema, linha
        # sincronizada com a previa) continuam por cima.
        painter = QPainter(self.viewport())
        rect = self.cursorRect()
        painter.fillRect(QRect(0, rect.top(), self.viewport().width(), rect.height()),
                         QColor(self.scheme["editor.line.current"]))
        painter.end()
        super().paintEvent(event)

    def paint_line_numbers(self, event):
        painter = QPainter(self.line_number_area)
        painter.fillRect(event.rect(), QColor(self.scheme["bg.surface"]))
        painter.setPen(QColor(self.scheme["border.default"]))
        right = self.line_number_area.width() - 1
        painter.drawLine(right, event.rect().top(), right, event.rect().bottom())
        block = self.firstVisibleBlock()
        number = block.blockNumber()
        current = self.textCursor().blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        height = self.fontMetrics().height()
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                if number in self.line_marks:
                    self._paint_mark(painter, self.line_marks[number][0], top, height)
                painter.setPen(QColor(self.scheme["text.primary" if number == current else "editor.gutter.fg"]))
                painter.drawText(0, top, right - self.GUTTER_PADDING + 1, height,
                                 Qt.AlignmentFlag.AlignRight, str(number + 1))
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            number += 1
        painter.end()

    def _paint_mark(self, painter, severity, top, height):
        """Erro: circulo; aviso: triangulo (forma diferente, nao so cor). Cores danger/warning.fg."""
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.scheme["danger.fg" if severity == "error" else "warning.fg"]))
        size = min(self.MARK_WIDTH - 4, height - 4)
        left, middle = 3, top + height / 2
        if severity == "error":
            painter.drawEllipse(QPointF(left + size / 2, middle), size / 2, size / 2)
        else:
            painter.drawPolygon(QPolygonF([QPointF(left + size / 2, middle - size / 2),
                                           QPointF(left + size, middle + size / 2),
                                           QPointF(left, middle + size / 2)]))
        painter.restore()
