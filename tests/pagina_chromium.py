# -*- coding: utf-8 -*-
"""Abre uma página HTML no Chromium do Qt WebEngine, para os testes visuais.

    python tests/pagina_chromium.py largura livro.html 375
        imprime JSON com a largura da janela (inner) e a largura rolável (scroll)
    python tests/pagina_chromium.py pdf livro.html livro.pdf
        imprime a página em PDF A4 (margens de 18 mm)
    python tests/pagina_chromium.py contraste pasta -
        para cada .html da pasta, os textos abaixo do contraste AA da WCAG
        (4,5:1; 3:1 para texto grande), contra o fundo efetivo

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

# Luminancia relativa e razao de contraste como na WCAG 2.x. O fundo efetivo
# compoe as camadas semitransparentes ate a primeira opaca (ou o branco).
CONTRAST_SCRIPT = r"""
(() => {
  const parse = c => { const m = c.match(/[\d.]+/g).map(Number); return {r: m[0], g: m[1], b: m[2], a: m.length > 3 ? m[3] : 1}; };
  const channel = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
  const lum = c => 0.2126 * channel(c.r) + 0.7152 * channel(c.g) + 0.0722 * channel(c.b);
  const background = el => {
    const layers = [];
    for (let e = el; e; e = e.parentElement) {
      const c = parse(getComputedStyle(e).backgroundColor);
      if (c.a > 0) layers.push(c);
      if (c.a >= 1) break;
    }
    let base = {r: 255, g: 255, b: 255};
    for (const c of layers.reverse()) {
      base = {r: c.r * c.a + base.r * (1 - c.a), g: c.g * c.a + base.g * (1 - c.a), b: c.b * c.a + base.b * (1 - c.a)};
    }
    return base;
  };
  const failing = {};
  for (const el of document.querySelectorAll('body *')) {
    const hasText = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (!hasText || el.getClientRects().length === 0) continue;
    const style = getComputedStyle(el);
    const fg = lum(parse(style.color)), bg = lum(background(el));
    const ratio = (Math.max(fg, bg) + 0.05) / (Math.min(fg, bg) + 0.05);
    const size = parseFloat(style.fontSize), bold = parseInt(style.fontWeight) >= 700;
    const large = size >= 24 || (bold && size >= 18.66);
    if (ratio < (large ? 3 : 4.5)) failing[el.tagName + '.' + el.className] = Math.round(ratio * 100) / 100;
  }
  return JSON.stringify(failing);
})()
"""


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


def _run_script(view, script):
    box = {}
    done = QEventLoop()
    view.page().runJavaScript(script, 0, lambda value: (box.update(v=value), done.quit()))
    QTimer.singleShot(10000, done.quit)
    done.exec()
    return json.loads(box["v"])


def measure_width(path, width):
    return _run_script(open_page(path, width), WIDTH_SCRIPT)


def low_contrast(folder):
    result = {}
    for name in sorted(os.listdir(folder)):
        if name.endswith(".html"):
            view = open_page(os.path.join(folder, name), 1280)
            result[name] = _run_script(view, CONTRAST_SCRIPT)
            view.close()
    return result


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
    if mode == "largura":
        result = measure_width(html_path, int(target))
    elif mode == "contraste":
        result = low_contrast(html_path)
    else:
        result = print_pdf(html_path, target)
    print(json.dumps(result))
