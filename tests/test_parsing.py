# -*- coding: utf-8 -*-
"""Parser em passada unica (pgn_parsing.py, F3.2).

A referencia e o GameBuilder do python-chess. Para qualquer partida, o
modelo de dominio tem de descrever a mesma arvore: lances, numeracao, NAGs,
comentarios (antes e depois) e variantes. Tambem conferimos a FEN dos
diagramas e exercicios e o aviso de texto fora de partida.
"""
import dataclasses
import glob
import logging
import os
import unittest

import chess
import chess.pgn
from hypothesis import given

import PGN_para_Livro_PERFEITO8 as app
import pgn_parsing
from domain import InvalidGame, ParsedGame
from test_propriedades import PROPERTY_SETTINGS, games

CORPUS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corpus")


def tree_from_chess(game):
    """Arvore do python-chess no mesmo formato de tree_from_domain."""

    def line(node):
        items = []
        while node is not None:
            parent_board = node.parent.board()
            alternatives = node.parent.variations[1:] if node.parent.variations[0] is node else []
            items.append((
                parent_board.san(node.move),
                parent_board.fullmove_number,
                parent_board.turn == chess.WHITE,
                tuple(sorted(node.nags)),
                pgn_parsing.clean_control_markers(node.starting_comment),
                node.comment,
                tuple(line(alt) for alt in alternatives),
            ))
            node = node.variations[0] if node.variations else None
        return tuple(items)

    return (pgn_parsing.clean_control_markers(game.comment), line(game.variations[0]) if game.variations else ())


def tree_from_domain(parsed):
    def line(moves):
        return tuple(
            (m.san, m.move_number, m.white, m.nags, m.starting_comment, m.raw_comment,
             tuple(line(v) for v in m.variations))
            for m in moves
        )

    return (parsed.intro_comment, line(parsed.moves))


def read_reference(text):
    logging.getLogger("chess.pgn").setLevel(logging.CRITICAL)
    return list(app.iter_pgn_games(text))


class ParserMatchesPythonChessTests(unittest.TestCase):
    @PROPERTY_SETTINGS
    @given(games())
    def test_random_games_have_the_same_tree(self, game):
        text = str(game)
        book = pgn_parsing.parse_book(text)
        self.assertEqual(len(book.entries), 1)
        self.assertEqual(tree_from_domain(book.entries[0].game), tree_from_chess(read_reference(text)[0]))

    def test_corpus_has_the_same_games_trees_and_errors(self):
        for path in sorted(glob.glob(os.path.join(CORPUS, "*.pgn"))):
            text, _ = app.read_pgn_file(path)
            with self.subTest(arquivo=os.path.basename(path)):
                reference = read_reference(text)
                book = pgn_parsing.parse_book(text)
                self.assertEqual([e.index for e in book.entries], list(range(1, len(reference) + 1)))
                for entry, game in zip(book.entries, reference, strict=False):
                    self.assertEqual(isinstance(entry.game, InvalidGame), bool(game.errors))
                    self.assertEqual(entry.game.headers.tags, tuple(game.headers.items()))
                    if isinstance(entry.game, ParsedGame):
                        self.assertEqual(tree_from_domain(entry.game), tree_from_chess(game))


class SanFallbackTests(unittest.TestCase):
    def test_public_san_fallback_gives_the_same_moves(self):
        from unittest import mock

        for name in ("11_exercicio.pgn", "17_lance_nulo.pgn", "19_opera_comentada.pgn"):
            text, _ = app.read_pgn_file(os.path.join(CORPUS, name))
            fast = pgn_parsing.parse_book(text)
            with mock.patch.object(pgn_parsing, "_SAN_WITHOUT_SUFFIX", None):
                slow = pgn_parsing.parse_book(text)
            with self.subTest(arquivo=name):
                self.assertEqual(slow, fast)

    def test_mate_and_check_suffixes(self):
        moves = pgn_parsing.parse_book("1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0").entries[0].game.moves
        self.assertEqual(moves[-1].san, "Qxf7#")
        checks = pgn_parsing.parse_book("1. e4 f5 2. Qh5+ g6 *").entries[0].game.moves
        self.assertEqual(checks[2].san, "Qh5+")


class ParserDetailsTests(unittest.TestCase):
    def test_diagram_and_exercise_moves_carry_the_position_after_the_move(self):
        text = '[Event "D"]\n\n1. e4 {#diagram} e5 {so texto} 2. Nf3 {#exercise Qual?} Nc6 *'
        moves = pgn_parsing.parse_book(text).entries[0].game.moves
        board = chess.Board()
        expected = []
        for move in moves:
            board.push_san(move.san)
            expected.append(board.fen() if move.wants_diagram or move.exercise_question is not None else None)
        self.assertEqual([m.fen_after for m in moves], expected)
        self.assertEqual([m.exercise_question for m in moves], [None, None, "Qual?", None])

    def test_position_starts_from_the_fen_header(self):
        fen = "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"
        text = f'[SetUp "1"]\n[FEN "{fen}"]\n\n1. Kd2 {{#diagram}} *'
        move = pgn_parsing.parse_book(text).entries[0].game.moves[0]
        board = chess.Board(fen)
        board.push_san("Kd2")
        self.assertEqual(move.fen_after, board.fen())

    def test_diag_command_asks_for_a_diagram(self):
        # Decisao 3 da spec (ADR 0007): [%diag] e sinonimo de #diagram; "flip" e aceito e ignorado.
        text = '[Event "D"]\n\n1. e4 {[%diag] Centro} e5 {[%diag flip]} 2. Nf3 {[%diagram]} Nc6 {Sem marcador} *'
        moves = pgn_parsing.parse_book(text).entries[0].game.moves
        self.assertEqual([(m.comment, m.wants_diagram) for m in moves],
                         [("Centro", True), ("", True), ("", True), ("Sem marcador", False)])

    def test_comment_punctuation_is_kept_when_there_is_no_marker(self):
        moves = pgn_parsing.parse_book('[Event "C"]\n\n1. e4 {Alternativa:} e5 {-- ideia --} *').entries[0].game.moves
        self.assertEqual([m.comment for m in moves], ["Alternativa:", "-- ideia --"])

    def test_punctuation_left_by_a_removed_marker_is_trimmed(self):
        moves = pgn_parsing.parse_book('[Event "C"]\n\n1. e4 {Centro, #diagram} e5 {#exercise Qual?} *').entries[0].game.moves
        self.assertEqual(moves[0].comment, "Centro")
        self.assertEqual(moves[1].exercise_question, "Qual?")

    def test_comment_markers_are_parsed_once(self):
        move = pgn_parsing.parse_book('[Event "C"]\n\n1. e4 { [%clk 0:01:00] #diagram Bom } *').entries[0].game.moves[0]
        self.assertEqual((move.comment, move.wants_diagram), ("Bom", True))
        self.assertIn("[%clk 0:01:00]", move.raw_comment)

    def test_invalid_game_keeps_source_and_errors(self):
        book = pgn_parsing.parse_book('[Event "Bad"]\n\n1. e4 e5 2. Bh6 Nf6 *\n\n[Event "Ok"]\n\n1. d4 *')
        bad, good = (e.game for e in book.entries)
        self.assertIsInstance(bad, InvalidGame)
        self.assertIn("2. Bh6 Nf6", bad.source)
        self.assertTrue(any("Bh6" in error for error in bad.errors))
        self.assertIsInstance(good, ParsedGame)

    def test_text_outside_games_is_reported(self):
        text, _ = app.read_pgn_file(os.path.join(CORPUS, "13_texto_antes.pgn"))
        book = pgn_parsing.parse_book(text)
        self.assertEqual(len(book.entries), 1)
        self.assertEqual(len(book.stray_texts), 1)
        self.assertIn("Texto livre", book.stray_texts[0])

    def test_blank_and_result_only_text_is_not_stray(self):
        self.assertEqual(pgn_parsing.parse_book("\n\n   \n").stray_texts, ())
        self.assertEqual(pgn_parsing.parse_book("*\n\n[Event \"x\"]\n\n1. e4 *").stray_texts, ())

    def test_model_is_immutable(self):
        game = pgn_parsing.parse_book('[Event "I"]\n\n1. e4 *').entries[0].game
        with self.assertRaises(dataclasses.FrozenInstanceError):
            game.moves[0].san = "d4"

    def test_headers_answer_like_a_mapping(self):
        game = pgn_parsing.parse_book('[White "Ana"]\n\n1. e4 *').entries[0].game
        self.assertEqual(game.headers.get("White"), "Ana")
        self.assertEqual(game.headers.get("Annotator", "-"), "-")


if __name__ == "__main__":
    unittest.main()
