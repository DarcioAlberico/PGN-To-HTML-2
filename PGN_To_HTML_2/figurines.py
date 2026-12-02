# -*- coding: utf-8 -*-
"""Figurinos nos lances e maiúscula no início dos parágrafos.

O lance continua em SAN com letras inglesas (K Q R B N): no HTML a letra da
peça ganha <span class="fig">, que a fonte de figurinos desenha como peça;
copiar o texto ou lê-lo em voz alta ainda dá "Nf3". No DOCX a letra vira o
figurino Unicode (♘f3), porque o Word não leva a fonte junto.
"""
import html
import re

FIGURINE_FONT_FILENAME = "SkakNew.otf"
FIGURINE_FONT_FAMILY = "PGN Figurine"
FIGURINE_CSS_MARKER = "/* pgn-to-html: figurinos v1 */"

# Letra de peça no SAN: no começo do lance (Nf3, Qxd8+, Rae1, "12. Nf3",
# "(Bb5") ou na promoção (e8=Q). Antes dela só espaço, ponto, "(" ou o início.
_PIECE = re.compile(r"(?<![^\s.(])[KQRBN](?=[a-h1-8x])|(?<==)[QRBN]")

UNICODE_FIGURINES = {"K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘"}


def figurine_html(text):
    """Lance em SAN -> HTML escapado com as letras de peça em <span class="fig">."""
    return _PIECE.sub(lambda m: f'<span class="fig">{m.group(0)}</span>', html.escape(text or ""))


_FIG_TAG = re.compile(r'<span class="fig">([KQRBN])</span>')


def strip_figurine_tags(html_text):
    """Desfaz figurine_html: '<span class="fig">N</span>f3' -> 'Nf3' (o resto do HTML fica)."""
    return _FIG_TAG.sub(lambda m: m.group(1), html_text or "")


def figurine_parts(text):
    """Lance em SAN -> [(trecho, é_figurino)], com o figurino já em Unicode (para o DOCX)."""
    parts = []
    position = 0
    for match in _PIECE.finditer(text or ""):
        if match.start() > position:
            parts.append((text[position:match.start()], False))
        parts.append((UNICODE_FIGURINES[match.group(0)], True))
        position = match.end()
    if position < len(text or ""):
        parts.append((text[position:], False))
    return parts


def figurine_css(font_href):
    font_format = "opentype" if font_href.lower().endswith(".otf") else "truetype"
    return f"""{FIGURINE_CSS_MARKER}
@font-face {{
    font-family: "{FIGURINE_FONT_FAMILY}";
    src: url("{html.escape(font_href)}") format("{font_format}");
    font-style: normal;
    font-weight: normal;
    font-display: block;
}}
.fig {{
    font-family: "{FIGURINE_FONT_FAMILY}", serif;
    font-style: normal;  /* a fonte nao tem italico: peca inclinada na variante fica estranha */
    font-size: 1.12em;  /* o figurino e mais baixo que as letras do texto */
    line-height: 1;
}}
"""


# Abertura que não muda a maiúscula: aspas, parêntese, travessão, ¿ ¡.
_LEADING = "\"'“‘«([¿¡—–- \t\n"
# Primeira palavra que é casa ou lance de peão ("e4 era melhor", "dxe5"): fica minúscula.
_PAWN_OR_SQUARE = re.compile(r"[a-h](?:x[a-h])?[1-8]")


def capitalize_paragraph(text):
    """Primeira letra do parágrafo em maiúscula, salvo quando o parágrafo começa por um lance de peão."""
    if not text:
        return text
    start = len(text) - len(text.lstrip(_LEADING))
    if start >= len(text) or not text[start].islower() or _PAWN_OR_SQUARE.match(text, start):
        return text
    return text[:start] + text[start].upper() + text[start + 1:]
