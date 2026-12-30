# -*- coding: utf-8 -*-
"""Solucoes dos exercicios no fim do livro impresso (PDF e impressao do HTML).

Na tela a solucao abre com um clique (<details>). No papel nao ha clique: ela saia fechada e o leitor
nunca a via. Impresso, o exercicio diz o numero da solucao, e a lista vai no fim, como nos livros de
xadrez. Puro: trabalha sobre os blocos HTML de page._exercise_html.
"""
import re

SECTION_ID = "solucoes"
TITLE = "Soluções dos exercícios"
NOT_GIVEN = "Solução não informada."

SOLUTIONS_CSS = """@media screen { .print-only { display: none; } }
@media print { .exercise-solution { display: none; } }
.exercise .solution-ref { font-style: italic; }
.exercise .solution-ref a { color: inherit; }
"""

_EXERCISE = re.compile(
    r'(<section class="exercise" id="(?P<anchor>exercise-\d+-\d+)">(?:(?!</section>).)*?'
    r'<details class="exercise-solution"><summary>Solução</summary><p>(?P<solution>.*?)</p></details>)(?=</section>)',
    re.DOTALL)


def number_solutions(blocks):
    """(blocos com o numero da solucao em cada exercicio, HTML da lista); lista "" sem exercicios."""
    items = []

    def add_reference(match):
        if match["solution"] == NOT_GIVEN:
            return match[0]
        number = len(items) + 1
        items.append(f'<li id="solucao-{number}"><a href="#{match["anchor"]}">{number}</a>. {match["solution"]}</li>')
        return (f'{match[1]}<p class="solution-ref print-only">'
                f'<a href="#solucao-{number}">Solução {number}</a>, no fim do livro.</p>')

    numbered = [_EXERCISE.sub(add_reference, block) for block in blocks]
    if not items:
        return numbered, ""
    # "toc book-index": pagina nova, colunas e cores dos indices, em qualquer tema.
    return numbered, (f'<section class="toc book-index print-only" id="{SECTION_ID}" '
                      f'aria-labelledby="{SECTION_ID}-title"><h2 id="{SECTION_ID}-title">{TITLE}</h2>\n'
                      f'<ul>{"".join(items)}</ul></section>')
