# -*- coding: utf-8 -*-
"""F2.0: testes de conteudo para os mutantes que sobreviviam (docs/engenharia/03-roadmap.md).

Cada teste verifica algo que o leitor ou o usuario da API veria. Se o mutante
sobrevivesse, o livro mudaria e a suite nao perceberia.
"""
import os
import re
import tempfile
import unittest

import chess
import chess.pgn

import PGN_para_Livro_PERFEITO8 as app
from figurines import figurine_html, strip_figurine_tags
from models import MoveAnalysis
from conftest import SCRATCH_DIR


def visible(html_text):
    import html as html_module

    text = re.sub(r"<[^>]+>", " ", strip_figurine_tags(html_text))
    return re.sub(r"\s+", " ", html_module.unescape(text)).strip()


FEN_A = "8/8/8/8/8/8/8/K6k w - - 0 1"


class HeaderTests(unittest.TestCase):
    def test_only_white_known_has_no_dangling_dash(self):
        block = app.convert_pgn('[White "Ana"]\n\n1. e4 *', output_dir=SCRATCH_DIR).blocks[0]
        self.assertIn("(1) Ana", visible(block))
        self.assertNotIn("Ana –", visible(block))

    def test_both_players_are_joined_by_dash(self):
        block = app.convert_pgn('[White "Ana"]\n[Black "Bia"]\n\n1. e4 *', output_dir=SCRATCH_DIR).blocks[0]
        self.assertIn("(1) Ana – Bia", visible(block))


class DiagramTests(unittest.TestCase):
    def test_each_diagram_of_a_game_has_its_own_image(self):
        pgn = f'[Event "D"]\n[SetUp "1"]\n[FEN "{FEN_A}"]\n\n1. Ka2 {{#diagram}} Kg2 *'
        with tempfile.TemporaryDirectory() as directory:
            result = app.convert_pgn(pgn, output_dir=directory)
            sources = re.findall(r'<img[^>]+src="([^"]+)"', result.blocks[0])
            self.assertEqual(len(sources), 2)
            self.assertEqual(len(set(sources)), 2)
            contents = {open(os.path.join(directory, src), encoding="utf-8").read() for src in sources}
            self.assertEqual(len(contents), 2)

    def test_setup_without_fen_draws_no_diagram_and_no_warning(self):
        result = app.convert_pgn('[Event "D"]\n[SetUp "1"]\n\n1. e4 *', output_dir=SCRATCH_DIR)
        self.assertNotIn("<img", result.blocks[0])
        self.assertNotIn("diagram", result.blocks[0])
        self.assertEqual(result.warnings, [])


class ExerciseTests(unittest.TestCase):
    def test_exercises_are_numbered_in_order(self):
        pgn = '[Event "E"]\n\n1. e4 {#exercise Primeiro?} e5 {#exercise Segundo?} 2. Nf3 *'
        result = app.convert_pgn(pgn, exercise_mode="exercises", output_dir=SCRATCH_DIR)
        text = " ".join(visible(block) for block in result.blocks)
        self.assertLess(text.index("Exercício 1"), text.index("Primeiro?"))
        self.assertLess(text.index("Exercício 2"), text.index("Segundo?"))
        self.assertEqual([item.exercise_index for item in result.exercises], [1, 2])


class EngineBadgeTests(unittest.TestCase):
    def _block(self, **analysis):
        game = app.parse_book("1. e4 e5 *").entries[0].game
        renderer = app.GameRenderer(
            move_analyses=[MoveAnalysis(game_index=1, ply=1, san="e4", fen="", **analysis)]
        )
        return renderer.render(game, 1).html

    def test_badge_sits_on_the_analysed_move(self):
        text = visible(self._block(score_cp=34))
        self.assertIn("1. e4 +0.34 e5", text)

    def test_badge_prefers_score_over_best_move(self):
        text = visible(self._block(score_cp=34, best_move="Nf3"))
        self.assertIn("1. e4 +0.34 e5", text)

    def test_badge_with_only_best_move_shows_it(self):
        text = visible(self._block(best_move="Nf3"))
        self.assertIn("1. e4 Nf3 e5", text)

    def test_no_badge_without_score_or_best_move(self):
        block = self._block()
        self.assertNotIn("engine-eval", block)


class ConvertOptionsTests(unittest.TestCase):
    PGN = '[Event "A"]\n\n1. e4 *\n\n[Event "B"]\n\n1. d4 *'

    def test_progress_counts_from_one_to_total(self):
        messages = []
        app.convert_pgn(self.PGN, progress_callback=messages.append, output_dir=SCRATCH_DIR)
        self.assertEqual(messages, ["Processando partida 1/2...", "Processando partida 2/2..."])

    def test_engine_path_alone_does_not_start_analysis(self):
        calls = []
        result = app.convert_pgn(
            self.PGN,
            engine_path="stockfish.exe",
            include_engine_analysis=False,
            engine_factory=lambda path: calls.append(path), output_dir=SCRATCH_DIR
        )
        self.assertEqual(calls, [])
        self.assertEqual(result.analyses, [])


class FilterTests(unittest.TestCase):
    def test_player_filter_keeps_only_matching_games(self):
        pgn = '[White "Ana"]\n[Black "Bia"]\n\n1. e4 *\n\n[White "Caio"]\n[Black "Duda"]\n\n1. d4 *'
        summaries = app.scan_pgn_headers(pgn)
        self.assertEqual([s.index for s in app.filter_game_summaries(summaries, player="caio")], [2])


class CursorFenTests(unittest.TestCase):
    def test_cursor_after_comment_counts_moves_of_previous_paragraphs(self):
        pgn = '[Event "C"]\n\n1. e4 {centro} 1... e5 2. Nf3 *'
        html_text = app.convert_pgn(pgn, output_dir=SCRATCH_DIR).blocks[0]
        fen = app.infer_fen_from_html_cursor(pgn, html_text, html_text.index(figurine_html("Nf3")) + len(figurine_html("Nf3")))
        board = chess.Board()
        for san in ("e4", "e5", "Nf3"):
            board.push_san(san)
        self.assertEqual(fen, board.fen())

    def test_cursor_in_second_game_uses_second_game(self):
        pgn = '[Event "A"]\n\n1. e4 *\n\n[Event "B"]\n\n1. d4 d5 *'
        result = app.convert_pgn(pgn, output_dir=SCRATCH_DIR)
        html_text = "\n".join(result.blocks)
        fen = app.infer_fen_from_html_cursor(pgn, html_text, html_text.index("d5") + 2)
        board = chess.Board()
        board.push_san("d4")
        board.push_san("d5")
        self.assertEqual(fen, board.fen())


if __name__ == "__main__":
    unittest.main()
