# -*- coding: utf-8 -*-
"""Inventario dos textos da janela (Interface Grafica 6.1).

    python tools/ui_texts.py [--json saida.json]

Junta dois conjuntos:
- janela: o que aparece na janela de verdade (rotulos, botoes, menus, dicas, nomes e
  descricoes acessiveis, itens de lista, abas, cabecalhos de tabela), mais os dialogos
  "Escolher partidas" e "Capa do livro";
- codigo: as cadeias de texto do codigo da interface (mensagens de status, avisos, erros
  e titulos de dialogo que so aparecem em certas situacoes). Ficam de fora docstrings e
  o que e codigo (HTML, CSS, JavaScript, nomes internos).

Cada item: {"origem", "onde", "texto"}. Os testes passam cada texto por ui_copy.problems.
"""
import argparse
import ast
import glob
import json
import os
import re
import sys

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGE = os.path.join(REPO_DIR, "PGN_To_HTML_2")
SOURCES = [os.path.join("ui", os.path.basename(path)) for path in glob.glob(os.path.join(PACKAGE, "ui", "*.py"))] + [
    "ui_actions.py", "ui_messages.py", "games_filter.py", "book_suggest.py", "cover_dialog.py", "a11y.py"]
_CODE = re.compile(r"[{}]|=>|</?\w|^\s*[.#\[]|\\n\s{2,}|^\w+$|^[\w.:/\\-]+$")
_PROSE = re.compile(r"[A-Za-zÀ-ÿ]{2,}")


# ---------------------------------------------------------------- codigo

def _is_prose(text):
    """Texto para gente, nao codigo: tem palavra e nao parece HTML, CSS, JS nem identificador."""
    stripped = text.strip()
    if not _PROSE.search(stripped) or _CODE.search(stripped):
        return False
    return " " in stripped or any(char in stripped for char in "áéíóúâêôãõçÁÉÍÓÚÂÊÔÃÕÇ…")


def _docstrings(tree):
    found = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr) \
                and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
            found.add(id(body[0].value))
    return found


def code_texts(sources=SOURCES):
    items = []
    for relative in sources:
        with open(os.path.join(PACKAGE, relative), encoding="utf-8") as file_obj:
            tree = ast.parse(file_obj.read())
        skip = _docstrings(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip \
                    and _is_prose(node.value):
                items.append({"origem": "código", "onde": f"{relative.replace(os.sep, '/')}:{node.lineno}",
                              "texto": node.value})
    return items


# ---------------------------------------------------------------- janela

def _widget_texts(widget, where):
    from PySide6.QtWidgets import QComboBox, QTabWidget, QTableWidget

    texts = []
    for attribute in ("text", "placeholderText", "toolTip", "statusTip", "accessibleName", "accessibleDescription",
                      "windowTitle", "title"):
        getter = getattr(widget, attribute, None)
        value = getter() if callable(getter) else None
        if isinstance(value, str) and value.strip():
            texts.append((f"{where}.{attribute}", value))
    if isinstance(widget, QComboBox):
        texts += [(f"{where}.item", widget.itemText(index)) for index in range(widget.count())]
    if isinstance(widget, QTabWidget):
        texts += [(f"{where}.aba", widget.tabText(index)) for index in range(widget.count())]
    if isinstance(widget, QTableWidget):
        texts += [(f"{where}.coluna", widget.horizontalHeaderItem(index).text())
                  for index in range(widget.columnCount()) if widget.horizontalHeaderItem(index)]
    return texts


def _action_texts(actions, where):
    texts = []
    for action in actions:
        if action.isSeparator():
            continue
        name = action.objectName() or action.text()
        for attribute in ("text", "toolTip", "statusTip"):
            value = getattr(action, attribute)()
            if value.strip():
                texts.append((f"{where}/{name}.{attribute}", value))
    return texts


def window_texts(app):
    """Textos da janela aberta e dos dialogos de partidas e de capa."""
    from PySide6.QtWidgets import QWidget

    pairs = [("janela.windowTitle", app.window.windowTitle())]
    for widget in [app.window] + app.window.findChildren(QWidget):
        where = f"{type(widget).__name__}:{widget.objectName() or widget.accessibleName() or ''}".rstrip(":")
        pairs += _widget_texts(widget, where)
    from PySide6.QtWidgets import QMenu

    pairs += _action_texts(app.window.menuBar().actions(), "menu")
    # Submenus por findChildren: QAction.menu() no PySide6 apaga o submenu quando o objeto
    # Python some (o menu Abrir recente morria e o teste seguinte falhava).
    for menu in app.window.findChildren(QMenu):
        pairs += _action_texts(menu.actions(), f"menu/{menu.title()}")
    pairs += _action_texts(app.toolbar.actions(), "barra")
    pairs += _dialog_texts(app)
    seen, items = set(), []
    for where, text in pairs:
        if (where, text) not in seen:
            seen.add((where, text))
            items.append({"origem": "janela", "onde": where, "texto": text})
    return items


def _dialog_texts(app):
    from PySide6.QtWidgets import QWidget

    try:
        from ui.games_dialog import GamesDialog
        from cover_dialog import CoverEditorDialog
    except ImportError:
        from PGN_To_HTML_2.ui.games_dialog import GamesDialog
        from PGN_To_HTML_2.cover_dialog import CoverEditorDialog
    pairs = []
    games = GamesDialog([], None, None)  # sem pai: nao sobram na janela depois (deleteLater espera o laco)
    covers = CoverEditorDialog(None, app.get_book_info(with_cover=False))
    for name, dialog in (("Escolher partidas", games), ("Capa do livro", covers)):
        for widget in [dialog] + dialog.findChildren(QWidget):
            pairs += _widget_texts(widget, f"{name}/{type(widget).__name__}")
        dialog.deleteLater()
    return pairs


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", help="grava o inventario neste arquivo")
    args = parser.parse_args(argv)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["APPDATA"] = __import__("tempfile").mkdtemp(prefix="ui_texts_")
    fonts = os.path.join(os.environ.get("SystemRoot", "C:" + os.sep + "Windows"), "Fonts")
    if os.path.isdir(fonts):
        os.environ.setdefault("QT_QPA_FONTDIR", fonts)
    sys.path.insert(0, PACKAGE)
    from PySide6.QtWidgets import QApplication

    import PGN_para_Livro_PERFEITO8 as backend
    import pgn_qt_window
    import ui_copy

    QApplication([sys.argv[0]])
    items = window_texts(pgn_qt_window.App(backend)) + code_texts()
    for item in items:
        item["problemas"] = [list(problem) for problem in ui_copy.problems(item["texto"])]
    if args.json:
        with open(args.json, "w", encoding="utf-8") as file_obj:
            json.dump(items, file_obj, ensure_ascii=False, indent=1)
    sys.stdout.reconfigure(encoding="utf-8")
    bad = [item for item in items if item["problemas"]]
    print(json.dumps({"textos": len(items), "com_problema": len(bad)}, ensure_ascii=False))
    sys.stdout.flush()
    os._exit(1 if bad else 0)


if __name__ == "__main__":
    main()
