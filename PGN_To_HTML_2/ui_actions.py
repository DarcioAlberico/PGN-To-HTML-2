# -*- coding: utf-8 -*-
"""Tabela unica das acoes da janela (Interface Grafica, UI-RF-03).

Puro, sem Qt. A janela cria um QAction por linha (menu, atalho, dica) e
liga cada um a um metodo pelo id; a lista do F1 sai da mesma tabela. Assim
menu, atalho e ajuda nao divergem.

Contexto do atalho: "window" vale na janela toda; "html" so com o editor de
HTML ou a previa em foco. O Qt nao dispara nenhuma de duas acoes com o mesmo
atalho no mesmo contexto (R3-12), por isso shortcut_conflicts e testado.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Action:
    id: str
    text: str            # com mnemonico (&) e reticencias quando abre dialogo
    menu: str
    shortcuts: tuple = ()
    context: str = "window"
    tip: str = ""        # dica sem o atalho; vazio = o proprio texto
    idle_only: bool = False  # desabilitada enquanto ha trabalho em andamento
    checkable: bool = False


MENUS = (
    ("file", "&Arquivo"),
    ("edit", "&Editar"),
    ("view", "&Ver"),
    ("book", "&Livro"),
    ("tools", "&Ferramentas"),
    ("help", "Aj&uda"),
)

ACTIONS = (
    Action("open_pgn", "&Abrir PGN…", "file", ("Ctrl+O",), tip="Abrir um arquivo PGN"),
    Action("open_example", "Abrir e&xemplo", "file", tip="Abrir uma partida de exemplo (a Partida da Ópera)"),
    Action("save_pgn", "&Salvar PGN", "file", ("Ctrl+S",), tip="Salvar o PGN no arquivo aberto"),
    Action("save_pgn_as", "Salvar PGN &como…", "file", ("Ctrl+Shift+S",)),
    Action("export_html", "Exportar &HTML…", "file", ("Ctrl+Shift+H",), idle_only=True),
    Action("export_epub", "Exportar &EPUB…", "file", idle_only=True),
    Action("export_docx", "Exportar &DOCX…", "file", idle_only=True),
    Action("export_pdf", "Exportar &PDF…", "file", ("Ctrl+Shift+P",), idle_only=True),
    Action("open_browser", "Abrir no &navegador", "file", ("Ctrl+Shift+B",),
           tip="Abrir o livro no navegador padrão", idle_only=True),
    Action("open_last_folder", "Abrir pas&ta da última exportação", "file"),
    Action("quit", "Sai&r", "file", ("Ctrl+Q",)),
    Action("find", "&Localizar…", "edit", ("Ctrl+F",), tip="Localizar texto no editor"),
    Action("go_to_line", "Ir para a li&nha…", "edit", ("Ctrl+G",)),
    Action("focus_book", "Ir para os &dados do livro", "view", ("Ctrl+1",)),
    Action("focus_source", "Ir para a &fonte", "view", ("Ctrl+2",)),
    Action("focus_preview", "Ir para a &prévia", "view", ("Ctrl+3",)),
    Action("focus_problems", "Ir para os p&roblemas", "view", ("Ctrl+4",)),
    Action("next_region", "Próxima re&gião", "view", ("F6",), tip="Ir para a próxima região da janela"),
    Action("prev_region", "Região a&nterior", "view", ("Shift+F6",)),
    Action("toggle_wrap", "&Quebrar linhas", "view", checkable=True),
    # Alternativa ao arrasto do divisor entre Fonte e Previa (UI-RF-03, WCAG 2.5.7).
    Action("split_source", "Ampliar a font&e", "view", tip="Dar mais espaço à Fonte"),
    Action("split_preview", "Ampliar a pré&via", "view", tip="Dar mais espaço à Prévia"),
    Action("split_even", "Div&idir igualmente", "view", tip="Fonte e Prévia do mesmo tamanho"),
    Action("generate", "&Gerar livro", "book", ("F5", "Ctrl+Return"), tip="Gerar o livro a partir do PGN"),
    Action("cancel", "&Cancelar", "book", ("Esc",), tip="Cancelar o trabalho em andamento"),
    Action("validate", "&Validar PGN", "book", ("F7",), idle_only=True),
    Action("choose_games", "&Escolher partidas…", "book", idle_only=True),
    Action("insert_diagram", "&Inserir diagrama aqui", "book", ("Ctrl+D",), context="html",
           tip="Inserir um diagrama da posição no cursor do HTML", idle_only=True),
    Action("cover", "Ca&pa do livro…", "book", tip="Criar ou editar a capa do livro"),
    Action("clear_temp", "&Limpar diagramas temporários", "tools", idle_only=True),
    Action("shortcuts_help", "&Atalhos de teclado", "help", ("F1",)),
    Action("about", "&Sobre", "help"),
)

_BY_ID = {action.id: action for action in ACTIONS}
_MENU_TITLES = dict(MENUS)


def by_id(action_id):
    return _BY_ID[action_id]


def mnemonic(text):
    """Letra do mnemonico ('&Abrir' -> 'a'); '&&' e um & literal; None sem mnemonico."""
    index = 0
    while index < len(text) - 1:
        if text[index] == "&":
            if text[index + 1] != "&":
                return text[index + 1].lower()
            index += 1
        index += 1
    return None


def plain_text(text):
    """Texto para dica e ajuda: sem mnemonico e sem reticencias."""
    return text.replace("&&", "\0").replace("&", "").replace("\0", "&").replace("…", "")


def normalize_shortcut(shortcut):
    return shortcut.replace(" ", "").upper()


def tooltip(action):
    """Dica com o atalho principal ('Gerar o livro a partir do PGN (F5)')."""
    text = action.tip or plain_text(action.text)
    return f"{text} ({action.shortcuts[0]})" if action.shortcuts else text


def shortcut_conflicts(actions):
    """[(contexto, atalho, ids)] para atalhos repetidos no mesmo contexto."""
    seen = {}
    for action in actions:
        for shortcut in action.shortcuts:
            seen.setdefault((action.context, normalize_shortcut(shortcut)), []).append(action.id)
    return [(context, shortcut, tuple(ids)) for (context, shortcut), ids in seen.items() if len(ids) > 1]


def shortcut_rows():
    """Linhas (menu, acao, atalhos) da ajuda de atalhos (F1)."""
    return [
        (plain_text(_MENU_TITLES[action.menu]), plain_text(action.text), ", ".join(action.shortcuts))
        for action in ACTIONS
        if action.shortcuts
    ]


# ---------------------------------------------------------------- previa desatualizada (2.3, UI-RF-12)

# Entradas que so valem na proxima geracao: chave -> nome no aviso, na ordem do aviso.
STALE_LABELS = (
    ("pgn", "PGN"),
    ("games", "partidas"),
    ("book_title", "título"),
    ("book_author", "autor"),
    ("book_footer", "rodapé"),
    ("diagram_style", "diagramas"),
    ("content", "conteúdo"),
    ("book_index", "índices"),
    ("page_size", "formato da página"),
    ("inline_comment_max", "comentário curto"),
    ("engine", "análise com motor"),
)


def stale_reasons(current, generated):
    """O que mudou desde a ultima geracao ([] sem geracao ou sem mudanca)."""
    if not generated:
        return []
    return [label for key, label in STALE_LABELS if current.get(key) != generated.get(key)]


def stale_sentence(reasons):
    if not reasons:
        return ""
    names = reasons[0] if len(reasons) == 1 else ", ".join(reasons[:-1]) + " e " + reasons[-1]
    verb = "mudou" if len(reasons) == 1 else "mudaram"
    return f"Prévia desatualizada: {names} {verb}."
