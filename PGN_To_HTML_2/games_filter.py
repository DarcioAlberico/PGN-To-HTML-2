# -*- coding: utf-8 -*-
"""Escolher partidas (Interface Grafica 3.6, UI-RF-13): filtro unico e textos do dialogo.

Puro, sem Qt. Um campo so procura em jogadores, evento, ECO e resultado, sem
diferenciar maiusculas nem acentos; varias palavras precisam aparecer todas.
"""
import unicodedata

try:
    from .ui_messages import plural
except ImportError:
    from ui_messages import plural


def _fold(text):
    """Minusculas e sem acentos ('Fábio' -> 'fabio')."""
    decomposed = unicodedata.normalize("NFD", text or "")
    return "".join(char for char in decomposed if unicodedata.category(char) != "Mn").casefold()


def _haystack(summary):
    return _fold(" ".join((summary.white, summary.black, summary.event, summary.eco, summary.result)))


def filter_games(summaries, query):
    words = _fold(query).split()
    return [summary for summary in summaries if all(word in _haystack(summary) for word in words)]


def selection_summary(visible, total, marked):
    marked_text = plural(marked, "marcada", "marcadas") if marked else "Nenhuma partida marcada"
    return f"Mostrando {visible} de {total} · {marked_text}"


def accept_label(marked):
    return f"Usar {plural(marked, 'partida', 'partidas')}" if marked else "Usar partidas"
