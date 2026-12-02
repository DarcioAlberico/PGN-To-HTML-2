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


TEN_THOUSAND = '[Event "E{n}"]\n[White "A"]\n[Black "B"]\n\n1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 {{Ruy Lopez}} 4. Ba4 Nf6 5. O-O Be7 1-0\n\n'
EDITOR_LIMIT_SECONDS = 0.6  # M25: era 1,5 s com o realce de sintaxe em 10 mil partidas


@unittest.skipUnless(os.environ.get("PGN_TESTES_LENTOS"), "defina PGN_TESTES_LENTOS=1 para rodar")
class WindowLoadPerformanceTests(unittest.TestCase):
    def test_ten_thousand_games_reach_the_editor_quickly(self):
        from unittest import mock

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        import pgn_qt_window

        result = app.convert_pgn("".join(TEN_THOUSAND.format(n=i) for i in range(10000)), output_dir=SCRATCH_DIR)
        html = app.gerar_html_final(result.blocks, summaries=result.summaries)
        with mock.patch.object(pgn_qt_window.App, "save_user_settings"):
            window = pgn_qt_window.App(app)
        try:
            started = time.perf_counter()
            window.set_html_text(html)
            elapsed = time.perf_counter() - started
        finally:
            window.close_session()
        line = f"{datetime.datetime.now():%Y-%m-%d %H:%M} set_html_text 10000 partidas ({len(html) / 1e6:.1f} MB): {elapsed:.2f} s"
        print("\n" + line)
        with open(LOG_PATH, "a", encoding="utf-8") as file_obj:
            file_obj.write(line + "\n")
        self.assertLess(elapsed, EDITOR_LIMIT_SECONDS)
