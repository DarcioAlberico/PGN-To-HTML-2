# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import Callable, Iterable

import chess
import chess.engine

try:
    from .models import MoveAnalysis
except ImportError:
    from models import MoveAnalysis


class AnalysisCancelled(Exception):
    pass


def _score_to_fields(score):
    if score is None:
        return None, None

    mate = score.mate()
    if mate is not None:
        return None, mate
    return score.score(mate_score=100000), None


def analyze_game(
    game,
    engine_path,
    depth=12,
    game_index=1,
    engine_factory: Callable[[str], object] | None = None,
    progress_callback: Callable[[str], None] | None = None,
    cancel_callback: Callable[[], bool] | None = None,
) -> list[MoveAnalysis]:
    if not engine_path:
        return []

    depth = max(1, int(depth or 12))
    factory = engine_factory or chess.engine.SimpleEngine.popen_uci
    engine = factory(engine_path)
    analyses = []
    board = game.board()
    moves = list(game.mainline_moves())
    total = len(moves)

    try:
        for number, move in enumerate(moves, start=1):
            _stop_if_cancelled(cancel_callback)
            san = board.san(move)
            board.push(move)
            if progress_callback:
                progress_callback(f"Analisando partida {game_index}, lance {number}/{total}...")

            info = engine.analyse(board, chess.engine.Limit(depth=depth))
            _stop_if_cancelled(cancel_callback)
            score_cp, mate = _score_to_fields(_white_score(info))
            analyses.append(
                MoveAnalysis(
                    game_index=game_index,
                    ply=board.ply(),  # o mesmo de MoveItem.ply: conta da FEN inicial, nao de 1
                    san=san,
                    fen=board.fen(),
                    score_cp=score_cp,
                    mate=mate,
                    best_move=_best_move_san(board, info),
                )
            )
    finally:
        _quit(engine)

    return analyses


def _stop_if_cancelled(cancel_callback):
    if cancel_callback and cancel_callback():
        raise AnalysisCancelled("Análise cancelada pelo usuário.")


def _white_score(info):
    """Avaliacao do ponto de vista das brancas, ou None sem avaliacao."""
    pov_score = info.get("score")
    return pov_score.pov(chess.WHITE) if pov_score is not None else None


def _best_move_san(board, info):
    """Primeiro lance da variante principal do motor em SAN; o texto UCI se o SAN falhar."""
    pv = info.get("pv") or []
    if not pv:
        return ""
    try:
        return board.san(pv[0])
    except Exception:
        return str(pv[0])


def _quit(engine):
    quit_method = getattr(engine, "quit", None)
    if quit_method:
        quit_method()


def analyses_by_ply(analyses: Iterable[MoveAnalysis] | None):
    return {analysis.ply: analysis for analysis in analyses or []}
