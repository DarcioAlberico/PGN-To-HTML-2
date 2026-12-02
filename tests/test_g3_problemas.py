# -*- coding: utf-8 -*-
"""G3 da Interface Grafica, 3.1: onde cada partida comeca e a lista de problemas.

O python-chess nao informa a linha do erro (R3-03). A excecao ao nao-objetivo
"nao mudar o conversor" e guardar a linha em que cada partida comeca; o painel
Problemas leva o cursor a ela.
"""
import unittest

import converter
from pgn_parsing import parse_book
from pgn_validation import validate_pgn
from ui_messages import Problem, problems_from_result, problems_from_validation

from conftest import SCRATCH_DIR

TEXT = (
    "\n\n"                                   # linhas 1-2 em branco
    '[Event "Um"]\n[White "A"]\n[Black "B"]\n[Result "1-0"]\n\n1. e4 e5 1-0\n'   # 3-8
    "\n"                                     # 9
    '[Event "Dois"]\n\n1. e4 e5 2. Bh6 *\n'  # 10-12
    "\n"                                     # 13
    '[Event "Tres"]\n[White "C"]\n[Black "D"]\n[Result "*"]\n\n1. d4 *\n'        # 14-19
)


class LinhaDaPartidaTests(unittest.TestCase):
    def test_parse_book_guarda_a_linha_de_inicio(self):
        book = parse_book(TEXT)
        self.assertEqual([entry.line for entry in book.entries], [3, 10, 14])

    def test_bom_nao_conta_e_texto_solto_antes_nao_muda_a_contagem(self):
        book = parse_book("﻿" + "comentario solto\n\n" + '[Event "X"]\n\n1. e4 *\n')
        self.assertEqual([entry.line for entry in book.entries], [3])

    def test_conversao_mapeia_partida_para_linha(self):
        result = converter.convert_pgn(TEXT, output_dir=SCRATCH_DIR)
        self.assertEqual(result.game_lines, {1: 3, 2: 10, 3: 14})

    def test_validacao_leva_a_linha(self):
        issues = validate_pgn(TEXT)
        by_game = {(issue.game_index, issue.severity): issue.line for issue in issues}
        self.assertEqual(by_game[(2, "error")], 10)
        self.assertEqual(by_game[(2, "warning")], 10)  # Dois nao tem White/Black/Result
        self.assertNotIn((1, "error"), by_game)


class ProblemasTests(unittest.TestCase):
    def test_erro_leva_a_linha_do_lance_citado(self):
        result = converter.convert_pgn(TEXT, output_dir=SCRATCH_DIR)
        errors = [p for p in problems_from_result(result, TEXT) if p.severity == "error"]
        self.assertTrue(errors)
        self.assertEqual({(p.game, p.line) for p in errors}, {(2, 12)})  # 2. Bh6 esta na linha 12
        self.assertTrue(all(not p.text.startswith("Partida") for p in errors))  # a partida tem coluna propria

    def test_sem_texto_fica_a_linha_de_inicio(self):
        result = converter.convert_pgn(TEXT, output_dir=SCRATCH_DIR)
        errors = [p for p in problems_from_result(result) if p.severity == "error"]
        self.assertEqual({(p.game, p.line) for p in errors}, {(2, 10)})

    def test_texto_solto_e_aviso_do_arquivo(self):
        result = converter.convert_pgn("Texto solto.\n\n" + TEXT, output_dir=SCRATCH_DIR)
        loose = [p for p in problems_from_result(result) if p.game is None]
        self.assertEqual(len(loose), 1)
        self.assertEqual((loose[0].severity, loose[0].line), ("warning", None))

    def test_problemas_da_validacao(self):
        problems = problems_from_validation(validate_pgn(TEXT), TEXT)
        self.assertEqual(sorted({(p.severity, p.line) for p in problems}), [("error", 12), ("warning", 10)])
        self.assertEqual({p.game for p in problems}, {2})

    def test_validacao_sem_partida_nao_tem_linha(self):
        problems = problems_from_validation(validate_pgn("   "))
        self.assertEqual(problems, [Problem("error", None, None, "O texto PGN esta vazio.")])

    def test_lance_que_nao_aparece_fica_no_inicio(self):
        self.assertEqual(problems_from_validation(
            [_issue(2, "error", "illegal san: 'Qx9' in x")], TEXT)[0].line, 10)

    def test_lance_procurado_so_dentro_da_partida(self):
        text = '[Event "A"]\n\n1. e4 *\n\n[Event "B"]\n\n1. Nf3 Bh6 *\n\n[Event "C"]\n\n1. Bh6 *\n'
        issue = _issue(3, "error", "illegal san: 'Bh6' in x")
        issue.line = 9
        self.assertEqual(problems_from_validation([issue], text)[0].line, 11)

    def test_rotulos(self):
        self.assertEqual(Problem("error", 2, 10, "x").severity_label, "Erro")
        self.assertEqual(Problem("warning", None, None, "x").severity_label, "Aviso")
        self.assertEqual(Problem("warning", None, None, "x").location, "Arquivo")
        self.assertEqual(Problem("error", 2, 10, "x").location, "Partida 2, linha 10")
        self.assertEqual(Problem("error", 2, None, "x").location, "Partida 2")


class BordasTests(unittest.TestCase):
    """Mutacao: fim da partida e procura do lance citado."""

    def test_fim_da_partida(self):
        from ui_messages import _game_end
        self.assertEqual(_game_end(["[A]", "", "1. e4", "[B]", "1. d4"], 0), 3)
        self.assertEqual(_game_end(["[A]", "", "[B]", "1. e4"], 0), 4)  # branco entre tags nao e lance
        self.assertEqual(_game_end(["[A]", "1. e4"], 0), 2)

    def test_procura_do_lance(self):
        from ui_messages import _move_line
        self.assertEqual(_move_line(None, 10, "x 'Bh6'"), 10)
        self.assertIsNone(_move_line("1. Bh6", None, "x 'Bh6'"))
        self.assertEqual(_move_line("1. Bh6", 1, "sem lance citado"), 1)
        self.assertEqual(_move_line("1. Bh6 *\n", 1, "illegal san: 'Bh6'"), 1)  # lance na linha de inicio
        self.assertEqual(_move_line("[A]\n1. e4\n2. Bh6\n", 1, "illegal san: 'Bh6'"), 3)
        self.assertEqual(_move_line("[A]\n1. Bh62\n", 1, "illegal san: 'Bh6'"), 1)  # so a palavra inteira


def _issue(game, severity, message):
    from models import PgnValidationIssue
    issue = PgnValidationIssue(game_index=game, severity=severity, message=message)
    issue.line = 10
    return issue

if __name__ == "__main__":
    unittest.main()
