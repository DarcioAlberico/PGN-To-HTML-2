# -*- coding: utf-8 -*-
"""Impressão do livro em PDF com o Chromium do Qt WebEngine.

O programa já depende do PySide6 (a janela usa o QtWebEngine), então o PDF
sai sem instalar Playwright nem baixar outro navegador.

A impressão roda num processo próprio: a exportação acontece na thread do
worker, e objetos do QtWebEngine só podem viver na thread principal de um
QApplication. Uso direto: python qt_pdf.py livro.html livro.pdf
"""
import importlib.util
import os
import subprocess
import sys

PAGE_MARGIN_MM = 18
FONT_SETTLE_MS = 1000  # fontes web (Merida) e imagens depois do loadFinished
TIMEOUT_S = 180


def available():
    try:
        return importlib.util.find_spec("PySide6.QtWebEngineWidgets") is not None
    except ImportError:
        return False


def render_pdf_with_qt(html_path, pdf_path):
    """Gera pdf_path a partir de html_path num processo filho; erro vira RuntimeError."""
    completed = subprocess.run(
        [sys.executable, os.path.abspath(__file__), html_path, pdf_path],
        capture_output=True,
        text=True,
        timeout=TIMEOUT_S,
    )
    if completed.returncode != 0:  # o arquivo ausente e conferido por write_pdf_file
        detail = completed.stderr.strip().splitlines()
        raise RuntimeError("Não foi possível gerar o PDF com o Qt WebEngine"
                           + (f": {detail[-1]}" if detail else "."))


def print_html_to_pdf(html_path, pdf_path):
    """Imprime no processo atual, na thread principal."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QEventLoop, QMarginsF, QTimer, QUrl
    from PySide6.QtGui import QPageLayout, QPageSize
    from PySide6.QtWebEngineCore import QWebEnginePage
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication(["pgn-to-html"])
    page = QWebEnginePage()

    def wait(signal=None, ms=TIMEOUT_S * 1000):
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
    margins = QMarginsF(PAGE_MARGIN_MM, PAGE_MARGIN_MM, PAGE_MARGIN_MM, PAGE_MARGIN_MM)
    layout = QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, margins, QPageLayout.Millimeter)
    page.printToPdf(os.path.abspath(pdf_path), layout)
    if wait(page.pdfPrintingFinished)[1:] != [True]:
        raise RuntimeError("O Qt WebEngine não terminou a impressão do PDF.")


if __name__ == "__main__":
    try:
        print_html_to_pdf(sys.argv[1], sys.argv[2])
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
