# -*- coding: utf-8 -*-
"""Diagramas automaticos: os momentos decisivos de cada partida, pelo que o PGN ja diz.

Sem motor: contam os simbolos do anotador (!!, ??, ...), o tamanho do comentario, as variantes e o salto
da avaliacao gravada ([%eval]). Quem quer escolher usa content.notes; isto e para o livro que nao tem
diagrama nenhum, que e o caso da maioria dos PGNs.
"""
import re

try:
    from . import pgn_edit, pgn_parsing
except ImportError:
    import pgn_edit
    import pgn_parsing

GAP = 8  # meios-lances entre dois diagramas
OPENING = 16  # antes disto a posicao ainda e de livro de aberturas
MIN_SCORE = 2.0
LATE = 40  # meio-lance em que o bonus de meio-jogo chega a 1 ponto
SHORT_GAME = 20  # sem anotacao e menor que isto: nenhum diagrama
_NAG_SCORE = {1: 3, 2: 3, 3: 5, 4: 5, 5: 2.5, 6: 1.5}
_GOOD_MOVES = {1, 3, 5}  # !, !!, !?: o diagrama vem antes, para o leitor procurar o lance
_EVAL = re.compile(r"\[%\s*eval\s+(#?)([-+]?\d+(?:\.\d+)?)")


def _evaluation(move, previous):
    match = _EVAL.search(move.raw_comment)
    if not match:
        return previous
    value = float(match.group(2))
    return max(-10.0, min(10.0, value * 100 if match.group(1) else value))


def _scores(moves):
    """[(pontos, meio-lance em que o diagrama entra)]; o meio-lance k e a posicao depois de k lances."""
    found, evaluation = [], 0.0
    for ply, move in enumerate(moves, 1):
        before, evaluation = evaluation, _evaluation(move, evaluation)
        score = max((_NAG_SCORE.get(nag, 0) for nag in move.nags), default=0)
        score += min(len(move.comment) / 100, 2.5) + 0.8 * min(len(move.variations), 3)
        swing = abs(evaluation - before)
        score += min(swing, 4) if swing >= 1.5 else 0
        found.append((score, ply - 1 if _GOOD_MOVES & set(move.nags) else ply))
    return found


def choose(game, count):
    """Meios-lances (a partir de 1) que ganham diagrama, contando os que a partida ja tem."""
    placed = [ply for ply, move in enumerate(game.moves, 1) if move.wants_diagram]
    from_position = bool(game.headers.get("FEN"))  # o livro ja desenha a posicao inicial
    missing = count - len(placed)
    first = GAP if from_position else OPENING
    taken, chosen = [*placed, *([0] if from_position else [])], []
    for score, ply in sorted(_scores(game.moves), key=lambda item: (-item[0] - min(item[1] / LATE, 1), -item[1])):
        if len(chosen) >= missing:
            break
        if score >= MIN_SCORE and ply >= first and all(abs(ply - other) >= GAP for other in taken):
            taken.append(ply)
            chosen.append(ply)
    if not chosen and not placed and missing > 0 and len(game.moves) >= SHORT_GAME:
        chosen = [len(game.moves)]  # sem anotacao que oriente: a posicao final
    return sorted(chosen)


def add(text, count, selected=None):
    """O PGN com ate `count` diagramas por partida (so nas de `selected`, se dado)."""
    notes = []
    for entry in pgn_parsing.parse_book(text).entries:
        if isinstance(entry.game, pgn_parsing.InvalidGame) or (selected is not None and entry.index not in selected):
            continue
        for ply in choose(entry.game, count):
            move = entry.game.moves[ply - 1]
            notes.append({"game": entry.index, "move": f"{move.move_number}{'' if move.white else '...'}", "diagram": True})
    return pgn_edit.annotate(text, notes, skip_unreadable=True)
