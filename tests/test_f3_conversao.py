# -*- coding: utf-8 -*-
"""convert_pgn depois de F3: cancelamento da analise e modo de compatibilidade.

Sao caminhos raros (engine cancelada, erro ao desenhar uma partida) que o
corpus nao exercita. Os testes conferem o que o usuario recebe: avisos e
blocos.
"""
import threading
import unittest
from unittest import mock

import chess
import chess.engine

import PGN_para_Livro_PERFEITO8 as app
from conftest import SCRATCH_DIR

TWO_GAMES = '[Event "A"]\n\n1. e4 e5 *\n\n[Event "B"]\n\n1. d4 d5 *'


class AnalysisCancellationTests(unittest.TestCase):
    def test_cancel_during_analysis_stops_with_a_single_warning(self):
        cancel = threading.Event()

        class Engine:
            def analyse(self, board, limit):
                cancel.set()
                return {"score": chess.engine.PovScore(chess.engine.Cp(0), chess.WHITE), "pv": []}

            def quit(self):
                pass

        result = app.convert_pgn(
            TWO_GAMES,
            engine_path="sf",
            include_engine_analysis=True,
            engine_factory=lambda _path: Engine(),
            cancel_event=cancel, output_dir=SCRATCH_DIR
        )
        self.assertEqual(result.warnings, ["Análise Stockfish cancelada pelo usuário."])
        self.assertEqual(result.blocks, [])


class CompatibilityFallbackTests(unittest.TestCase):
    def test_internal_error_falls_back_and_warns(self):
        with mock.patch.object(app.GameRenderer, "render", side_effect=RuntimeError("quebrou")):
            result = app.convert_pgn(TWO_GAMES, output_dir=SCRATCH_DIR)
        self.assertEqual(len(result.blocks), 2)
        self.assertIn("erro interno durante o processamento estrito", result.blocks[0])
        self.assertIn("e4", result.blocks[0])
        self.assertIn("Partida 1: erro interno no modo estrito (quebrou).", result.warnings)

    def test_parse_failure_falls_back_without_internal_warning(self):
        with mock.patch.object(app.GameRenderer, "render", side_effect=ValueError("lance estranho")):
            result = app.convert_pgn(TWO_GAMES, output_dir=SCRATCH_DIR)
        self.assertIn("lances ilegais ou não padrão", result.blocks[0])
        self.assertEqual(result.warnings, [])

    def test_compatibility_block_keeps_the_original_text_and_the_contents_entry(self):
        pgn = '[Event "C"]\n[White "Ana"]\n\n1. Kd2 {centralizar <b>} (1. Kf2 Kf4) 1... Kd4 *'
        with mock.patch.object(app.GameRenderer, "render", side_effect=RuntimeError("quebrou")):
            result = app.convert_pgn('[FEN "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"]\n' + pgn, output_dir=SCRATCH_DIR)
        self.assertIn("1. Kd2 {centralizar &lt;b&gt;} (1. Kf2 Kf4) 1... Kd4 *", result.blocks[0])
        self.assertEqual([summary.title for summary in result.summaries], ["Ana"])
        self.assertIn('id="game-1"', result.blocks[0])


if __name__ == "__main__":
    unittest.main()
