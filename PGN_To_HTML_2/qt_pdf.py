# -*- coding: utf-8 -*-
"""Impressão do livro em PDF com o Chromium do Qt WebEngine.

O programa já depende do PySide6 (a janela usa o QtWebEngine), então o PDF
sai sem instalar Playwright nem baixar outro navegador.

A impressão roda num processo próprio: a exportação acontece na thread do
worker, e objetos do QtWebEngine só podem viver na thread principal de um
QApplication. Uso direto: python qt_pdf.py livro.html livro.pdf

No executável (PyInstaller) não há .py nem Python: o filho é o programa de
console da mesma pasta, chamado com --imprimir-pdf (veja dispatch).
"""
import importlib.util
import os
import subprocess
import sys
import time

try:
    from . import page_size as page_sizes
    from .models import ExportCancelled
except ImportError:
    import page_size as page_sizes
    from models import ExportCancelled

FONT_SETTLE_MS = 1000  # fontes web (Merida) e imagens depois do loadFinished
TIMEOUT_S = 180  # livro pequeno; o grande ganha mais (time_limit)
BYTES_PER_SECOND = 10_000  # HTML impresso por segundo num computador bem lento
PRINT_FLAG = "--imprimir-pdf"
FROZEN_PRINTER = "pgn-to-html-cli.exe"  # o programa sem console nao tem stderr para relatar erro


def time_limit(html_path):
    """Segundos para imprimir o livro: com o limite fixo, o de milhares de partidas nunca saia."""
    size = os.path.getsize(html_path) if os.path.isfile(html_path) else 0  # ausente: o filho explica
    return TIMEOUT_S + size // BYTES_PER_SECOND


def available():
    try:
        return importlib.util.find_spec("PySide6.QtWebEngineWidgets") is not None
    except ImportError:
        return False


def render_pdf_with_qt(html_path, pdf_path, cancel_event=None, page_size=page_sizes.A4):
    """Gera pdf_path a partir de html_path num processo filho; erro vira RuntimeError.

    Com cancel_event ligado (Interface Grafica 3.7), o filho e encerrado e sai
    ExportCancelled. O filho so grava o PDF no fim: o arquivo anterior fica.
    """
    process = subprocess.Popen(
        child_command(html_path, pdf_path, page_size),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",  # o filho escreve o erro em UTF-8 (_print_child), qualquer que seja o Windows
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),  # chamado da janela: sem console piscando
    )
    limit = time_limit(html_path)
    deadline = time.monotonic() + limit
    while True:
        try:
            _stdout, stderr = process.communicate(timeout=0.2)
            break
        except subprocess.TimeoutExpired:
            cancelled = cancel_event is not None and cancel_event.is_set()
            if cancelled or time.monotonic() > deadline:
                process.kill()
                process.communicate()
                if cancelled:
                    raise ExportCancelled() from None
                raise RuntimeError(f"A impressão do PDF demorou mais de {limit // 60} minutos e foi "
                                   "interrompida. Exporte menos partidas de cada vez.") from None
    if process.returncode != 0:  # o arquivo ausente e conferido por write_pdf_file
        detail = stderr.strip().splitlines()
        raise RuntimeError("Não foi possível gerar o PDF com o Qt WebEngine"
                           + (f": {detail[-1]}" if detail else "."))


def child_command(html_path, pdf_path, page_size=page_sizes.A4):
    args = [html_path, pdf_path] + ([page_size] if page_size != page_sizes.A4 else [])
    if getattr(sys, "frozen", False):
        printer = os.path.join(os.path.dirname(sys.executable), FROZEN_PRINTER)
        return [printer, PRINT_FLAG, *args]
    return [sys.executable, os.path.abspath(__file__), *args]


def dispatch(argv, program):
    """Ponto de entrada dos executaveis: imprime se for o filho da impressao, senao roda o programa."""
    if argv[1:2] != [PRINT_FLAG]:
        return program()
    return _print_child(argv[2:])


def _print_child(args):
    try:
        print_html_to_pdf(*args)
    except RuntimeError as exc:
        # Em UTF-8, nao na codificacao do console: o pai le assim (render_pdf_with_qt). Sem isso,
        # num Windows em cp1252 com Python em UTF-8 (ou o contrario) o acento chega trocado.
        message = str(exc).encode("utf-8")
        stream = getattr(sys.stderr, "buffer", None)
        if stream is not None:
            sys.stderr.flush()
            stream.write(message)
            stream.flush()
        elif sys.stderr is not None:
            sys.stderr.write(str(exc))
        return 1
    return 0


def print_html_to_pdf(html_path, pdf_path, page_size=page_sizes.A4):
    """Imprime no processo atual, na thread principal."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QMarginsF, QSizeF, QTimer, QUrl
    from PySide6.QtGui import QPageLayout, QPageSize
    from PySide6.QtWebEngineCore import QWebEnginePage
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication(["pgn-to-html"])
    page = QWebEnginePage()

    limit_ms = time_limit(html_path) * 1000

    def wait(signal=None, ms=limit_ms):
        """Espera o sinal (ou o tempo) e devolve os argumentos recebidos; [] se nao veio."""
        received = []
        loop = QEventLoop()
        if signal is not None:
            signal.connect(lambda *args: (received.extend(args), loop.quit()))
        QTimer.singleShot(ms, loop.quit)
        loop.exec()
        return received

    page.load(QUrl.fromLocalFile(os.path.abspath(html_path)))
    if wait(page.loadFinished) != [True]:
        raise RuntimeError(f"O Qt WebEngine não conseguiu abrir a página do livro: {html_path}")
    wait(ms=FONT_SETTLE_MS)
    size = page_sizes.PAGE_SIZES[page_size]
    margins = QMarginsF(size.margin_mm, size.margin_mm, size.margin_mm, size.margin_mm)
    paper = QPageSize(QPageSize.A4) if page_size == page_sizes.A4 else QPageSize(
        QSizeF(size.width_mm, size.height_mm), QPageSize.Millimeter, size.label, QPageSize.ExactMatch)
    layout = QPageLayout(paper, QPageLayout.Portrait, margins, QPageLayout.Millimeter)
    page.printToPdf(os.path.abspath(pdf_path), layout)
    if wait(page.pdfPrintingFinished)[1:] != [True]:
        raise RuntimeError("O Qt WebEngine não terminou a impressão do PDF.")


if __name__ == "__main__":
    sys.exit(_print_child(sys.argv[1:]))
