# -*- coding: utf-8 -*-
"""Conteudo que se perdia ou saia errado entre o arquivo PGN e o livro (revisao ub-mode de 2026-12-30)."""
import contextlib
import io
import os
import re
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import chess
import chess.engine

import cli
import converter
import engine_analysis
import pgn_parsing
import pgn_validation
from domain import InvalidGame
from models import MoveAnalysis

ROOK_MATE = '[SetUp "1"]\n[FEN "6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1"]\n'


def convert(pgn, **options):
    folder = tempfile.mkdtemp()
    return converter.convert_pgn(pgn, output_dir=folder, **options)


def html_of(pgn, **options):
    return "\n".join(convert(pgn, **options).blocks)


def read_bytes(data):
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "a.pgn")
        with open(path, "wb") as file_obj:
            file_obj.write(data)
        return converter.read_pgn_file(path)


class AccentTests(unittest.TestCase):
    def test_correct_utf8_next_to_quotes_is_left_alone(self):
        for text in ("{“CAFÉ” É… É— JOSÉ»}", "{«MAÇû}", "{Diz “ATÉ” e pronto}", "{CAFÉ”}", "{há…” e é…”}"):
            with self.subTest(text=text):
                self.assertEqual(read_bytes(text.encode("utf-8")), (text, None))

    def test_double_encoding_is_repaired_even_with_bytes_cp1252_does_not_define(self):
        right = "Índice às casas à esquerda: Álvaro"
        broken = "".join(bytes([b]).decode("cp1252", "ignore") or chr(b) for b in right.encode("utf-8"))
        text, warning = read_bytes(broken.encode("utf-8"))
        self.assertEqual(text, right)
        self.assertIn("4 palavras", warning)

    def test_one_right_accent_does_not_stop_the_repair_of_the_rest(self):
        for wrong, right in (
            ("{A posiÃ§Ã£o — e a decisão}", "{A posição — e a decisão}"),
            ("{7Âª fileira — KaspÃ¡rov}", "{7ª fileira — Kaspárov}"),
            ("{JosÃ© joga â€œbemâ€ e Ã© forte}", "{José joga “bemâ€ e é forte}"),
        ):
            self.assertEqual(read_bytes(wrong.encode("utf-8"))[0], right)

    def test_double_encoded_bom_does_not_hide_the_first_game(self):
        text, _warning = read_bytes('ï»¿[Event "László"]\n\n1. e4 *\n'.encode())
        self.assertTrue(text.startswith('[Event "László"]'), text)

    def test_romanian_and_vietnamese_names(self):
        for name in ("Țiriac și", "Nguyễn", "Lê Quang Liêm, Việt"):
            wrong = "".join(bytes([byte]).decode("cp1252", "ignore") or chr(byte) for byte in name.encode())
            self.assertEqual(read_bytes(wrong.encode())[0], name)
        self.assertEqual(read_bytes("{«Olá»”}".encode())[0], "{«Olá»”}")

    def test_warning_counts_what_was_fixed(self):
        for data, note in ((b"Jos\xe9", "1 linha não estava em UTF-8 e foi lida"),
                           (b"Jos\xe9\nJos\xe9", "2 linhas não estavam em UTF-8 e foram lidas"),
                           ("JosÃ©".encode(), "1 palavra com acentos em dupla codificação (corrigida)"),
                           ("JosÃ© JosÃ©".encode(), "2 palavras com acentos em dupla codificação (corrigidas)")):
            self.assertIn(note, read_bytes(data)[1])

    def test_utf16_files_are_read(self):
        for encoding in ("utf-16-le", "utf-16-be"):
            with self.subTest(encoding=encoding):
                text = '\ufeff[Event "Ló"]\n\n1. e4 *\n'
                self.assertEqual(read_bytes(text.encode(encoding)), (text[1:], None))

    def test_bom_in_the_middle_of_a_joined_file_does_not_hide_the_headers(self):
        text, _ = read_bytes('[Event "A"]\n\n1. e4 *\n\n\ufeff[Event "B"]\n\n1. d4 *\n'.encode("utf-8"))
        self.assertEqual([s.event for s in converter.scan_pgn_headers(text)], ["A", "B"])


class ControlCharacterTests(unittest.TestCase):
    def test_control_characters_do_not_reach_the_book(self):
        page = html_of('[Event "A\x02B"]\n\n1. e4 {a\x00b\x0bc} e5 *')
        self.assertIsNone(re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", page))
        self.assertIn("abc", page)


class EngineTests(unittest.TestCase):
    def test_badge_goes_to_its_move_when_the_game_starts_from_a_position(self):
        for fen, moves in (("4k3/4p3/8/8/8/8/4P3/4K3 b - - 0 1", "1... e6 2. e3 e5"),
                           ("4k3/4p3/8/8/8/8/4P3/4K3 w - - 0 20", "20. e3 e6 21. e4")):
            with self.subTest(fen=fen):
                scores = iter((100, 200, 300))
                engine = SimpleNamespace(
                    analyse=lambda board, limit, scores=scores: {
                        "score": chess.engine.PovScore(chess.engine.Cp(next(scores)), chess.WHITE)})
                page = html_of(f'[SetUp "1"]\n[FEN "{fen}"]\n\n{moves} *', engine_path="sf",
                               include_engine_analysis=True, engine_factory=lambda _path, engine=engine: engine)
                self.assertEqual(re.findall(r'engine-eval"[^>]*>([^<]+)<', page), ["+1.00", "+2.00", "+3.00"])

    def test_progress_still_counts_from_one(self):
        seen = []
        game = chess.pgn.read_game(io.StringIO('[FEN "4k3/4p3/8/8/8/8/4P3/4K3 w - - 0 20"]\n\n20. e3 *'))
        engine_analysis.analyze_game(game, "sf", engine_factory=lambda _p: SimpleNamespace(analyse=lambda b, lim: {}),
                                     progress_callback=seen.append)
        self.assertEqual(seen, ["Analisando partida 1, lance 1/1..."])


class LineNumberTests(unittest.TestCase):
    def test_reading_time_grows_with_the_text_not_with_its_square(self):
        game = '[Event "x"]\n[White "A"]\n[Black "B"]\n[Result "*"]\n\n' + "{comentario}\n" * 60 + "1. e4 *\n\n"

        def seconds(function, count):
            start = time.perf_counter()
            function(game * count)
            return time.perf_counter() - start

        for function in (pgn_parsing.parse_book, pgn_validation.validate_pgn):
            with self.subTest(function=function.__name__):
                self.assertLess(seconds(function, 6000), 7 * seconds(function, 2000))  # linear: 3; quadratico: 9

    def test_each_game_knows_its_line(self):
        text = '\n\n[Event "A"]\n\n1. e4 *\n\n\n[Event "B"]\n\n1. d4 *\n\ntexto solto\n\n[Event "C"]\n\n1. c4 *\n'
        self.assertEqual([entry.line for entry in pgn_parsing.parse_book(text).entries], [3, 8, 14])


class CompatibilityTests(unittest.TestCase):
    def test_text_that_is_not_pgn_is_escaped(self):
        page = html_of("ola <script>alert(1)</script> <img src=x onerror=alert(1)>")
        self.assertNotIn("<script", page)
        self.assertNotIn("<img", page)
        self.assertIn("&lt;script&gt;alert(1)", page)


class MarkersOutsideTheMainLineTests(unittest.TestCase):
    def test_exercise_before_the_first_move_uses_the_initial_position(self):
        result = convert(ROOK_MATE + "\n{#exercise Mate em 1} 1. Ra8# 1-0", exercise_mode="exercises")
        self.assertEqual([(e.question, e.solution, e.fen) for e in result.exercises],
                         [("Mate em 1", "Ra8#", "6k1/5ppp/8/8/8/8/8/R3K3 w - - 0 1")])
        self.assertEqual(len(result.blocks), 1)

    def test_diagram_before_the_first_move(self):
        self.assertEqual(html_of("{#diagram Inicio} 1. e4 *").count("<img"), 1)
        # Com FEN, a posicao inicial ja e desenhada: o pedido nao a repete.
        self.assertEqual(html_of(ROOK_MATE + "\n{#diagram Inicio} 1. Ra8# *").count("<img"), 1)

    def test_marker_inside_a_variation_is_reported(self):
        warnings = convert("1. e4 e5 (1... c5 {[#] siciliana}) *").warnings
        self.assertEqual(len(warnings), 1)
        self.assertIn("Partida 1", warnings[0])
        self.assertIn("variante", warnings[0])
        self.assertEqual(convert("1. e4 {[#]} e5 (1... c5 {siciliana}) *").warnings, [])

    def test_clock_does_not_show_in_the_question(self):
        result = convert("1. e4 {#exercise O que jogar? [%clk 0:10:00]} e5 *")
        self.assertEqual(result.exercises[0].question, "O que jogar?")


class NothingIsLostTests(unittest.TestCase):
    def test_game_with_only_a_position_is_a_game(self):
        text = '[Event "A"]\n\n1. e4 *\n\n' + ROOK_MATE + "\n*\n"
        result = convert(text)
        self.assertEqual(len(result.blocks), 2)
        self.assertIn("<img", result.blocks[1])
        self.assertEqual(result.warnings, [])
        self.assertEqual([s.index for s in converter.scan_pgn_headers(text)], [1, 2])

    def test_last_comment_after_a_variation_made_only_of_a_comment(self):
        page = html_of("1. e4 e5 ( {primeiro} ) {depois} 1-0")
        self.assertIn("rimeiro", page)
        self.assertIn("depois", page)

    def test_last_comment_belongs_to_the_last_move(self):
        game = pgn_parsing.parse_book("1. e4 e5 2. Nf3 Nc6 ( {primeiro} ) {depois} 1-0").entries[0].game
        self.assertEqual([move.comment for move in game.moves[:3]], ["", "", ""])
        self.assertIn("depois", game.moves[3].comment)

    def test_nothing_to_convert(self):
        for text in ("", None, "  \n"):
            self.assertEqual(html_of(text), "")

    def test_mate_score_sign(self):
        scores = [MoveAnalysis(1, 1, "e4", "", mate=mate).display_score for mate in (1, -1, 0)]
        self.assertEqual(scores, ["M+1", "M-1", "M0"])

    def test_validation_numbers_the_games_like_the_book(self):
        text = '[Event "A"]\n[White "a"]\n[Black "b"]\n[Result "*"]\n\n1. e4 *\n\ntexto solto\n\n[Event "B"]\n\n1. e5 *\n'
        numbers = {issue.game_index for issue in pgn_validation.validate_pgn(text) if issue.severity == "error"}
        self.assertEqual(numbers, {2})

    def test_escaped_quotes_in_a_header(self):
        self.assertEqual(converter.scan_pgn_headers('[Event "O \\"Rei\\" x"]\n\n1. e4 *')[0].event, 'O "Rei" x')


class MisreadMovesTests(unittest.TestCase):
    """O python-chess pula o que nao conhece: "2. Cf3" virava "2. f3", outra partida, sem aviso."""

    def test_piece_letters_of_another_language_keep_the_original_text(self):
        text = '[Event "x"]\n\n1. e4 e5 2. Cf3 Cc6 *'
        result = convert(text)
        self.assertEqual(result.invalid_games, 1)
        self.assertIn("2. Cf3 Cc6", result.blocks[0])
        self.assertTrue(any("Cf3" in warning for warning in result.warnings))
        self.assertTrue(any("Cf3" in issue.message and issue.severity == "error"
                            for issue in pgn_validation.validate_pgn(text)))

    def test_such_letters_in_comments_and_headers_are_text(self):
        for text in ('[Event "Cf3"]\n\n1. e4 {Cf3 (era) melhor} e5 ; Dh5\n2. Nf3 *', "1. e4 e5 {plano:\nCf3} 2. Nf3 *",
                     "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. O-O *"):
            with self.subTest(text=text):
                self.assertNotIsInstance(pgn_parsing.parse_book(text).entries[0].game, InvalidGame)

    def test_valid_games_that_look_suspicious(self):
        for source in ('[Event "x"]\n[Fonte-Livro "Lances Cf3 e Dh5"]\n\n1. e4 *',
                       '[White "{A"]\n[Event "x"]\n[Black "B"]\n\n1. e4 {bom} *',
                       '[Event "x"]\n\n1. e4 {cita\n[Event "y"]\nno texto} e5 *',
                       '[Event "x"]\n\n1. e4 e5 1-0 Veja Cf3'):
            self.assertEqual(pgn_parsing.misread_errors(source), [], source)

    def test_closing_parenthesis_after_an_illegal_move(self):
        for moves in ("1. e4 Qh8 ) {a} *", "1. e4 (1. d4 Qh8 ) ) {a} ( 1. c4 ) e5 *"):
            book = pgn_parsing.parse_book(f'[Event "x"]\n\n{moves}\n')
            self.assertIsInstance(book.entries[0].game, InvalidGame)

    def test_open_brace_that_swallows_the_next_game(self):
        text = '[Event "A"]\n\n1. e4 {sem fim e5 *\n\n[Event "B"]\n\n1. d4 *\n'
        result = convert(text)
        self.assertEqual(result.invalid_games, 1)
        self.assertTrue(any("chave" in warning for warning in result.warnings))


class CursorTests(unittest.TestCase):
    def fen_at(self, pgn, marker):
        page = html_of(pgn)
        return converter.infer_fen_from_html_cursor(pgn, page, page.index(marker) + len(marker))

    def test_symbols_glued_to_the_move(self):
        for nag in (1, 10, 14, 18, 146):
            with self.subTest(nag=nag):
                fen = self.fen_at(f"1. e4 e5 2. d3 ${nag} d6 3. a3 *", "a3")
                self.assertTrue(fen.endswith(" b KQkq - 0 3"), fen)

    def test_moves_quoted_in_a_comment_do_not_count(self):
        fen = self.fen_at("1. e4 {melhor que e5 e a3} e5 2. a3 *", "e a3</span>")
        self.assertTrue(fen.endswith("0 1"), fen)
        self.assertIn(" b ", fen)


class ExercisesOnlyTests(unittest.TestCase):
    def test_contents_point_to_what_is_in_the_book(self):
        result = convert('[White "A"]\n\n1. e4 *\n\n[White "B"]\n\n1. e4 {#exercise} e5 2. d4 {#exercise} *',
                         exercise_mode="exercises")
        self.assertEqual([(s.index, s.anchor) for s in result.summaries], [(2, "exercise-2-1")])
        page = "".join(result.blocks)
        self.assertTrue(all(f'id="{s.anchor}"' in page for s in result.summaries))


class CommandLineTests(unittest.TestCase):
    def run_cli(self, *args, encoding="utf-8"):
        raw = io.BytesIO()
        out = io.TextIOWrapper(raw, encoding=encoding)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()) as err:
            code = cli.main(list(args))
        return code, err.getvalue()

    def test_output_name_the_console_cannot_print(self):
        with tempfile.TemporaryDirectory() as folder:
            source = os.path.join(folder, "a.pgn")
            with open(source, "w", encoding="utf-8") as file_obj:
                file_obj.write("1. e4 *")
            self.assertEqual(self.run_cli(source, "-o", os.path.join(folder, "книга.html"), encoding="cp1252")[0], 0)

    def test_output_never_overwrites_the_input(self):
        with tempfile.TemporaryDirectory() as folder:
            source = os.path.join(folder, "a.html")
            with open(source, "w", encoding="utf-8") as file_obj:
                file_obj.write("1. e4 *")
            code, err = self.run_cli(source, "-o", source)
            self.assertEqual(code, 1)
            self.assertIn("entrada", err)
            with open(source, encoding="utf-8") as file_obj:
                self.assertEqual(file_obj.read(), "1. e4 *")


class TwoBooksInOneFolderTests(unittest.TestCase):
    def test_second_book_leaves_the_first_one_intact(self):
        with tempfile.TemporaryDirectory() as folder:
            source = os.path.join(folder, "a.pgn")
            with open(source, "w", encoding="utf-8") as file_obj:
                file_obj.write(ROOK_MATE + "\n1. Ra8# *")
            with open(os.path.join(folder, "style.css"), "w", encoding="utf-8") as file_obj:
                file_obj.write("/* do usuario */")
            with mock.patch("sys.stdout", io.StringIO()):
                cli.main([source, "-o", os.path.join(folder, "l1.html"), "--style", "fonte"])
                before = self.files(folder)
                with open(source, "w", encoding="utf-8") as file_obj:
                    file_obj.write('[SetUp "1"]\n[FEN "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"]\n\n1. e4 *')
                cli.main([source, "-o", os.path.join(folder, "l2.html")])
                middle = self.files(folder)
                with open(source, "w", encoding="utf-8") as file_obj:
                    file_obj.write(ROOK_MATE + "\n1. Ra8# *")
                cli.main([source, "-o", os.path.join(folder, "l3.html")])
            after = self.files(folder)
            for old in (before, middle):
                for name in old:
                    if name != "a.pgn":
                        self.assertEqual(old[name], after[name], name)
            with open(os.path.join(folder, "l1.html"), encoding="utf-8") as file_obj:
                self.assertIn("@font-face", file_obj.read())

    @staticmethod
    def files(folder):
        found = {}
        for base, _dirs, names in os.walk(folder):
            for name in names:
                with open(os.path.join(base, name), "rb") as file_obj:
                    found[os.path.relpath(os.path.join(base, name), folder)] = file_obj.read()
        return found


if __name__ == "__main__":
    unittest.main()
