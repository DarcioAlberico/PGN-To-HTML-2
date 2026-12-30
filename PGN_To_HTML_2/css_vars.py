# -*- coding: utf-8 -*-
"""Variaveis CSS do livro (--book-*, UI-RF-22): leitura e resolucao, sem dependencias.

Os temas sao escritos sobre variaveis declaradas em :root. Leitores de EPUB nem
sempre entendem var(); resolve() troca cada var(--x) pelo valor final, para o
EPUB receber CSS comum. Tambem serve a amostra de cor dos temas na janela.

So os :root de fora de @media contam (os de dentro valem so naquele meio, como
a impressao). Declaracoes posteriores vencem, como no navegador quando o tema e
o estilo de comentario vem depois do CSS base.
"""
import re

_DECLARATION = re.compile(r"(--[\w-]+)\s*:\s*([^;]+?)\s*(?:;|$)")
_VAR = re.compile(r"var\(\s*(--[\w-]+)\s*(?:,\s*([^()]*(?:\([^()]*\)[^()]*)*))?\)")
_MAX_DEPTH = 10


def _top_level_rules(css_text):
    """(seletor, corpo) das regras fora de qualquer bloco @ (comentarios ignorados)."""
    css_text = re.sub(r"/\*.*?\*/", "", css_text, flags=re.S)
    rules, depth, start, selector_start = [], 0, 0, 0
    for index, char in enumerate(css_text):
        if char == "{":
            if depth == 0:
                selector = css_text[selector_start:index].rpartition(";")[2].strip()  # depois de um @import
                start = index + 1
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                rules.append((selector, css_text[start:index]))
                selector_start = index + 1
    return rules


def root_variables(css_text):
    """{--nome: valor} dos :root de nivel superior; o ultimo vence."""
    variables = {}
    for selector, body in _top_level_rules(css_text):
        if selector == ":root":
            variables.update(_DECLARATION.findall(body))
    return variables


def _substitute(value, variables, depth=0):
    if depth > _MAX_DEPTH:
        return value

    def replace(match):
        name, fallback = match.group(1), match.group(2)
        found = variables.get(name, fallback if fallback is not None else match.group(0))
        return _substitute(found.strip(), variables, depth + 1)

    return _VAR.sub(replace, value)


def resolve(css_text):
    """CSS com cada var(--x) trocado pelo valor final de --x (ou pelo valor reserva)."""
    variables = root_variables(css_text)
    return _VAR.sub(lambda match: _substitute(match.group(0), variables), css_text)
