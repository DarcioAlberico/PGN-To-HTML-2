# -*- coding: utf-8 -*-
"""Texto cortado na janela (UI-RNF-02, Interface Grafica 4.6).

    python tools/ui_clipping.py [--escala 1.5] [--texto 150] [--tamanho 1280x720] [--modo escuro]

Abre a janela real num processo proprio (offscreen, tela do tamanho pedido vezes a escala,
QT_SCALE_FACTOR = escala), com todas as secoes do painel abertas e o painel Problemas
visivel, e lista cada rotulo, botao ou campo cujo texto nao cabe: largura ou altura menor
que o sizeHint (texto numa linha) ou altura menor que heightForWidth (texto que quebra).

Imprime JSON na ultima linha; codigo de saida 1 se houver corte.
"""
import argparse
import json
import os
import sys
import tempfile

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_DIR, "PGN_To_HTML_2"))
FONTS = os.path.join(os.environ.get("SystemRoot", "C:" + os.sep + "Windows"), "Fonts")
TOLERANCE = 1  # px: arredondamento do sizeHint com escala fracionaria


def _configure_env(scale, width, height):
    """Antes de importar o Qt: tela offscreen grande o bastante e a escala pedida."""
    config = os.path.join(tempfile.mkdtemp(prefix="ui_clipping_"), "tela.json")
    with open(config, "w", encoding="utf-8") as file_obj:
        json.dump({"screens": [{"name": "teste", "x": 0, "y": 0, "width": int(width * scale) + 64,
                                "height": int(height * scale) + 64, "logicalDpi": 96, "dpr": 1}]}, file_obj)
    # O Qt separa as opcoes da plataforma por ":"; o "C:" do caminho absoluto quebrava (saida 127).
    os.environ["QT_QPA_PLATFORM"] = "offscreen:configfile=" + os.path.relpath(config).replace(os.sep, "/")
    os.environ["QT_SCALE_FACTOR"] = str(scale)
    os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ui_clipping_appdata_")
    if os.path.isdir(FONTS):
        os.environ.setdefault("QT_QPA_FONTDIR", FONTS)
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--disable-gpu"


def describe(widget):
    name = widget.accessibleName() or getattr(widget, "text", lambda: "")() or widget.objectName()
    return f"{type(widget).__name__}: {name}"[:90]


def _text_widgets():
    from PySide6.QtWidgets import QAbstractButton, QAbstractSpinBox, QComboBox, QLabel, QLineEdit

    return QLabel, QAbstractButton, (QLineEdit, QAbstractSpinBox, QComboBox)


def _has_text(widget):
    label, button, fields = _text_widgets()
    if isinstance(widget, label):
        return bool(widget.text()) and widget.pixmap().isNull()
    if isinstance(widget, button):
        return bool(widget.text())
    return isinstance(widget, fields)


def _hidden_sideways(widget):
    """Escondido de lado por um pai (rolagem horizontal do painel): o texto nao se ve todo."""
    visible = widget.visibleRegion().boundingRect()
    if visible.height() > 0 and visible.width() + TOLERANCE < widget.width():
        return f"visivel {visible.width()} de {widget.width()}"
    return None


def _wrapped_short(widget):
    need = widget.heightForWidth(widget.width())
    return f"altura {widget.height()} < {need}" if need > widget.height() + TOLERANCE else None


def _below_hint(widget):
    label, button, _fields = _text_widgets()
    one_line = isinstance(widget, (label, button))
    hint = widget.sizeHint() if one_line else widget.minimumSizeHint()
    if widget.height() + TOLERANCE < hint.height():
        return f"altura {widget.height()} < {hint.height()}"
    if one_line and widget.width() + TOLERANCE < hint.width():
        return f"largura {widget.width()} < {hint.width()}"
    return None


def clipped(widget):
    """Motivo do corte, ou None. So texto de uma linha e de varias linhas; nada de imagem."""
    if not _has_text(widget):
        return None
    wraps = getattr(widget, "wordWrap", lambda: False)()
    return _hidden_sideways(widget) or (_wrapped_short(widget) if wraps else _below_hint(widget))


def check(scale, text_scale, size, mode):
    width, height = (int(part) for part in size.lower().split("x"))
    _configure_env(scale, width, height)
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication, QWidget

    import PGN_para_Livro_PERFEITO8 as backend
    import pgn_qt_window

    app = QApplication([sys.argv[0]])
    app.setFont(QFont("Segoe UI", 9))
    window = pgn_qt_window.App(backend)
    window.set_text_scale(text_scale, save=False)
    window.set_color_mode(mode, save=False)
    window.window.resize(width, height)
    # Como no programa: a largura salva ou inicial ja decide o painel antes de mostrar a janela.
    window.on_window_resized(width)
    window.window.show()
    for button, _content in window.sections.values():
        button.setChecked(True)
    window.show_problems(focus=False)
    for _ in range(5):
        app.processEvents()
    problems, checked = [], 0
    for widget in window.window.findChildren(QWidget):
        if not widget.isVisible() or widget.width() <= 0:
            continue
        checked += 1
        reason = clipped(widget)
        if reason:
            problems.append(f"{describe(widget)} ({reason})")
    return {"escala": scale, "texto": text_scale, "tamanho": size, "modo": mode,
            "janela": [window.window.width(), window.window.height()], "verificados": checked, "cortes": problems}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--escala", type=float, default=1.0)
    parser.add_argument("--texto", type=int, default=100, choices=(100, 125, 150, 175, 200))
    parser.add_argument("--tamanho", default="1280x720")
    parser.add_argument("--modo", default="light", choices=("light", "dark"))
    args = parser.parse_args(argv)
    report = check(args.escala, args.texto, args.tamanho, args.modo)
    sys.stdout.reconfigure(encoding="utf-8")  # o console do Windows e cp1252
    print(json.dumps(report, ensure_ascii=False))
    sys.stdout.flush()
    os._exit(1 if report["cortes"] else 0)  # sem desmontar o Qt (ver conftest)


if __name__ == "__main__":
    main()
