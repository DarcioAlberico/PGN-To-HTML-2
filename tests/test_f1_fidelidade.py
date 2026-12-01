# -*- coding: utf-8 -*-
"""Testes de comportamento da fase F1 (docs/engenharia/03-roadmap.md).

Cada teste usa um PGN minimo e verifica o que o leitor ve no livro: o texto
renderizado, sem as tags.
"""
import os
import re
import tempfile
import unittest
import zipfile
from unittest import mock

import PGN_para_Livro_PERFEITO8 as app
import chess_diagrams
import html_export
from models import MoveAnalysis


def visible_text(html_text):
    """Texto que o leitor ve: sem tags, com entidades resolvidas e espacos normalizados."""
    import html as html_module

    text = re.sub(r"<[^>]+>", " ", html_text)
    return re.sub(r"\s+", " ", html_module.unescape(text)).strip()


def book_text(pgn):
    result = app.convert_pgn(pgn)
    return result, [visible_text(block) for block in result.blocks]


class EscapeTests(unittest.TestCase):
    def test_result_header_is_escaped(self):
        result = app.convert_pgn('[Event "x"]\n[Result "<b>X</b>"]\n\n1. e4 *')
        self.assertNotIn("<b>", result.blocks[0])
        self.assertIn("&lt;b&gt;X&lt;/b&gt;", result.blocks[0])

    def test_engine_badge_attribute_cannot_be_broken(self):
        analysis = MoveAnalysis(game_index=1, ply=1, san="e4", fen="", best_move='e4" onmouseover="x')
        badge = app._render_move_analysis_badge(analysis)
        self.assertNotIn('" onmouseover="', badge)


if __name__ == "__main__":
    unittest.main()
