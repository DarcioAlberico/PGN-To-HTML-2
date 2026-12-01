# -*- coding: utf-8 -*-
"""Abre uma página HTML no Chromium do Qt WebEngine, para os testes visuais.

    python tests/pagina_chromium.py largura livro.html 375
        imprime JSON com a largura da janela (inner) e a largura rolável (scroll)
    python tests/pagina_chromium.py pdf livro.html livro.pdf
        imprime a página em PDF A4 (margens de 18 mm)

Roda em processo próprio: o QtWebEngine não gosta de muitas janelas num
mesmo processo, e os testes da janela do programa já usam uma.
"""
import json
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QMarginsF, QSize, QTimer, QUrl  # noqa: E402
from PySide6.QtGui import QPageLayout, QPageSize  # noqa: E402
from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

WIDTH_SCRIPT = "JSON.stringify({inner: window.innerWidth, scroll: document.documentElement.scrollWidth})"


def _wait(signal=None, ms=30000):
    loop = QEventLoop()
    if signal is not None:
        signal.connect(lambda *_: loop.quit())
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def open_page(path, width):
    QApplication.instance() or QApplication(sys.argv)
    view = QWebEngineView()
    view.resize(QSize(width, 900))
    view.show()
    loaded = view.loadFinished
    view.load(QUrl.fromLocalFile(os.path.abspath(path)))
    _wait(loaded)
    _wait(ms=1000)  # fontes web e imagens
    return view


def measure_width(path, width):
    view = open_page(path, width)
    box = {}
    done = QEventLoop()
    view.page().runJavaScript(WIDTH_SCRIPT, 0, lambda value: (box.update(v=value), done.quit()))
    QTimer.singleShot(10000, done.quit)
    done.exec()
    return json.loads(box["v"])


def print_pdf(path, pdf_path):
    view = open_page(path, 1280)  # a view precisa viver ate o fim da impressao
    page = view.page()
    layout = QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, QMarginsF(18, 18, 18, 18),
                         QPageLayout.Millimeter)
    finished = page.pdfPrintingFinished
    page.printToPdf(os.path.abspath(pdf_path), layout)
    _wait(finished)
    return {"bytes": os.path.getsize(pdf_path) if os.path.exists(pdf_path) else 0}


if __name__ == "__main__":
    mode, html_path, target = sys.argv[1:4]
    result = measure_width(html_path, int(target)) if mode == "largura" else print_pdf(html_path, target)
    print(json.dumps(result))
