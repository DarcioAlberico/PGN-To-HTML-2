# -*- coding: utf-8 -*-
"""Preferencias da janela, versao 2 (Interface Grafica, UI-RF-07).

Puro: sem Qt e sem disco. load() aceita qualquer coisa lida do JSON (inclusive
a versao 1, sem "version") e devolve um dicionario completo e valido: valor
invalido volta ao padrao, chave desconhecida e ignorada. dump() devolve o que
vai para o arquivo. Bytes do Qt (saveGeometry/saveState) vao em base64.
"""
import base64
import binascii

try:
    from . import page_size, theme_presets
except ImportError:
    import page_size
    import theme_presets

VERSION = 2
RECENT_LIMIT = 8
INLINE_COMMENT_DEFAULT = 120  # game_html.INLINE_COMMENT_MAX (sem importar o python-chess)


def _is_bool(value):
    return isinstance(value, bool)


def _is_str(value):
    return isinstance(value, str)


def _int_between(low, high):
    return lambda value: isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def _one_of(*options):
    return lambda value: value in options


def _keys(pairs):
    return tuple(key for key, _label in pairs)


# chave: (padrao, validador)
FIELDS = {
    "engine_enabled": (False, _is_bool),
    "engine_path": ("", _is_str),
    "engine_depth": (12, _int_between(1, 30)),
    "last_dir": (".", _is_str),
    "book_title": ("Livro de Xadrez", _is_str),
    "book_author": ("", _is_str),
    # Titulo e autor que o programa pode trocar ao abrir um PGN (None: preferencia antiga, a janela deduz).
    "book_title_auto": (None, lambda value: value is None or isinstance(value, bool)),
    "book_author_auto": (None, lambda value: value is None or isinstance(value, bool)),
    # PGN a que o titulo e o autor pertencem: abrir outro arquivo volta a sugerir os dois.
    "book_info_source": (None, lambda value: value is None or isinstance(value, str)),
    "book_footer": ("", _is_str),
    "book_subtitle": ("", _is_str),
    "book_publisher": ("", _is_str),
    "inline_comment_max": (INLINE_COMMENT_DEFAULT, _int_between(0, 1000)),
    "cover": (None, lambda value: value is None or isinstance(value, dict)),
    # Galeria do editor de capas: filtros, busca e modelos usados (cover_dialog.gallery_state).
    "cover_gallery": ({}, lambda value: isinstance(value, dict)),
    "theme": ("classic", _one_of(*_keys(theme_presets.THEMES))),
    "comments": ("boxed", _one_of(*_keys(theme_presets.COMMENT_STYLES))),
    "book_dark_adapt": (False, _is_bool),  # "Adaptar ao modo escuro do leitor" (5.9)
    "diagram_style": ("classic", lambda value: _is_str(value) and bool(value)),
    "diagram_side": ("white", _one_of("white", "side_to_move")),  # Lado do tabuleiro
    "content": ("book", _one_of("book", "exercises", "both")),
    "book_index": ("none", _one_of("none", "players", "openings", "both")),  # Indices no fim (book_index.KINDS)
    "page_size": (page_size.A4, _one_of(*page_size.PAGE_SIZES)),  # Formato da pagina
    "preview_mode": ("normal", _one_of("normal", "a4", "ereader")),
    "preview_zoom": (1.0, _one_of(0.75, 1.0, 1.25, 1.5, 2.0)),
    "preview_auto": (True, _is_bool),
    "color_mode": ("system", _one_of("system", "light", "dark")),
    "wrap_editors": ([], lambda value: isinstance(value, list) and all(name in ("pgn", "html", "css") for name in value)),
    "ui_text_scale": (100, _one_of(100, 125, 150, 175, 200)),  # Tamanho do texto da interface (4.6)
    "recent_files": ([], lambda value: isinstance(value, list)),
    "closed_sections": ([], lambda value: isinstance(value, list)),  # secoes recolhidas do painel
    "window_geometry": ("", _is_str),
    "window_state": ("", _is_str),
    "splitter_state": ("", _is_str),
}


def defaults():
    settings = {key: (type(default)(default) if isinstance(default, (list, dict)) else default)
                for key, (default, _valid) in FIELDS.items()}
    settings["version"] = VERSION
    return settings


def _migrate_theme(data):
    """Tema salvo como chave combinada ('magazine-flat-comments') vira (tema, comentarios)."""
    theme = data.get("theme")
    if isinstance(theme, str) and theme_presets.is_preset(theme) and "comments" not in data:
        data["theme"], data["comments"] = theme_presets.split_preset(theme)


def _clean_recent(paths):
    recent = []
    for path in paths:
        if isinstance(path, str) and path and path not in recent:
            recent.append(path)
    return recent[:RECENT_LIMIT]


def load(raw):
    settings = defaults()
    if not isinstance(raw, dict):
        return settings
    data = dict(raw)
    _migrate_theme(data)
    for key, (_default, valid) in FIELDS.items():
        if key in data and valid(data[key]):
            settings[key] = data[key]
    settings["recent_files"] = _clean_recent(settings["recent_files"])
    settings["closed_sections"] = list(dict.fromkeys(
        name for name in settings["closed_sections"] if isinstance(name, str) and name))
    return settings


def dump(settings):
    data = {"version": VERSION}
    for key in FIELDS:
        data[key] = settings.get(key, FIELDS[key][0])
    return data


def encode_bytes(data):
    return base64.b64encode(bytes(data)).decode("ascii")


def decode_bytes(text):
    try:
        return base64.b64decode(text or "", validate=True)
    except (binascii.Error, ValueError):
        return b""


def add_recent(recent, path):
    return _clean_recent([path] + [item for item in recent if item != path])


def existing_recent(recent, exists):
    return [path for path in recent if exists(path)]
