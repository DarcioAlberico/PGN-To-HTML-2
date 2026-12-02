# -*- coding: utf-8 -*-
"""Ponto de entrada do aplicativo e fachada da API para a janela Qt.

    python PGN_To_HTML_2/PGN_para_Livro_PERFEITO8.py

Abre a janela Qt (pgn_qt_window.App), que recebe este módulo como "backend" e
usa os nomes reexportados abaixo. A lógica mora nos módulos de domínio:
converter (conversão), html_export, docx_export, epub_export, pdf_export,
pgn_validation e chess_diagrams. A antiga interface Tk (LegacyTkApp), que
nada mais abria, foi removida em F5; ela continua no histórico do Git.
"""
import sys

try:
    from . import chess_diagrams  # noqa: F401
    from .converter import (  # noqa: F401
        analyze_game,
        build_game_summary,
        convert_pgn,
        export_book,
        fallback_parse_game,
        filter_game_summaries,
        format_validation_report,
        infer_fen_from_html_cursor,
        iter_pgn_entries,
        iter_pgn_games,
        read_pgn_file,
        scan_pgn_headers,
        validate_pgn,
    )
    from .docx_export import HAS_DOCX, write_docx_file  # noqa: F401
    from .epub_export import HAS_EPUB, write_epub_file  # noqa: F401
    from .game_html import GameRenderer, _generate_analysis_links, _render_move_analysis_badge  # noqa: F401
    from .html_export import gerar_html_final, get_css_preset_options, load_css_preset, write_html_bundle  # noqa: F401
    from .models import ConversionResult, DiagramAsset  # noqa: F401
    from .pdf_export import write_pdf_file  # noqa: F401
    from .pgn_parsing import parse_book  # noqa: F401
except ImportError:
    import chess_diagrams  # noqa: F401
    from converter import (  # noqa: F401
        analyze_game,
        build_game_summary,
        convert_pgn,
        export_book,
        fallback_parse_game,
        filter_game_summaries,
        format_validation_report,
        infer_fen_from_html_cursor,
        iter_pgn_entries,
        iter_pgn_games,
        read_pgn_file,
        scan_pgn_headers,
        validate_pgn,
    )
    from docx_export import HAS_DOCX, write_docx_file  # noqa: F401
    from epub_export import HAS_EPUB, write_epub_file  # noqa: F401
    from game_html import GameRenderer, _generate_analysis_links, _render_move_analysis_badge  # noqa: F401
    from html_export import gerar_html_final, get_css_preset_options, load_css_preset, write_html_bundle  # noqa: F401
    from models import ConversionResult, DiagramAsset  # noqa: F401
    from pdf_export import write_pdf_file  # noqa: F401
    from pgn_parsing import parse_book  # noqa: F401

if HAS_DOCX:
    from docx import Document  # noqa: F401 (testes e integracoes leem o DOCX gerado)


def main():
    """Abre a janela (comando pgn-to-html-gui). Esta fachada e o backend dela."""
    try:
        from .pgn_qt_window import App
    except ImportError:  # rodando como script: python PGN_para_Livro_PERFEITO8.py
        from pgn_qt_window import App
    return App(sys.modules[__name__]).run()


if __name__ == "__main__":
    sys.exit(main())
