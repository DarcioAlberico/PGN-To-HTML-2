# -*- coding: utf-8 -*-
"""Texto das partidas de um livro HTML: lances, comentarios, NAGs, exercicios (G5, 5.1).

Invariante do G5 (R5-06): a marcacao do livro muda (folha de rosto, titulos,
variaveis de tema, descricao dos diagramas), mas o texto de dentro de cada
partida nao. game_text extrai so esse texto, por partida, para comparar com o
registro tests/golden/<caso>.partidas.txt, que nunca e regenerado junto com a
marcacao.
"""
from html.parser import HTMLParser

TEXT_CLASSES = {"mainline", "variant", "comment", "exercise-question", "exercise-solution", "pgn-source"}
VOID_TAGS = {"br", "img", "hr", "meta", "link", "input"}


class _GameTextParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines = []
        self.section = "-"
        self.stack = []
        self.capture = None  # (profundidade, classe, pedacos)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "section" and attrs.get("id"):
            self.section = attrs["id"]
        if tag in VOID_TAGS:
            return
        self.stack.append(tag)
        classes = set((attrs.get("class") or "").split())
        if self.capture is None and classes & TEXT_CLASSES:
            self.capture = (len(self.stack), sorted(classes & TEXT_CLASSES)[0], [])

    def handle_endtag(self, tag):
        if tag in VOID_TAGS or not self.stack:
            return
        if self.capture is not None and len(self.stack) == self.capture[0]:
            depth, kind, parts = self.capture
            self.lines.append(f"{self.section} | {kind} | {' '.join(''.join(parts).split())}")
            self.capture = None
        self.stack.pop()

    def handle_data(self, data):
        if self.capture is not None:
            self.capture[2].append(data)


def game_text(html_text):
    """Linhas "partida | tipo | texto", na ordem do livro."""
    parser = _GameTextParser()
    parser.feed(html_text)
    parser.close()
    return "\n".join(parser.lines) + "\n"
