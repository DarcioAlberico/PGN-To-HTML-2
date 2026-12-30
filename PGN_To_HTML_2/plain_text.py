# -*- coding: utf-8 -*-
"""Texto que entra no programa: sem os caracteres que HTML, EPUB, DOCX e SVG nao aceitam."""
import re

# Controles (menos tab e quebra de linha), metades soltas de UTF-16 e os nao caracteres U+FFFE/U+FFFF:
# um so deles, colado junto com um titulo ou um comentario, derrubava a exportacao inteira.
_FORBIDDEN = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff\ufffe\uffff]")


def clean(text):
    return _FORBIDDEN.sub("", text or "")
