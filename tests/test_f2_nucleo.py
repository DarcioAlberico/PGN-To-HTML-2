# -*- coding: utf-8 -*-
"""F2.0, modulos do nucleo: mata os mutantes vivos em engine_analysis,
pgn_validation, html_export e chess_diagrams.

Os testes chamam as funcoes como os outros modulos as chamam e verificam o
que sai: profundidade pedida a engine, numeracao dos problemas, CSS
publicado, fontes encontradas e posicao de cada peca no PNG.
"""
import io
import logging
import os
import shutil
import tempfile
import unittest
from unittest import mock

import chess
import chess.engine
import chess.pgn

import chess_diagrams
import engine_analysis
import html_export
import pgn_validation
from models import PgnValidationIssue

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS_DIR = os.path.join(PROJECT_DIR, "PGN_To_HTML_2", "Fonts")


# ---------------------------------------------------------------- engine

class FakeEngine:
    def __init__(self, pv_for=None):
        self.limits = []
        self.pv_for = pv_for or (lambda board: list(board.legal_moves)[:2])

    def analyse(self, board, limit):
        self.limits.append(limit)
        return {"score": chess.engine.PovScore(chess.engine.Cp(30), chess.WHITE), "pv": self.pv_for(board)}

    def quit(self):
        pass


def two_move_game():
    return chess.pgn.read_game(io.StringIO("1. e4 e5 *"))


class EngineAnalysisTests(unittest.TestCase):
    def test_requested_depth_reaches_the_engine(self):
        engine = FakeEngine()
        engine_analysis.analyze_game(two_move_game(), "sf", depth=3, engine_factory=lambda _p: engine)
        self.assertEqual([limit.depth for limit in engine.limits], [3, 3])

    def test_depth_below_one_becomes_one_and_missing_depth_becomes_twelve(self):
        for depth, expected in ((-5, 1), (None, 12)):
            with self.subTest(depth=depth):
                engine = FakeEngine()
                engine_analysis.analyze_game(two_move_game(), "sf", depth=depth, engine_factory=lambda _p: engine)
                self.assertEqual(engine.limits[0].depth, expected)

    def test_plies_are_numbered_from_one(self):
        analyses = engine_analysis.analyze_game(two_move_game(), "sf", engine_factory=lambda _p: FakeEngine())
        self.assertEqual([(a.ply, a.san) for a in analyses], [(1, "e4"), (2, "e5")])

    def test_best_move_is_the_first_move_of_the_principal_variation(self):
        def pv(board):
            first = chess.Move.from_uci("g1f3") if board.turn == chess.WHITE else chess.Move.from_uci("b8c6")
            follow = list(board.copy(stack=False).legal_moves)[0]
            return [first, follow]

        analyses = engine_analysis.analyze_game(two_move_game(), "sf", engine_factory=lambda _p: FakeEngine(pv))
        self.assertEqual([a.best_move for a in analyses], ["Nc6", "Nf3"])

    def test_illegal_principal_variation_falls_back_to_uci_text(self):
        bogus = chess.Move.from_uci("h3h4")  # casa vazia: board.san() falha
        analyses = engine_analysis.analyze_game(
            two_move_game(), "sf", engine_factory=lambda _p: FakeEngine(lambda board: [bogus, chess.Move.null()])
        )
        self.assertEqual(analyses[0].best_move, "h3h4")

    def test_no_principal_variation_means_no_best_move(self):
        analyses = engine_analysis.analyze_game(
            two_move_game(), "sf", engine_factory=lambda _p: FakeEngine(lambda board: [])
        )
        self.assertEqual([a.best_move for a in analyses], ["", ""])


# ---------------------------------------------------------------- validacao

COMPLETE = '[White "Ana"]\n[Black "Bia"]\n[Result "*"]\n\n'


class PgnValidationTests(unittest.TestCase):
    def test_moves_without_tags_count_as_a_game(self):
        issues = pgn_validation.validate_pgn("1. e4 e5 *")
        self.assertTrue(issues)
        self.assertEqual({issue.game_index for issue in issues}, {1})

    def test_free_text_before_first_game_is_ignored(self):
        self.assertEqual(pgn_validation.validate_pgn("Texto solto.\n\n" + COMPLETE + "1. e4 *"), [])

    def test_empty_text_is_reported_for_the_file(self):
        issues = pgn_validation.validate_pgn("   ")
        self.assertEqual([(i.game_index, i.severity) for i in issues], [(0, "error")])
        self.assertIn("Erro na arquivo", pgn_validation.format_validation_report(issues))

    def test_text_without_games_is_reported_for_the_file(self):
        issues = pgn_validation.validate_pgn("isto nao e PGN")
        self.assertEqual([(i.game_index, i.message) for i in issues], [(0, "Nenhuma partida PGN válida foi encontrada.")])

    def test_errors_carry_the_number_of_their_game(self):
        issues = pgn_validation.validate_pgn(COMPLETE + "1. e4 *\n\n" + COMPLETE + "1. e4 e5 2. Bh6 *")
        self.assertEqual([i.game_index for i in issues if i.severity == "error"], [2])

    def test_reader_failure_names_the_next_game(self):
        first = chess.pgn.read_game(io.StringIO(COMPLETE + "1. e4 *"))
        with mock.patch.object(pgn_validation.chess.pgn, "read_game", side_effect=[first, ValueError("quebrado")]):
            issues = pgn_validation.validate_pgn(COMPLETE + "1. e4 *")
        self.assertEqual([(i.game_index, i.message) for i in issues], [(2, "Falha ao ler PGN: quebrado")])

    def test_validation_does_not_spill_parser_logs(self):
        logger = logging.getLogger("chess.pgn")
        previous = logger.level
        logger.setLevel(logging.DEBUG)
        try:
            with self.assertNoLogs("chess.pgn", level="DEBUG"):
                pgn_validation.validate_pgn(COMPLETE + "1. e4 e5 2. Bh6 *")
        finally:
            logger.setLevel(previous)

    def test_report_counts_what_was_left_out(self):
        issues = [PgnValidationIssue(game_index=n, severity="warning", message=f"m{n}") for n in (1, 2, 3)]
        self.assertTrue(pgn_validation.format_validation_report(issues, max_items=2).endswith("... mais 1 problema(s)."))
        self.assertNotIn("mais", pgn_validation.format_validation_report(issues[:2], max_items=2))


# ---------------------------------------------------------------- CSS

class CssTests(unittest.TestCase):
    def test_explicit_font_href_is_used_in_merida_css(self):
        css = html_export.build_css(diagram_style="merida", font_href="fontes/minha.ttf")
        self.assertIn('url("fontes/minha.ttf")', css)

    def test_font_href_with_quote_is_escaped(self):
        css = chess_diagrams.get_additional_css("merida", font_href='a"b.ttf')
        self.assertIn('url("a&quot;b.ttf")', css)

    def test_default_font_href_is_the_font_file_name(self):
        self.assertIn('url("ChessMerida.ttf")', chess_diagrams.get_additional_css("merida", font_href=None))

    def test_missing_css_becomes_empty_for_classic(self):
        self.assertEqual(html_export.ensure_diagram_font_css(None, "classic"), "")

    def test_classic_css_is_left_untouched(self):
        css = '@font-face { src: url("velho/ChessMerida.ttf"); }'
        self.assertEqual(html_export.ensure_diagram_font_css(css, "classic"), css)

    def test_unrelated_font_face_still_gets_merida_rules(self):
        css = '@font-face { font-family: "Outra"; src: url("outra.woff"); }\nbody { color: red; }'
        result = html_export.ensure_diagram_font_css(css, "merida")
        self.assertIn(".chess-merida-diagram", result)
        self.assertIn("body { color: red; }", result)  # o CSS do usuario continua

    def test_bundle_links_its_stylesheet(self):
        from models import ConversionResult

        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "livro.html")
            html_export.write_html_bundle(path, ConversionResult(blocks=["<p>x</p>"]))
            with open(path, encoding="utf-8") as file_obj:
                document = file_obj.read()
        self.assertIn('<link rel="stylesheet" href="style.css">', document)
        self.assertNotIn("<style>", document)


# ---------------------------------------------------------------- fontes

class FontDiscoveryTests(unittest.TestCase):
    def test_bundled_fonts_are_found_with_merida_first(self):
        specs = chess_diagrams.get_diagram_font_specs()
        self.assertEqual(
            [(s["font_filename"], s["font_family"], s["display_name"], s["encoding"]) for s in specs[:3]],
            [
                ("ChessMerida.ttf", "Chess Merida", "ChessMerida", "merida"),
                ("ChessAdventurer.ttf", "Chess Adventurer", "ChessAdventurer", "adventurer"),
                ("ChessLeipzig.ttf", "Chess Leipzig", "ChessLeipzig", "leipzig"),
            ],
        )

    def test_display_name_keeps_names_outside_the_chess_prefix(self):
        self.assertEqual(chess_diagrams._display_name_from_path("Leipzig2.ttf"), "Leipzig2")
        self.assertEqual(chess_diagrams._display_name_from_path("chesskingdom.ttf"), "Chesskingdom")
        self.assertEqual(chess_diagrams._display_name_from_path("chess.ttf"), "chess")

    def test_merida_font_without_chess_in_the_name_is_recognised(self):
        with tempfile.TemporaryDirectory() as directory:
            copy = os.path.join(directory, "Merida.ttf")
            shutil.copyfile(os.path.join(FONTS_DIR, "ChessMerida.ttf"), copy)
            with mock.patch.object(chess_diagrams, "_read_font_family", return_value="Merida"):
                self.assertEqual(chess_diagrams._detect_font_encoding(copy), "merida")

    def test_codepoint_outside_unicode_does_not_break_font_check(self):
        class Table:
            cmap = {0x41: "A", 0x110000: "x", -1: "y"}

        class Font(dict):
            pass

        font = Font(cmap=type("Cmap", (), {"tables": [Table()]})())
        with mock.patch.object(chess_diagrams, "TTFont", return_value=font):
            self.assertTrue(chess_diagrams._font_has_required_chars("x.ttf", {"A"}))
            self.assertFalse(chess_diagrams._font_has_required_chars("x.ttf", {"A", "B"}))

    def test_font_is_looked_up_only_in_this_project(self):
        # ChessMeridaOCR (plugin do Sigil) nao faz parte do projeto.
        with mock.patch("os.path.isdir", return_value=True):  # todos os candidatos, existam ou nao
            directories = list(chess_diagrams._iter_font_search_dirs())
        self.assertFalse([d for d in directories if "ChessMeridaOCR" in d])
        with mock.patch.object(chess_diagrams, "get_merida_font_source_path", return_value=None):
            with self.assertRaises(RuntimeError) as raised:
                chess_diagrams.require_merida_font_source_path()
        self.assertEqual(
            str(raised.exception),
            f"A fonte ChessMerida.ttf não foi encontrada. Coloque-a em '{chess_diagrams.FONT_OUTPUT_DIRNAME}/ChessMerida.ttf'.",
        )

    def test_support_file_types_follow_the_extension(self):
        self.assertEqual(chess_diagrams.get_support_file_media_type("x.OTF"), "font/otf")
        self.assertEqual(chess_diagrams.get_support_file_media_type("x.ttf"), "font/ttf")
        self.assertEqual(chess_diagrams.get_support_file_css_format("x.otf"), "opentype")
        self.assertEqual(chess_diagrams.get_support_file_css_format("x.ttf"), "truetype")


# ---------------------------------------------------------------- PNG Merida

def dark_pixels_per_cell(png_path, rows, cols, square=62, margin=10):
    from PIL import Image

    image = Image.open(png_path).convert("L")
    pixels = image.load()
    counts = []
    for row in range(rows):
        line = []
        for col in range(cols):
            x0, y0 = margin + col * square, margin + row * square
            line.append(sum(
                1
                for y in range(y0 + 2, y0 + square - 2)
                for x in range(x0 + 2, x0 + square - 2)
                if pixels[x, y] < 128
            ))
        counts.append(line)
    return image.size, counts


class MeridaPngGeometryTests(unittest.TestCase):
    FEN = "1K1k4/1PR5/8/8/8/8/8/r7 w - - 0 19"

    def test_qt_draws_each_glyph_inside_its_own_square(self):
        if chess_diagrams.QPainter is None:
            self.skipTest("Qt indisponivel")
        text = chess_diagrams.build_merida_diagram_text(self.FEN)
        rows = text.splitlines()
        with tempfile.TemporaryDirectory() as directory:
            png = os.path.join(directory, "d.png")
            chess_diagrams.render_merida_diagram_png_qt(text, png)
            size, counts = dark_pixels_per_cell(png, len(rows), len(rows[0]))
        self.assertEqual(size, (len(rows[0]) * 62 + 20, len(rows) * 62 + 20))
        for r, line in enumerate(rows):
            for c, char in enumerate(line):
                with self.subTest(linha=r, coluna=c, caractere=char):
                    if char == " ":
                        self.assertEqual(counts[r][c], 0)  # casa clara vazia: nada vaza para ela
                    else:
                        self.assertGreater(counts[r][c], 20)

    def test_qt_needs_the_font_tools(self):
        with mock.patch.object(chess_diagrams, "QtPen", None):
            self.assertEqual(chess_diagrams.load_merida_font_data(os.path.join(FONTS_DIR, "ChessMerida.ttf")), (None, None))
        with mock.patch.object(chess_diagrams, "QPainterPath", None):
            self.assertEqual(chess_diagrams.load_merida_font_data(os.path.join(FONTS_DIR, "ChessMerida.ttf")), (None, None))

    def test_qt_without_character_map_fails_clearly(self):
        with mock.patch.object(chess_diagrams, "load_merida_font_data", return_value=({"glifo": object()}, {})), \
             tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(RuntimeError):
                chess_diagrams.render_merida_diagram_png_qt("!#", os.path.join(directory, "x.png"))

    def test_qt_uses_the_default_font_when_none_is_given(self):
        if chess_diagrams.QPainter is None:
            self.skipTest("Qt indisponivel")
        with tempfile.TemporaryDirectory() as directory:
            png = os.path.join(directory, "x.png")
            chess_diagrams.render_merida_diagram_png_qt("!#", png, font_path=None)
            self.assertTrue(os.path.getsize(png) > 0)

    def test_pillow_fallback_uses_the_default_font(self):
        with mock.patch.object(chess_diagrams, "render_merida_diagram_png_qt", side_effect=RuntimeError("sem qt")), \
             tempfile.TemporaryDirectory() as directory:
            png = os.path.join(directory, "x.png")
            chess_diagrams.render_merida_diagram_png(chess_diagrams.build_merida_diagram_text(self.FEN), png)
            from PIL import Image

            self.assertGreater(sum(1 for p in Image.open(png).convert("L").getdata() if p < 128), 1000)

    def test_pillow_diagram_geometry_is_stable(self):
        """Caracterizacao: o Pillow mede o texto pelas metricas da fonte, nao pela
        tinta. Com padding 18, o diagrama sai centralizado, com margens observadas
        de 69/18/69/69 px (esq./topo/dir./base) e nada cortado."""
        from PIL import Image

        with mock.patch.object(chess_diagrams, "render_merida_diagram_png_qt", side_effect=RuntimeError("sem qt")), \
             tempfile.TemporaryDirectory() as directory:
            png = os.path.join(directory, "x.png")
            chess_diagrams.render_merida_diagram_png(chess_diagrams.build_merida_diagram_text(self.FEN), png, padding=18)
            image = Image.open(png).convert("L")
            width, height = image.size
            left, top, right, bottom = image.point(lambda v: 255 if v < 128 else 0).getbbox()
        margins = {"esquerda": left, "topo": top, "direita": width - right, "base": height - bottom}
        expected = {"esquerda": 69, "topo": 18, "direita": 69, "base": 69}
        for side, margin in margins.items():
            with self.subTest(lado=side):
                self.assertAlmostEqual(margin, expected[side], delta=3)

    def test_missing_pillow_drawing_module_fails_clearly(self):
        with mock.patch.object(chess_diagrams, "render_merida_diagram_png_qt", side_effect=RuntimeError("sem qt")), \
             mock.patch.object(chess_diagrams, "ImageDraw", None), \
             tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(RuntimeError):
                chess_diagrams.render_merida_diagram_png("!#", os.path.join(directory, "x.png"))



class EvaluationDisplayTests(unittest.TestCase):
    """Avaliação do motor ao lado do lance: sinal só para vantagem."""

    def test_score_and_mate_signs(self):
        from models import MoveAnalysis

        def shown(**score):
            return MoveAnalysis(game_index=1, ply=1, san="e4", fen="", **score).display_score

        self.assertEqual([shown(score_cp=0), shown(score_cp=35), shown(score_cp=-120), shown()],
                         ["0.00", "+0.35", "-1.20", ""])
        self.assertEqual([shown(mate=3), shown(mate=-2)], ["M+3", "M-2"])


if __name__ == "__main__":
    unittest.main()
