# -*- coding: utf-8 -*-
"""Desempenho da conversao (F2.4).

Lento: so roda com PGN_TESTES_LENTOS=1. Registra o tempo em
.metrics/desempenho.log. A meta de RNF-01 (300 partidas em ate 1,5 s) e
cobrada em F3. Por enquanto o teste so falha numa regressao grosseira.

    PowerShell:  $env:PGN_TESTES_LENTOS=1; python -m pytest -q -s tests/test_desempenho.py
"""
import datetime
import os
import random
import time
import unittest

import chess
import chess.pgn

import PGN_para_Livro_PERFEITO8 as app
from conftest import SCRATCH_DIR

GAMES = 300
PLIES = 120
SEED = 1
REGRESSION_LIMIT_SECONDS = 60.0
LOG_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".metrics", "desempenho.log")


def synthetic_pgn(games=GAMES, plies=PLIES, seed=SEED):
    rng = random.Random(seed)
    texts = []
    for _ in range(games):
        board = chess.Board()
        game = chess.pgn.Game()
        node = game
        for _ in range(plies):
            moves = list(board.legal_moves)
            if not moves:
                break
            move = rng.choice(moves)
            node = node.add_variation(move)
            board.push(move)
        texts.append(str(game))
    return "\n\n".join(texts)


@unittest.skipUnless(os.environ.get("PGN_TESTES_LENTOS"), "defina PGN_TESTES_LENTOS=1 para rodar")
class ConversionPerformanceTests(unittest.TestCase):
    def test_convert_300_games(self):
        pgn = synthetic_pgn()
        started = time.perf_counter()
        result = app.convert_pgn(pgn, output_dir=SCRATCH_DIR)
        elapsed = time.perf_counter() - started

        line = f"{datetime.datetime.now():%Y-%m-%d %H:%M} convert_pgn {GAMES}x{PLIES} semente {SEED}: {elapsed:.2f} s"
        print("\n" + line)
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as file_obj:
            file_obj.write(line + "\n")

        self.assertEqual(len(result.blocks), GAMES)
        self.assertLess(elapsed, REGRESSION_LIMIT_SECONDS)


if __name__ == "__main__":
    unittest.main()
