# -*- coding: utf-8 -*-
"""Linha de comando: PGN -> livro em HTML, EPUB, DOCX ou PDF, sem interface.

    python PGN_To_HTML_2/cli.py partidas.pgn -o livro.html [--style merida]
        [--title "Meu livro"] [--author "Nome"] [--footer "Texto"] [--inline-limit 120]
        [--exercise-mode book|exercises|both] [--no-timestamp]

O formato vem da extensão do arquivo de saída. Os avisos vão para o stderr.
Códigos de saída: 0 sem avisos; 2 com avisos (o livro é gravado mesmo assim);
1 em erro.
"""
import argparse
import os
import sys

try:
    from . import chess_diagrams
    from .game_html import INLINE_COMMENT_MAX
    from .models import BookInfo
    from .converter import convert_pgn, export_book, read_pgn_file
    from .docx_export import write_docx_file
    from .epub_export import write_epub_file
    from .html_export import write_html_bundle
except ImportError:
    import chess_diagrams
    from game_html import INLINE_COMMENT_MAX
    from models import BookInfo
    from converter import convert_pgn, export_book, read_pgn_file
    from docx_export import write_docx_file
    from epub_export import write_epub_file
    from html_export import write_html_bundle

EXIT_OK, EXIT_ERROR, EXIT_WARNINGS = 0, 1, 2


def _write_html(text, path, options):
    # Os diagramas ficam em <pasta da saída>/Diagrams, referenciados pelo HTML.
    result = convert_pgn(text, output_dir=os.path.dirname(os.path.abspath(path)), **options.conversion)
    write_html_bundle(path, result, timestamp=options.timestamp, info=options.info)
    return result


def _write_docx(text, path, options):
    return export_book(text, path, lambda p, r: write_docx_file(p, r, timestamp=options.timestamp, info=options.info),
                       **options.conversion)


def _write_epub(text, path, options):
    return export_book(
        text, path, lambda p, r: write_epub_file(p, r, info=options.info, timestamp=options.timestamp),
        **options.conversion,
    )


def _write_pdf(text, path, options):
    try:
        from .pdf_export import write_pdf_file
    except ImportError:
        from pdf_export import write_pdf_file
    return export_book(text, path, lambda p, r: write_pdf_file(p, r, info=options.info, timestamp=options.timestamp),
                       **options.conversion)


WRITERS = {".html": _write_html, ".htm": _write_html, ".docx": _write_docx, ".epub": _write_epub, ".pdf": _write_pdf}


class _Options:
    def __init__(self, args):
        self.timestamp = not args.no_timestamp
        self.info = BookInfo(title=args.title, author=args.author, footer=args.footer)
        self.conversion = {
            "diagram_style": chess_diagrams.normalize_diagram_style(args.style),
            "exercise_mode": args.exercise_mode,
            "inline_comment_max": args.inline_limit,
        }


def build_parser():
    parser = argparse.ArgumentParser(prog="pgn-to-html", description="Converte PGN em livro de xadrez.")
    parser.add_argument("entrada", help="arquivo PGN")
    parser.add_argument("-o", "--output", required=True, help="arquivo de saída (.html, .epub, .docx ou .pdf)")
    parser.add_argument("--style", default="classic", help="estilo de diagrama: classic, merida ou font:<arquivo>")
    parser.add_argument("--title", default=BookInfo.title, help="título do livro")
    parser.add_argument("--author", default="", help="autor do livro (metadados do HTML, EPUB, DOCX e PDF)")
    parser.add_argument("--footer", default="", help="texto no fim do livro, antes da data de geração")
    parser.add_argument("--inline-limit", type=int, default=INLINE_COMMENT_MAX, metavar="N",
                        help=f"comentário de até N caracteres fica no parágrafo de lances (padrão {INLINE_COMMENT_MAX}; 0: nunca)")
    parser.add_argument("--exercise-mode", default="book", choices=["book", "exercises", "both"])
    parser.add_argument("--no-timestamp", action="store_true", help="sem data de geração: saída reproduzível")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        writer = WRITERS.get(os.path.splitext(args.output)[1].lower())
        if writer is None:
            raise ValueError(f"formato de saída não suportado: {args.output} (use .html, .epub, .docx ou .pdf)")
        options = _Options(args)
        text, encoding_warning = read_pgn_file(args.entrada)
        result = writer(text, args.output, options)
    except Exception as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return EXIT_ERROR
    warnings = ([encoding_warning] if encoding_warning else []) + list(result.warnings)
    for warning in warnings:
        print(f"aviso: {warning}", file=sys.stderr)
    print(f"{len(result.blocks)} bloco(s) gravado(s) em {args.output}")
    return EXIT_WARNINGS if warnings else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
