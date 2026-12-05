# -*- coding: utf-8 -*-
"""Titulo e autor do livro sugeridos ao abrir um PGN.

Puro, sem Qt. O nome do arquivo e o que o usuario escolheu para a colecao:
"Morphy - Partidas Escolhidas.pgn" sugere autor Morphy e titulo "Partidas
Escolhidas"; sem traco com espacos, so o titulo. Sem autor no nome, o
[Annotator] comum a todas as partidas (quem comentou) vira o autor.

A janela so troca o que o usuario nao digitou (apply, is_auto_title). O que ele digitou
vale para o arquivo que estava aberto: abrir outro PGN e comecar outro livro
(belongs_to_other_file).
"""
import os
import re

_DASH = re.compile(r"\s+[-–—]\s+|^\s*[-–—]\s+|\s+[-–—]\s*$")  # traco com espaco: "Caro-Kann" nao separa
_SPACES = re.compile(r"\s+")
_ANNOTATOR = re.compile(r'^\[Annotator\s+"([^"]*)"\]', re.MULTILINE)
_EVENT = re.compile(r"^\[Event\s", re.MULTILINE)
_UNKNOWN = {"", "?", "-", "unknown", "n/a", "na", "none"}


def _clean(text):
    text = _SPACES.sub(" ", text).strip()
    if not any(char.isalnum() for char in text):
        return None
    return text[0].upper() + text[1:]


def from_filename(path):
    """(titulo, autor) pelo nome do arquivo; None no que nao der para sugerir."""
    name = os.path.splitext(os.path.basename(path.replace("\\", "/")))[0].replace("_", " ")
    parts = [_clean(part) for part in _DASH.split(name, maxsplit=1)]
    if len(parts) == 2 and parts[0] and parts[1]:
        return parts[1], parts[0]
    title = next((part for part in parts if part), None)
    return title, None


def common_annotator(pgn_text):
    """O [Annotator] de todas as partidas, se for um so e conhecido; senao None."""
    found = [value.strip() for value in _ANNOTATOR.findall(pgn_text or "")]
    games = max(1, len(_EVENT.findall(pgn_text or "")))
    if len(found) != games or len(set(found)) != 1 or found[0].lower() in _UNKNOWN:
        return None
    return found[0]


def suggest(path, pgn_text):
    """(titulo, autor): o nome do arquivo primeiro; sem autor no nome, o anotador comum."""
    title, author = from_filename(path)
    return title, author or common_annotator(pgn_text)


def is_auto_title(text, default_title):
    """Titulo que o programa pode trocar: vazio ou o padrao."""
    return text.strip() in ("", default_title)


def belongs_to_other_file(source, path):
    """Titulo e autor digitados para `source` descrevem outro livro quando se abre `path`.
    Digitados sem arquivo aberto (source vazio) valem para o proximo que abrir."""
    if not source:
        return False
    return os.path.normcase(os.path.abspath(source)) != os.path.normcase(os.path.abspath(path))


def apply(suggestion, title_auto, author_auto):
    """(novo titulo, novo autor) para os campos; None = nao mexer. Campo automatico sem autor
    novo fica vazio: o autor sugerido pelo arquivo anterior nao vale para este."""
    title, author = suggestion
    new_title = title if title_auto and title else None
    new_author = (author or "") if author_auto else None
    return new_title, new_author


def status_note(title_set, author_set, author_from_name):
    """Frase da barra de status sobre o que foi sugerido ("" se nada mudou)."""
    author_source = "nome do arquivo" if author_from_name else "anotador das partidas"
    if title_set and author_set:
        if author_from_name:
            return "Título e autor sugeridos pelo nome do arquivo."
        return f"Título sugerido pelo nome do arquivo; autor, pelo {author_source}."
    if title_set:
        return "Título sugerido pelo nome do arquivo."
    if author_set:
        return f"Autor sugerido pelo {author_source}."
    return ""
