# -*- coding: utf-8 -*-
"""Ponto de entrada do executavel de console (pgn-to-html-cli.exe).

Tambem e o filho da impressao em PDF: qt_pdf o chama com --imprimir-pdf.
"""
import sys

from PGN_To_HTML_2 import cli, qt_pdf

if __name__ == "__main__":
    sys.exit(qt_pdf.dispatch(sys.argv, cli.main))
