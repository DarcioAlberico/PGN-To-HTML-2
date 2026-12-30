# -*- coding: utf-8 -*-
"""Localizar nos editores (UI-RF-09): achados, proximo/anterior e o rotulo "3 de 12".

Puro, sem Qt. As posicoes saem em unidades UTF-16, as do QTextCursor: um caractere fora
do plano basico (emoji) conta 2, e a selecao cai no lugar certo.
"""
import os
import re
import unicodedata

try:
    from .ui_messages import number, plural
except ImportError:  # rodando como script: PGN_To_HTML_2 no sys.path
    from ui_messages import number, plural


def fold(text):
    """Minusculas e sem acentos ('Ébano' -> 'ebano', 'Fábio' -> 'fabio'): a busca da
    galeria de capas e o filtro de partidas comparam assim."""
    decomposed = unicodedata.normalize("NFD", text or "")
    return "".join(char for char in decomposed if unicodedata.category(char) != "Mn").casefold()


def changed_span(text, start, end, new_text):
    """(inicio, fim, texto novo) so do que muda ao trocar text[start:end] por new_text.

    O editor mantem o cursor e a rolagem de quem esta fora do trecho trocado."""
    old = text[start:end]
    head = len(os.path.commonprefix([old, new_text]))
    old, new_text = old[head:], new_text[head:]
    tail = len(os.path.commonprefix([old[::-1], new_text[::-1]]))
    return start + head, end - tail, new_text[:len(new_text) - tail]


def find_matches(text, query):
    """[(inicio, fim)] de cada ocorrencia, sem diferenciar maiusculas, em unidades UTF-16."""
    if not query:
        return []
    matches, offset, last = [], 0, 0
    for match in re.finditer(re.escape(query), text, re.IGNORECASE):
        offset += _utf16_len(text[last:match.start()])
        start = offset
        offset += _utf16_len(match.group(0))
        last = match.end()
        matches.append((start, offset))
    return matches


def _utf16_len(text):
    return len(text) + sum(1 for char in text if ord(char) > 0xFFFF)


def from_utf16(text, position):
    """Indice Python da posicao de um cursor do Qt (unidades UTF-16) no mesmo texto."""
    return len(text.encode("utf-16-le", "surrogatepass")[:position * 2].decode("utf-16-le", "ignore"))


def next_index(matches, position, backward=False):
    """Indice do proximo achado a partir da posicao do cursor (ou do anterior); volta ao
    comeco (ou ao fim) quando passa do ultimo. None sem achados."""
    if not matches:
        return None
    if backward:
        before = [index for index, (_start, end) in enumerate(matches) if end <= position]
        return before[-1] if before else len(matches) - 1
    for index, (start, _end) in enumerate(matches):
        if start >= position:
            return index
    return 0


def match_label(index, total):
    """"3 de 12" com um achado selecionado; senao a contagem ("Nenhum resultado")."""
    if not total:
        return "Nenhum resultado"
    if index is None:
        return plural(total, "resultado", "resultados")
    return f"{number(index + 1)} de {number(total)}"
