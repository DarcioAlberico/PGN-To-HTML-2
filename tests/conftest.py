# -*- coding: utf-8 -*-
"""Configuracao comum dos testes.

Coloca PGN_To_HTML_2 no sys.path, seja qual for o diretorio corrente, e silencia
o log do python-chess: ele registra cada lance ilegal, e os testes que usam PGN
invalido de proposito poluiam a saida.
"""
import logging
import os
import sys

PROJECT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "PGN_To_HTML_2"))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

logging.getLogger("chess.pgn").setLevel(logging.CRITICAL)


# Pasta de saida dos testes que so olham o resultado da conversao em memoria.
# convert_pgn exige a pasta (grava diagramas); antes, o padrao "." deixava
# Diagrams/ na raiz do repositorio.
import atexit  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402

SCRATCH_DIR = tempfile.mkdtemp(prefix="pgn_testes_")
atexit.register(shutil.rmtree, SCRATCH_DIR, True)
