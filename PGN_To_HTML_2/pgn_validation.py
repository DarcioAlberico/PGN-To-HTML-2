# -*- coding: utf-8 -*-
import io
import logging

import chess.pgn

try:
    from .models import PgnValidationIssue
except ImportError:
    from models import PgnValidationIssue


IMPORTANT_HEADERS = ("White", "Black", "Result")
UNKNOWN_VALUES = {"", "?", "????.??.??", "unknown", "n/a", "na", "none", "null"}


def _is_unknown(value):
    return (value or "").strip().lower() in UNKNOWN_VALUES


def _is_empty_default_game(game):
    if game is None:
        return True
    if game.comment:
        return False
    if list(game.mainline_moves()):
        return False
    return all(
        game.headers.get(key) == value
        for key, value in {
            "Event": "?",
            "Site": "?",
            "Date": "????.??.??",
            "Round": "?",
            "White": "?",
            "Black": "?",
            "Result": "*",
        }.items()
    )


def _game_context(game):
    white = game.headers.get("White", "?")
    black = game.headers.get("Black", "?")
    event = game.headers.get("Event", "?")
    return f"{white} - {black} | {event}"


def _set_line(issues, line):
    """Linha em que a partida comeca, para o painel Problemas (Interface Grafica 3.1)."""
    for issue in issues:
        issue.line = line


def _is_leading_text(game, starts_with_tag):
    """Texto antes da primeira tag: o python-chess o le como uma partida vazia, que nao conta."""
    return not starts_with_tag and _is_empty_default_game(game)


def _read_quietly(pgn_io):
    """Proxima partida, sem o log do python-chess (os erros vem em game.errors)."""
    pgn_logger = logging.getLogger("chess.pgn")
    was_disabled = pgn_logger.disabled
    pgn_logger.disabled = True
    try:
        return chess.pgn.read_game(pgn_io)
    finally:
        pgn_logger.disabled = was_disabled


def _game_issues(game, game_index):
    """Erros de leitura, tags importantes ausentes e partida sem lances."""
    context = _game_context(game)

    def issue(severity, message):
        return PgnValidationIssue(game_index=game_index, severity=severity, message=message, context=context)

    issues = [issue("error", str(error)) for error in getattr(game, "errors", None) or []]
    issues += [issue("warning", f"Tag obrigatoria ou recomendada ausente: {name}.")
               for name in IMPORTANT_HEADERS if _is_unknown(game.headers.get(name, ""))]
    if not list(game.mainline_moves()):
        issues.append(issue("warning", "A partida não contém lances na linha principal."))
    return issues


def validate_pgn(pgn_text):
    text = (pgn_text or "").lstrip("\ufeff")
    if not text.strip():
        return [PgnValidationIssue(game_index=0, severity="error", message="O texto PGN esta vazio.")]

    issues = []
    pgn_io = io.StringIO(text)
    game_index = 0
    starts_with_tag = text.lstrip().startswith("[")
    while True:
        start = pgn_io.tell()
        try:
            game = _read_quietly(pgn_io)
        except Exception as exc:
            issues.append(PgnValidationIssue(game_index=game_index + 1, severity="error",
                                             message=f"Falha ao ler PGN: {exc}"))
            break
        if game is None:
            break
        if game_index == 0 and _is_leading_text(game, starts_with_tag):
            continue
        game_index += 1
        raw = text[start:pgn_io.tell()]
        game_issues = _game_issues(game, game_index)
        _set_line(game_issues, text.count("\n", 0, start + len(raw) - len(raw.lstrip())) + 1)
        issues += game_issues

    if game_index == 0:
        issues.append(PgnValidationIssue(game_index=0, severity="error",
                                         message="Nenhuma partida PGN válida foi encontrada."))
    return issues


def format_validation_report(issues, max_items=20):
    if not issues:
        return "PGN validado sem problemas encontrados."

    lines = []
    for issue in issues[:max_items]:
        prefix = "Erro" if issue.severity == "error" else "Aviso"
        game_label = f"partida {issue.game_index}" if issue.game_index else "arquivo"
        context = f" ({issue.context})" if issue.context else ""
        lines.append(f"{prefix} na {game_label}{context}: {issue.message}")

    remaining = len(issues) - len(lines)
    if remaining > 0:
        lines.append(f"... mais {remaining} problema(s).")

    return "\n".join(lines)
