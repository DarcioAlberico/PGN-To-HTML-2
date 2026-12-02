# -*- coding: utf-8 -*-
"""Mensagem de resultado (F5.5, RF-11): mesma apresentacao em todo fluxo, sem Qt."""
import unittest

import converter
from ui_messages import result_message, status_text
from conftest import SCRATCH_DIR

GOOD = '[Event "A"]\n\n1. e4 *\n\n[Event "B"]\n\n1. d4 *'
BAD = '[Event "A"]\n\n1. e4 *\n\n[Event "Ruim"]\n\n1. e4 e5 2. Bh6 *'


class ResultMessageTests(unittest.TestCase):
    def test_clean_conversion_is_a_success_with_the_count(self):
        message = result_message(converter.convert_pgn(GOOD, output_dir=SCRATCH_DIR), "Sucesso", "EPUB criado: livro.epub")
        self.assertEqual(message.tone, "info")
        self.assertEqual(message.title, "Sucesso")
        self.assertEqual(message.text, "EPUB criado: livro.epub\n\n2 partida(s).")
        self.assertEqual(message.details, "")

    def test_invalid_game_is_never_announced_as_plain_success(self):
        result = converter.convert_pgn(BAD, output_dir=SCRATCH_DIR)
        self.assertEqual(result.invalid_games, 1)
        message = result_message(result, "Sucesso", "DOCX criado: livro.docx")
        self.assertEqual(message.tone, "warning")
        self.assertEqual(message.title, "Concluído com avisos")
        self.assertIn("2 partida(s), 1 com erro de PGN (texto original preservado), 1 aviso(s).", message.text)

    def test_every_warning_goes_to_the_details(self):
        result = converter.convert_pgn("Texto solto.\n\n" + BAD, output_dir=SCRATCH_DIR)
        message = result_message(result, "Sucesso", "Pronto")
        self.assertEqual(message.details.splitlines(), result.warnings)
        self.assertEqual(len(result.warnings), 2)
        self.assertIn("Veja a lista completa em Detalhes.", message.text)

    def test_warnings_without_invalid_games_are_not_plain_success(self):
        message = result_message(converter.convert_pgn("Texto solto.\n\n" + GOOD, output_dir=SCRATCH_DIR), "Sucesso", "Pronto")
        self.assertEqual((message.tone, message.title), ("warning", "Concluído com avisos"))
        self.assertIn("2 partida(s), 1 aviso(s).", message.text)

    def test_status_line_counts_games_errors_and_warnings(self):
        self.assertEqual(status_text(converter.convert_pgn(GOOD, output_dir=SCRATCH_DIR)), "Pronto: 2 partida(s).")
        self.assertEqual(
            status_text(converter.convert_pgn(BAD, output_dir=SCRATCH_DIR)),
            "Pronto: 2 partida(s), 1 com erro de PGN, 1 aviso(s).",
        )


if __name__ == "__main__":
    unittest.main()
