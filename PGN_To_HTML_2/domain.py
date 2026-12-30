# -*- coding: utf-8 -*-
"""Modelo de domínio do livro de xadrez.

Glossário (docs/engenharia/02-spec.md, seção 2):

- Partida válida (ParsedGame): cabeçalho, comentário inicial e linha principal.
- Partida inválida (InvalidGame): texto original e os erros do parser.
- Linha (Line): sequência de lances, que pode ser a principal ou uma variante.
- Lance (MoveItem): SAN, numeração, NAGs, comentários e as variantes que
  SUBSTITUEM este lance (alternativas a ele, impressas depois dele).

O modelo é imutável e não depende do python-chess. O parser (pgn_parsing.py)
interpreta os marcadores dos comentários uma única vez, na entrada. O
renderizador só lê os campos prontos.
"""
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class GameHeaders:
    """Tags PGN na ordem em que o parser as entregou."""

    tags: Tuple[Tuple[str, str], ...] = ()

    def get(self, name, default=None):
        for tag, value in self.tags:
            if tag == name:
                return value
        return default


@dataclass(frozen=True)
class MoveItem:
    san: str
    move_number: int
    white: bool
    # board.ply() + 1 antes do lance: chave da análise de engine por lance.
    ply: int
    nags: Tuple[int, ...] = ()
    # Comentário que vem antes do lance (início de variante), já sem marcadores.
    starting_comment: str = ""
    # Comentário depois do lance: texto cru (para quem precisar dos comandos
    # [%...]) e texto visível, já sem marcadores.
    raw_comment: str = ""
    comment: str = ""
    wants_diagram: bool = False
    # [%diag flip]: este diagrama sai com as pretas embaixo (ADR 0007, revista).
    diagram_flipped: bool = False
    exercise_question: Optional[str] = None
    # Posição depois do lance. Só é preenchida na linha principal, quando o
    # comentário pede diagrama ou exercício.
    fen_after: Optional[str] = None
    # Alternativas a este lance, cada uma é uma Line.
    variations: Tuple[Tuple["MoveItem", ...], ...] = ()


    @property
    def is_null(self):
        """Lance nulo (--): quem anota passa a vez para mostrar uma ameaca ou so para pendurar texto."""
        return self.san == "--"


Line = Tuple[MoveItem, ...]


@dataclass(frozen=True)
class ParsedGame:
    headers: GameHeaders
    intro_comment: str = ""
    moves: Line = ()
    # Marcadores no comentário antes do primeiro lance: valem para a posição inicial.
    initial_fen: str = ""
    wants_initial_diagram: bool = False
    initial_diagram_flipped: bool = False
    initial_exercise_question: Optional[str] = None
    # Marcadores onde o livro não desenha posição (dentro de variante): o usuário é avisado.
    ignored_markers: int = 0


@dataclass(frozen=True)
class InvalidGame:
    headers: GameHeaders
    source: str
    errors: Tuple[str, ...]


@dataclass(frozen=True)
class BookEntry:
    """Uma partida do texto, com sua posição (1, 2, ...) e o texto original."""

    index: int
    game: object  # ParsedGame | InvalidGame
    source: str
    line: int = 1  # linha do texto em que a partida comeca (painel Problemas, Interface Grafica 3.1)


@dataclass(frozen=True)
class Book:
    entries: Tuple[BookEntry, ...]
    # Texto fora de qualquer partida, que o parser ignorou (avisar o usuário).
    stray_texts: Tuple[str, ...] = ()
