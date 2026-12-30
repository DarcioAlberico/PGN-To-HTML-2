# -*- coding: utf-8 -*-
"""Capturas de referência da interface (UI-RNF-08).

    python tools/ui_snapshot.py livro  --out PASTA [--temas classic,modern|todos] [--larguras 375,1280]
    python tools/ui_snapshot.py janela --out PASTA [--tamanho 1280x720] [--aba previa|pgn]
    python tools/ui_snapshot.py todas  --out PASTA

livro: o livro de amostra (partidas do corpus, timestamp=False) em cada tema e
largura, página inteira. Determinístico: duas execuções na mesma máquina dão os
mesmos bytes, então as capturas se comparam por pixel.

janela: a janela real, para os olhos. Offscreen, Chromium sem GPU (sem isso a
prévia sai em branco), fonte da interface fixa, APPDATA temporário, relógio
fixo, cursor sem piscar. Uma janela por processo: "todas" chama este programa
uma vez por captura. Prévia com MIN_PREVIEW_COLORS cores ou menos é falha.

Imprime JSON na última linha; código de saída 1 se uma captura falhar.
"""
import argparse
import datetime
import json
import os
import sys
import tempfile

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_DIR, "PGN_To_HTML_2"))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Offscreen, o Qt não acha as fontes do sistema sem isto: os textos da janela
# saíam como quadradinhos (a prévia, do Chromium, não).
_FONTS = os.path.join(os.environ.get("SystemRoot", "C:" + os.sep + "Windows"), "Fonts")
if os.path.isdir(_FONTS):
    os.environ.setdefault("QT_QPA_FONTDIR", _FONTS)
if "--disable-gpu" not in os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", ""):
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "") + " --disable-gpu").strip()

SAMPLE_GAMES = ("19_opera_comentada", "03_variantes_aninhadas", "11_exercicio", "12_invalida_e_valida")
APP_FONT = ("Segoe UI", 9)
FIXED_NOW = datetime.datetime(2026, 1, 15, 10, 30)
MIN_PREVIEW_COLORS = 16
MAX_PAGE_HEIGHT = 6000
WINDOW_SIZES = ("1280x720", "1093x650")
WINDOW_TABS = {"pgn": 0, "previa": 1}


def sample_pgn():
    import converter

    corpus = os.path.join(REPO_DIR, "tests", "corpus")
    return "".join(converter.read_pgn_file(os.path.join(corpus, name + ".pgn"))[0] + "\n\n" for name in SAMPLE_GAMES)


def preview_colors(image, step=3):
    """Cores distintas numa amostra da imagem: prévia em branco tem 1 ou 2."""
    return len({image.pixel(x, y) for x in range(0, image.width(), step) for y in range(0, image.height(), step)})


# ---------------------------------------------------------------- Qt

def _qt_app():
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([sys.argv[0]])
    app.setFont(QFont(*APP_FONT))
    app.setCursorFlashTime(0)
    return app


def _wait(ms=None, signal=None, timeout_ms=30000):
    from PySide6.QtCore import QEventLoop, QTimer

    loop = QEventLoop()
    if signal is not None:
        signal.connect(lambda *_: loop.quit())
    QTimer.singleShot(ms if ms is not None else timeout_ms, loop.quit)
    loop.exec()


def _run_js(page, script):
    from PySide6.QtCore import QEventLoop, QTimer

    box = {}
    loop = QEventLoop()
    page.runJavaScript(script, 0, lambda value: (box.update(v=value), loop.quit()))
    QTimer.singleShot(10000, loop.quit)
    loop.exec()
    return box.get("v")


# Pede cada fonte e olha o estado de cada uma: document.fonts.status diz 'loaded' tambem antes de o
# Chromium comecar a carregar, e enquanto a de figurinos carrega (font-display: block) as pecas somem.
READY_JS = """[...document.fonts].forEach(f => { if (f.status === 'unloaded') f.load().catch(() => {}); });
[...document.fonts].every(f => f.status === 'loaded') && [...document.images].every(i => i.complete)"""
PENDING_JS = """[...document.fonts].filter(f => f.status !== 'loaded').map(f => f.family + ': ' + f.status)
.concat([...document.images].filter(i => !i.complete).map(i => i.src)).join(', ')"""


def _settled_grab(widget, attempts=30, stable=3):
    """Captura quando `stable` capturas seguidas, a 300 ms, são iguais.

    Duas iguais não bastavam: o Chromium rasteriza em blocos, e duas capturas
    da página ainda sem texto (só o fundo) também são iguais.
    """
    previous, repeats = None, 0
    for _ in range(attempts):
        _wait(300)
        image = widget.grab().toImage()
        repeats = repeats + 1 if previous is not None and image == previous else 1
        previous = image
        if repeats >= stable:
            break
    return previous


MARK_COLOR = "#fe01fd"  # nao existe em nenhum tema
MARK_SIZE = 8
MARK_JS = """(() => { const m = document.createElement('div'); m.id = 'ui-snapshot-mark';
m.style.cssText = 'all:initial;position:fixed;right:0;bottom:0;width:%dpx;height:%dpx;background:%s;z-index:2147483647';
document.documentElement.append(m); })()""" % (MARK_SIZE, MARK_SIZE, MARK_COLOR)
UNMARK_JS = "document.getElementById('ui-snapshot-mark').remove()"


def _wait_repaint(view, attempts=100):
    """Espera a imagem mostrar a pagina de agora: uma marca no canto tem de aparecer e depois sumir.

    Com a maquina ocupada, a imagem da view fica parada no quadro de antes da fonte carregar por mais
    tempo do que qualquer espera fixa, e capturas seguidas iguais nao mostram isso.
    """
    for script, expected in ((MARK_JS, True), (UNMARK_JS, False)):
        _run_js(view.page(), script)
        for _ in range(attempts):
            if _shows_mark(view) == expected:
                break
            _wait(100)
        else:
            raise RuntimeError("a imagem da pagina nao se atualizou")


def _shows_mark(view):
    from PySide6.QtCore import QRect

    corner = view.grab(QRect(view.width() - MARK_SIZE, view.height() - MARK_SIZE, MARK_SIZE, MARK_SIZE)).toImage()
    return corner.pixelColor(corner.width() // 2, corner.height() // 2).name() == MARK_COLOR


def _load(view, html_path):
    from PySide6.QtCore import QUrl

    view.load(QUrl.fromLocalFile(html_path))
    _wait(signal=view.loadFinished)
    # Sem barra de rolagem: com ela, a largura útil muda 15 px entre a altura
    # inicial e a página inteira, e a captura pegava um ou outro arranjo.
    _run_js(view.page(), "document.documentElement.style.overflow = 'hidden'")
    for _ in range(50):
        if _run_js(view.page(), READY_JS):
            return _wait_repaint(view)
        _wait(100)
    raise RuntimeError(f"{os.path.basename(html_path)} nao carregou: {_run_js(view.page(), PENDING_JS)}")


# ---------------------------------------------------------------- livro

def snapshot_book(out_dir, presets, widths):
    import chess_diagrams
    import PGN_para_Livro_PERFEITO8 as backend
    from models import BookInfo
    from PySide6.QtCore import QSize
    from PySide6.QtWebEngineWidgets import QWebEngineView

    _qt_app()
    os.makedirs(out_dir, exist_ok=True)
    saved = []
    with tempfile.TemporaryDirectory(prefix="ui_snapshot_livro_") as work:
        result = backend.convert_pgn(sample_pgn(), output_dir=work, exercise_mode="both")
        chess_diagrams.copy_support_files(chess_diagrams.CLASSIC_DIAGRAM_STYLE, work)  # a fonte de figurinos
        for preset in presets:
            html_path = os.path.join(work, f"{preset}.html")
            with open(html_path, "w", encoding="utf-8") as page:
                page.write(backend.gerar_html_final(result.blocks, css_preset=preset, summaries=result.summaries,
                                                    timestamp=False, info=BookInfo(title="Livro de amostra")))
            for width in widths:
                # Já na altura máxima: redimensionar depois de carregar deixava
                # blocos sem texto na captura. Recorta-se à altura da página.
                view = QWebEngineView()
                view.resize(QSize(width, MAX_PAGE_HEIGHT))
                view.show()
                _load(view, html_path)
                height = int(_run_js(view.page(), "document.documentElement.scrollHeight") or MAX_PAGE_HEIGHT)
                image = _settled_grab(view).copy(0, 0, width, min(height, MAX_PAGE_HEIGHT))
                path = os.path.join(out_dir, f"livro-{preset}-{width}.png")
                image.save(path, "PNG")
                saved.append(path)
                view.close()
                view.deleteLater()
    return {"modo": "livro", "capturas": len(saved), "arquivos": saved}


# ---------------------------------------------------------------- janela

class _FixedClock(datetime.datetime):
    @classmethod
    def now(cls, tz=None):
        return FIXED_NOW


def snapshot_window(out_dir, size, tab, color_mode="light", text_scale=100):
    from unittest import mock

    os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ui_snapshot_appdata_")
    import html_export
    import PGN_para_Livro_PERFEITO8 as backend
    import pgn_qt_window

    html_export.datetime = _FixedClock  # "Gerado em ..." sempre igual
    pgn_qt_window.preview.datetime = _FixedClock  # "Prévia atualizada às ..." também (ui/preview.py)
    _qt_app()
    width, height = (int(part) for part in size.lower().split("x"))
    with mock.patch.object(pgn_qt_window.App, "show_result"):  # sem caixa de "Sucesso" por cima
        window = pgn_qt_window.App(backend)
        window.set_color_mode(color_mode, save=False)  # G4: modo de cor e tamanho do texto
        window.set_text_scale(text_scale, save=False)
        window.window.resize(width, height)
        window.on_window_resized(width)  # como no programa: decide o painel antes de mostrar
        window.window.show()
        window.txt_pgn.setPlainText(sample_pgn())
        window.iniciar_processamento()
        window.worker.wait(120)
        window.check_queue()
        window.left_tabs.setCurrentIndex(0)  # PGN; a previa fica ao lado (ou em aba, se estreita)
        if tab == "previa":
            window.focus_preview()
        window.refresh_html_viewer_now()
        _wait(signal=window.html_view.loadFinished, timeout_ms=15000)
        for _ in range(50):
            if _run_js(window.html_view.page(), READY_JS):
                break
            _wait(100)
        image = _settled_grab(window.window)
        colors = preview_colors(_settled_grab(window.html_view)) if tab == "previa" else None
    os.makedirs(out_dir, exist_ok=True)
    suffix = ("" if color_mode == "light" else f"-{color_mode}") + ("" if text_scale == 100 else f"-texto{text_scale}")
    path = os.path.join(out_dir, f"janela-{width}x{height}-{tab}{suffix}.png")
    image.save(path, "PNG")
    report = {"modo": "janela", "arquivo": path, "cores_previa": colors, "minimo": MIN_PREVIEW_COLORS}
    report["ok"] = colors is None or colors > MIN_PREVIEW_COLORS
    return report


def snapshot_all(out_dir):
    import subprocess

    reports = []
    for size in WINDOW_SIZES:
        for tab in WINDOW_TABS:
            done = subprocess.run([sys.executable, os.path.abspath(__file__), "janela", "--out", out_dir,
                                   "--tamanho", size, "--aba", tab], capture_output=True, text=True, timeout=300)
            lines = done.stdout.strip().splitlines()
            reports.append(json.loads(lines[-1]) if lines else {"ok": False, "erro": done.stderr[-500:]})
    book = snapshot_book(os.path.join(out_dir, "livro"), _all_presets(), (375, 1280))
    return {"modo": "todas", "janela": reports, "livro": book["capturas"], "ok": all(r.get("ok") for r in reports)}


def _all_presets():
    """Todos os temas e, dos mais antigos, tambem a segunda forma de comentario."""
    import html_export
    import theme_presets

    keys = [key for key, _label in theme_presets.THEMES] + [key for _label, key in html_export.get_css_preset_options()]
    return list(dict.fromkeys(keys))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Capturas de referência da interface (UI-RNF-08).")
    parser.add_argument("modo", choices=("livro", "janela", "todas"))
    parser.add_argument("--out", required=True)
    parser.add_argument("--temas", default="todos", help="chaves de tema separadas por vírgula, ou 'todos'")
    parser.add_argument("--larguras", default="375,1280")
    parser.add_argument("--tamanho", default=WINDOW_SIZES[0], help="LARGURAxALTURA da janela")
    parser.add_argument("--aba", default="previa", choices=sorted(WINDOW_TABS))
    parser.add_argument("--cor", default="light", choices=("light", "dark"), help="modo de cor da janela (G4)")
    parser.add_argument("--texto", type=int, default=100, help="Tamanho do texto da interface, em %%")
    args = parser.parse_args(argv)
    if args.modo == "livro":
        presets = _all_presets() if args.temas == "todos" else args.temas.split(",")
        report = snapshot_book(args.out, presets, [int(w) for w in args.larguras.split(",")])
        report["ok"] = True
    elif args.modo == "janela":
        report = snapshot_window(args.out, args.tamanho, args.aba, args.cor, args.texto)
    else:
        report = snapshot_all(args.out)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
