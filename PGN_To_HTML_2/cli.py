# -*- coding: utf-8 -*-
"""Linha de comando: PGN -> livro em HTML, EPUB, DOCX ou PDF, sem interface.

    python PGN_To_HTML_2/cli.py partidas.pgn -o livro.html [--style fonte]
        [--title "Meu livro"] [--author "Nome"] [--footer "Texto"] [--inline-limit 120]
        [--exercise-mode book|exercises|both] [--index players|openings|both] [--no-timestamp]
        [--subtitle "Texto"] [--publisher "Editora"] [--cover MODELO] [--cover-image capa.jpg]
    python PGN_To_HTML_2/cli.py --list-covers

A capa (--cover ou --cover-image) exige título e autor.

O formato vem da extensão do arquivo de saída. Os avisos vão para o stderr.
Códigos de saída: 0 sem avisos; 2 com avisos (o livro é gravado mesmo assim);
1 em erro.
"""
import argparse
import os
import sys
from dataclasses import replace

try:
    from . import book_index, chess_diagrams
    from .game_html import INLINE_COMMENT_MAX
    from . import cover
    from .models import BookInfo
    from .converter import convert_pgn, export_book, read_pgn_file
    from .docx_export import write_docx_file
    from .epub_export import write_epub_file
    from .html_export import write_html_bundle
except ImportError:
    import book_index
    import chess_diagrams
    from game_html import INLINE_COMMENT_MAX
    import cover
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
        self.info = BookInfo(title=args.title, author=args.author, footer=args.footer,
                             subtitle=args.subtitle, publisher=args.publisher, index=args.index)
        if args.cover or args.cover_image:
            self.info = replace(self.info, cover=_build_cover(args, self.info))
        self.conversion = {
            "diagram_style": chess_diagrams.normalize_diagram_style(args.style),
            "exercise_mode": args.exercise_mode,
            "inline_comment_max": args.inline_limit,
            "diagram_side": chess_diagrams.DIAGRAM_SIDE_TO_MOVE if args.flip else chess_diagrams.DIAGRAM_SIDE_WHITE,
        }


def _cover_settings(args):
    if args.cover and cover.get_template(args.cover) is None:
        raise ValueError(f"modelo de capa desconhecido: {args.cover} (veja --list-covers)")
    template_id = args.cover or next(t.id for t in cover.list_templates() if t.layout.id == "foto-cheia")
    if args.cover_image:
        problem = cover.check_image(args.cover_image)
        if problem:
            raise ValueError(f"{problem} ({args.cover_image})")
    return cover.CoverSettings(template_id=template_id, image_path=args.cover_image or "")


def _build_cover(args, info):
    errors = cover.cover_errors(info.title, info.author)
    if errors:
        raise ValueError("a capa exige título e autor: " + " ".join(errors.values()))
    try:
        from .cover_raster import build_book_cover
    except ImportError:
        from cover_raster import build_book_cover
    return build_book_cover(_cover_settings(args), info)


def _list_covers():
    for template in cover.list_templates():
        image = " (com imagem)" if template.layout.uses_image else ""
        print(f"{template.id}	{template.name}{image}")
    return EXIT_OK


def build_parser():
    parser = argparse.ArgumentParser(prog="pgn-to-html", description="Converte PGN em livro de xadrez.")
    parser.add_argument("entrada", nargs="?", help="arquivo PGN")
    parser.add_argument("-o", "--output", help="arquivo de saída (.html, .epub, .docx ou .pdf)")
    parser.add_argument("--style", default="classic", help="estilo de diagrama: classic, fonte (a fonte de diagrama padrão; merida também vale) ou font:<arquivo>")
    parser.add_argument("--title", default=BookInfo.title, help="título do livro")
    parser.add_argument("--author", default="", help="autor do livro (metadados do HTML, EPUB, DOCX e PDF)")
    parser.add_argument("--footer", default="", help="texto no fim do livro, antes da data de geração")
    parser.add_argument("--inline-limit", type=int, default=INLINE_COMMENT_MAX, metavar="N",
                        help=f"comentário de até N caracteres fica no parágrafo de lances (padrão {INLINE_COMMENT_MAX}; 0: nunca)")
    parser.add_argument("--exercise-mode", default="book", choices=["book", "exercises", "both"])
    parser.add_argument("--index", default=book_index.NONE, choices=book_index.KINDS,
                        help="índices no fim do livro: players (jogadores), openings (aberturas), both (os dois)")
    parser.add_argument("--flip", action="store_true",
                        help="tabuleiro do lado de quem joga: pretas embaixo quando as pretas jogam "
                             "([%%diag flip] no comentário inverte um diagrama só, com ou sem esta opção)")
    parser.add_argument("--no-timestamp", action="store_true", help="sem data de geração: saída reproduzível")
    parser.add_argument("--subtitle", default="", help="subtítulo do livro (capa e metadados)")
    parser.add_argument("--publisher", default="", help="editora (capa e metadados)")
    parser.add_argument("--cover", default="", metavar="MODELO", help="modelo de capa (veja --list-covers)")
    parser.add_argument("--cover-image", default="", metavar="IMAGEM",
                        help="imagem da capa (PNG, JPEG...); sem --cover, usa o modelo de foto em página inteira")
    parser.add_argument("--list-covers", action="store_true", help="lista os modelos de capa e sai")
    return parser


def _check_output(args):
    """Funcao que grava a saida; recusa formato desconhecido e a saida por cima do PGN de entrada."""
    writer = WRITERS.get(os.path.splitext(args.output)[1].lower())
    if writer is None:
        raise ValueError(f"formato de saída não suportado: {args.output} (use .html, .epub, .docx ou .pdf)")
    if os.path.realpath(args.output) == os.path.realpath(args.entrada):
        raise ValueError(f"a saída é o próprio arquivo de entrada: {args.output}")
    return writer


def _print_anything():
    """O console em cp1252 nao tem todo caractere: escapa em vez de falhar depois de gravar o livro."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")


def main(argv=None):
    _print_anything()
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.list_covers:
        return _list_covers()
    if not args.entrada or not args.output:
        parser.error("informe o arquivo PGN e a saída (-o)")
    try:
        writer = _check_output(args)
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
