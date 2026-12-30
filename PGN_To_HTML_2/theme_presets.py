# -*- coding: utf-8 -*-
"""Tema do livro x estilo dos comentarios (Interface Grafica, UI-RF-11).

Antes eram 20 entradas numa lista so (10 temas, mais 5 "comentarios limpos" e
5 "sem fundo"). Aqui sao dois eixos independentes: 10 temas e 3 estilos de
comentario. Desde 2026-12-30, 24 temas (7 no estilo de editoras de xadrez): 72 combinacoes. A chave de texto continua a mesma das 20 antigas
(preferencias salvas e linha de comando seguem valendo).

Puro, sem Qt e sem leitura de arquivo: html_export carrega os CSS.
"""

# Ordem de exibicao. Rotulos seguem o glossario da spec (§8.1).
THEMES = (
    ("classic", "Clássico"),
    ("modern", "Moderno limpo"),
    ("print-a4", "Impressão A4"),
    ("ereader", "Leitor de e-book"),
    ("tactics", "Estudo tático"),
    ("manuscript", "Manuscrito editorial"),
    ("contrast", "Alto contraste"),
    ("magazine", "Revista enxadrista"),
    ("green-board", "Tabuleiro verde"),
    ("minimal", "Minimalista amplo"),
    ("newspaper", "Coluna de jornal"),
    ("notebook", "Caderno de estudo"),
    ("vintage", "Sépia antigo"),
    ("technical", "Relatório técnico"),
    ("large-print", "Letra grande"),
    ("compact", "Compacto"),
    ("night", "Noturno"),
    ("publisher-quality", "Estilo Quality Chess"),
    ("publisher-course", "Estilo Quality Chess (treino)"),
    ("publisher-everyman", "Estilo Everyman Chess"),
    ("publisher-nic", "Estilo New In Chess"),
    ("publisher-gambit", "Estilo Gambit"),
    ("publisher-thinkers", "Estilo Thinkers Publishing"),
    ("publisher-solis", "Estilo Solis"),
)

# Os modelos de editora somam o proprio CSS a este (colunas na impressao, diagrama em cinza).
PUBLISHER_PREFIX = "publisher-"
_PUBLISHER_BASE = "publisher.css"

# boxed: o CSS base (recuo, fundo e filete). flat: sem recuo nem filete, com
# fundo (comments-flat.css). plain: com recuo, sem fundo nem filete (comments-plain.css).
COMMENT_STYLES = (
    ("boxed", "Em caixa (padrão)"),
    ("flat", "Faixa sem recuo"),
    ("plain", "Recuo sem fundo"),
)

_THEME_FILES = {key: (None if key == "classic" else f"{key}.css") for key, _ in THEMES}
_COMMENT_FILES = {"boxed": None, "flat": "comments-flat.css", "plain": "comments-plain.css"}
_SUFFIXES = (("flat", "-flat-comments"), ("plain", "-plain"))


def split_preset(key):
    """'magazine-flat-comments' -> ('magazine', 'flat'); 'classic' -> ('classic', 'boxed')."""
    for comments, suffix in _SUFFIXES:
        if key.endswith(suffix) and key[: -len(suffix)] in _THEME_FILES:
            return key[: -len(suffix)], comments
    if key in _THEME_FILES:
        return key, "boxed"
    raise ValueError(f"Tema CSS desconhecido: {key}")


def join_preset(theme, comments):
    if theme not in _THEME_FILES or comments not in _COMMENT_FILES:
        raise ValueError(f"Combinação de tema desconhecida: {theme}, {comments}")
    return theme + dict(_SUFFIXES).get(comments, "")


def preset_files(theme, comments):
    """Arquivos de styles/ que o tema soma ao CSS base, na ordem."""
    base = _PUBLISHER_BASE if theme.startswith(PUBLISHER_PREFIX) else None
    return tuple(name for name in (base, _THEME_FILES[theme], _COMMENT_FILES[comments]) if name)


def is_preset(key):
    try:
        split_preset(key)
    except ValueError:
        return False
    return True
