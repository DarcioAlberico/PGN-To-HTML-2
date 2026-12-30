# -*- coding: utf-8 -*-
"""Linha de comando: tudo o que o programa faz, sem interface.

    pgn-to-html partidas.pgn -o livro.pdf --title "Meu livro"     (o mesmo que o comando converter)
    pgn-to-html COMANDO ...                                       (pgn-to-html --help lista os comandos)

Com --json, o resultado sai em stdout como um objeto, inclusive o erro: serve para scripts e para uma IA.
Sem ele, os avisos vão para o stderr. Códigos de saída: 0 sem avisos; 2 com avisos (o arquivo é gravado
mesmo assim); 1 em erro.
"""
import argparse
import json
import logging
import os
import sys
import time

try:
    from .version import __version__
    from . import ai_guide, book_batch, book_build, book_project, cli_options, converter, cover, pgn_edit
except ImportError:
    from version import __version__
    import ai_guide
    import book_batch
    import book_build
    import book_project
    import cli_options
    import converter
    import cover
    import pgn_edit

EXIT_OK, EXIT_ERROR, EXIT_WARNINGS = 0, 1, 2
MAX_SHEET = 60  # diagramas numa imagem


# ----------------------------------------------------------------- saida

def _print_json(data):
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _finish(args, report, lines):
    """Mostra o resultado e devolve o codigo de saida: 2 se o relatorio tem avisos."""
    warnings = report.get("warnings", [])
    if args.json:
        _print_json({"ok": True, **report})
    else:
        for warning in warnings:
            print(f"aviso: {warning}", file=sys.stderr)
        for line in lines:
            print(line)
    return EXIT_WARNINGS if warnings else EXIT_OK


def _fail(args, exc):
    if getattr(args, "json", False):
        problems = getattr(exc, "problems", None) or [str(exc)]
        _print_json({"ok": False, "error": {"type": type(exc).__name__, "message": str(exc), "problems": problems}})
    else:
        print(f"erro: {exc}", file=sys.stderr)
    return EXIT_ERROR


def _saved(report):
    return [f"Gravado: {entry['path']}" for entry in report["files"]]


def _progress(args):
    return (lambda message: print(message, file=sys.stderr, flush=True)) if args.verbose else None


# ----------------------------------------------------------------- comandos

def _convert(args):
    return _watch(args) if args.watch else _convert_once(args)


def _watched_files(args):
    """{arquivo: data} do que o livro le; com o projeto quebrado, so o arquivo dado."""
    paths = [args.entrada]
    try:
        paths += book_project.input_paths(cli_options.project_from(args.entrada, args))
    except (ValueError, OSError):
        pass
    return {path: os.path.getmtime(path) for path in paths if os.path.isfile(path)}


def _watch(args, wait=time.sleep):
    """Gera de novo sempre que um arquivo do livro muda, ate Ctrl+C. Erro nao para: o usuario esta editando."""
    code, seen = EXIT_OK, None
    try:
        while True:
            current = _watched_files(args)
            if current != seen:
                seen = current
                try:
                    code = _convert_once(args)
                except Exception as exc:
                    code = _fail(args, exc)
                print("Esperando mudanças (Ctrl+C encerra)...", file=sys.stderr, flush=True)
            wait(1)
    except KeyboardInterrupt:
        return code


def _convert_once(args):
    project = cli_options.project_from(args.entrada, args)
    report = book_build.build_book(project, _progress(args))
    count = report["blocks"]
    return _finish(args, report, [f"{count} bloco(s) gravado(s) em {entry['path']}" for entry in report["files"]])


def _batch(args):
    for option, value in (("--title", args.title), ("--games", args.games), ("--diagram", args.diagrams)):
        if value:
            raise ValueError(f"{option} vale para um livro só; no lote, o título vem do nome de cada arquivo")
    base = book_batch.model_from(book_project.load(args.model)) if args.model else {}
    model = book_project.validate(book_project.merge(base, cli_options.changes_from(args)))
    books = book_batch.plan(book_batch.find_pgns(args.entradas, args.recursive), args.output, args.formats or ["pdf"])
    extra = [path for path in (args.model, *book_project.input_paths(model)) if path and os.path.isfile(path)]
    todo = [(pgn, outputs) for pgn, outputs in books if args.force or not book_batch.is_current([pgn, *extra], outputs)]
    report = {"total": len(books), "skipped": len(books) - len(todo), "warnings": []}
    if args.dry_run:
        report["books"] = [{"pgn": pgn, "output": outputs} for pgn, outputs in todo]
        return _finish(args, report, [f"{pgn} -> {', '.join(outputs)}" for pgn, outputs in todo] + [_batch_total(report)])
    entries = book_batch.build_all(model, todo, args.jobs, lambda message: print(message, file=sys.stderr, flush=True))
    failed = [entry for entry in entries if entry["status"] == book_batch.FAILED]
    report.update(books=entries, failed=len(failed), done=len(entries) - len(failed), warnings=[
        f"{name}: {warning.removeprefix(name + ': ')}" for entry in entries for name in [os.path.basename(entry["pgn"])]
        for warning in entry["warnings"]])
    code = _finish(args, report, [_batch_total(report)])
    return EXIT_ERROR if failed else code


def _batch_total(report):
    if "failed" not in report:
        return f"{len(report['books'])} livro(s) a gerar, {report['skipped']} em dia"
    return (f"{report['done']} livro(s) gerado(s), {report['failed']} com erro, {report['skipped']} em dia "
            "(--force refaz)")


def _new_project(args):
    if not args.output.lower().endswith(".json"):
        raise ValueError(f"o projeto é um arquivo .json: {args.output}")
    if os.path.exists(args.output) and not args.force:
        raise ValueError(f"{args.output} já existe (use --force para trocar)")
    report = book_build.inspect_pgn(args.pgn, limit=0)
    stem = os.path.splitext(os.path.abspath(args.output))[0]
    suggested = {"title": report["suggested_title"], "author": report["suggested_author"]}
    base = {"pgn": os.path.abspath(args.pgn), "output": [stem + ".pdf"],
            "book": {name: value for name, value in suggested.items() if value}}
    project = book_project.validate(book_project.merge(base, cli_options.changes_from(args)))
    saved = book_project.save(project, args.output)
    return _finish(args, {"file": os.path.abspath(args.output), "project": saved, "warnings": report["warnings"]},
                   [f"Gravado: {os.path.abspath(args.output)}"])


def _check_project(args):
    """Confere tambem o que so se sabe abrindo os arquivos: PGN, partidas, capa, CSS e motor."""
    report = book_build.check_project(book_project.load(args.projeto))
    return _finish(args, report, ["Projeto sem problemas." if not report["warnings"] else "Projeto válido, com avisos."])


def _schema(args):
    _print_json(book_project.SCHEMA)
    return EXIT_OK


def _cover(args):
    project = cli_options.project_from(args.entrada, args)
    return _finish(args, *_with_lines(book_build.write_cover(project, args.output, args.print_ready, args.full)))


def _with_lines(report):
    return report, _saved(report)


def _covers(args):
    filters = {"layout_id": args.layout, "palette_id": args.palette, "type_id": args.typography,
               "category": args.category, "query": args.search}
    _check_filters(args)
    names, total = book_build.pick_templates(args.limit, has_image=bool(args.cover_image) or not args.sheet, **filters)
    if not names:
        raise ValueError("nenhum modelo de capa com esses filtros")
    report = {"total": total, "templates": [{"id": name, "name": cover.get_template(name).name} for name in names]}
    if args.sheet:
        sample = {"book": {"title": "Título do livro", "author": "Nome do autor"}}
        project = book_project.merge(sample, cli_options.project_from(args.entrada, args))
        png, notes = book_build.compare_covers(project, names)
        report.update(book_build.save_png(args.sheet, png))
        report["warnings"] = [f"{name}: {note}" for name, found in notes.items() for note in found]
        return _finish(args, report, _saved(report) + names)
    lines = [f"{item['id']}\t{item['name']}" for item in report["templates"]]
    return _finish(args, report, [*lines, f"({len(names)} de {total} modelos)"])


def _check_filters(args):
    for label, value, items in (("--layout", args.layout, cover.LAYOUTS), ("--palette", args.palette, cover.PALETTES),
                                ("--typography", args.typography, cover.TYPEPAIRS)):
        ids = [item.id for item in items]
        if value and value not in ids:
            raise ValueError(f"{label}: valor desconhecido: {value}.{book_project.closest(value, ids)}")


def _preview(args):
    project = cli_options.project_from(args.entrada, args)
    result = book_build.preview_pages(project, args.pages, args.width, args.game)
    os.makedirs(args.output, exist_ok=True)
    files = []
    for number, png in result["pages"]:
        files += book_build.save_png(os.path.join(args.output, f"pagina-{number:03d}.png"), png)["files"]
    report = {"files": files, "total_pages": result["total_pages"], "partial": result["partial"],
              "warnings": result["warnings"]}
    note = f"Prévia só das {book_build.PREVIEW_GAMES} primeiras partidas (escolha outras com --games)."
    return _finish(args, report, _saved(report) + ([note] if report["partial"] else []))


def _inspect(args):
    report = book_build.inspect_pgn(args.pgn, args.search, args.limit)
    lines = [f"Título sugerido: {report['suggested_title']}", f"Autor sugerido: {report['suggested_author'] or '-'}"]
    lines += [f"{game['number']}\t{game['white'] or '?'} – {game['black'] or '?'}\t{game['event']}\t{game['date']}\t"
              f"{game['eco']}\t{game['result']}" for game in report["games"]]
    lines.append(f"{report['total_games']} partida(s), {report['total_issues']} problema(s)")
    if report["suggested_chapters_by"]:
        lines.append(f"Há entradas só de texto no PGN: --chapters-by {report['suggested_chapters_by']} faz delas capítulos.")
    return _finish(args, report, lines)


def _games(args):
    report = book_build.write_games(args.pgns, args.output, args.games or "", args.force, search=args.search,
                                    sort=args.sort, unique=args.unique)
    return _finish(args, report, [f"{report['total_games']} partida(s) em {report['files'][0]['path']}"])


def _read(args):
    """Uma partida: a IA le daqui os comentarios e os numeros dos lances."""
    text, warning = converter.read_pgn_file(args.pgn)
    report = pgn_edit.read_game(text, args.game, limit=sys.maxsize)
    report["warnings"] = ([warning] if warning else []) + report.pop("errors")
    return _finish(args, report, [report["pgn"]])


def _validate(args):
    text, encoding_warning = converter.read_pgn_file(args.pgn)
    issues = converter.validate_pgn(text)
    if args.json:
        entries = [book_build.issue_entry(issue) for issue in issues]
        _print_json({"ok": True, "issues": entries, "warnings": [encoding_warning] if encoding_warning else []})
    else:
        if encoding_warning:
            print(f"aviso: {encoding_warning}", file=sys.stderr)
        print(converter.format_validation_report(issues, max_items=len(issues) or 1))
    return EXIT_WARNINGS if issues or encoding_warning else EXIT_OK


def _diagram(args):
    if bool(args.fen) == bool(args.pgn):
        raise ValueError("informe um FEN ou --pgn (com --game e --move)")
    fen = args.fen or book_build.position_after(args.pgn, args.game, args.move)
    return _finish(args, *_with_lines(book_build.write_diagram(fen, args.output, args.size, args.flip)))


def _diagrams(args):
    """Os diagramas que o livro vai ter: conferir sem procurar pagina por pagina."""
    found = book_build.list_diagrams(cli_options.project_from(args.entrada, args))
    report = {"total": len(found), "diagrams": found}
    if args.sheet and found:
        report.update(book_build.save_png(args.sheet, book_build.diagram_sheet(found[:MAX_SHEET])))
        if len(found) > MAX_SHEET:
            report["warnings"] = [f"A imagem mostra os {MAX_SHEET} primeiros diagramas; escolha outros com --games."]
    lines = [f"{item['game']}\t{item['white']} – {item['black']}\t{item['move']}\t{item['fen']}" for item in found]
    return _finish(args, report, [*lines, f"{len(found)} diagrama(s)"] + (_saved(report) if "files" in report else []))


def _options(args):
    found = book_build.options(args.secao, args.theme)
    if args.json:
        return _finish(args, {"options": found}, [])
    for section, items in found.items():
        print(f"[{section}]")
        pairs = items.items() if isinstance(items, dict) else [_option_line(item) for item in items]
        for name, label in pairs:
            print(f"  {name}\t{label}" if label else f"  {name}")
    return EXIT_OK


def _option_line(item):
    return (item, "") if isinstance(item, str) else (item["id"], item["name"])


def _css(args):
    project = cli_options.project_from(args.entrada, args)
    css = book_build.book_css(project)
    if not args.output:
        print(css)
        return EXIT_OK
    return _finish(args, *_with_lines({**book_build.save_text(args.output, css), "warnings": book_build.css_notes(css)}))


def _guide(args):
    print(ai_guide.full_guide())
    return EXIT_OK


def _serve(args):
    try:
        from . import mcp_server
    except ImportError:
        import mcp_server
    return mcp_server.serve(args.root or [os.getcwd()], args.engine)


def _list_covers():
    for template in cover.list_templates():
        image = " (com imagem)" if template.layout.uses_image else ""
        print(f"{template.id}	{template.name}{image}")
    return EXIT_OK


# ----------------------------------------------------------------- argumentos

def _positive(text):
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("use um número maior que zero")
    return value


def _add_all_options(parser):
    for add in (cli_options.add_info_options, cli_options.add_layout_options, cli_options.add_content_options,
                cli_options.add_cover_options):
        add(parser)


def _parser_convert(add):
    parser = add("converter", _convert, "gera o livro a partir de um PGN ou de um projeto (.json)")
    parser.add_argument("entrada", help="arquivo PGN ou projeto .json")
    parser.add_argument("-o", "--output", dest="books", action="append", metavar="ARQUIVO",
                        help="arquivo de saída (.html, .epub, .docx ou .pdf); repita para gravar vários formatos")
    parser.add_argument("-v", "--verbose", action="store_true", help="mostra o andamento no stderr")
    parser.add_argument("--watch", action="store_true",
                        help="gera de novo sempre que o PGN, o projeto, o CSS ou a capa mudar (Ctrl+C encerra)")
    _add_all_options(parser)


def _parser_batch(add):
    parser = add("lote", _batch, "gera um livro para cada PGN de uma pasta, vários ao mesmo tempo")
    parser.add_argument("entradas", nargs="+", metavar="PGN|PASTA", help="pastas, arquivos ou padrões (livros/*.pgn)")
    parser.add_argument("-o", "--output", required=True, metavar="PASTA", help="pasta dos livros")
    parser.add_argument("--format", dest="formats", action="append", choices=["pdf", "epub", "docx", "html"],
                        help="formato (padrão pdf); repita para vários")
    parser.add_argument("-r", "--recursive", action="store_true", help="entra nas subpastas e as repete na saída")
    parser.add_argument("--model", metavar="PROJETO", help="projeto .json com a diagramação e a capa de todos")
    parser.add_argument("-j", "--jobs", type=_positive, default=book_batch.default_jobs(), metavar="N",
                        help="livros ao mesmo tempo (padrão %(default)s)")
    parser.add_argument("--force", action="store_true", help="refaz também os livros mais novos que o PGN")
    parser.add_argument("--dry-run", action="store_true", help="só mostra o que seria gerado")
    parser.epilog = ("Título e autor vêm do nome do arquivo ('Autor - Título.pgn') ou do anotador; --author vale para os "
                     "que não têm. --cover auto dá uma capa diferente a cada livro. Mudou só as opções? Use --force.")
    _add_all_options(parser)


def _parser_project(add):
    parser = add("projeto", None, "cria, confere e descreve o arquivo de projeto do livro")
    actions = parser.add_subparsers(dest="acao", required=True, metavar="AÇÃO")
    new = _command(actions, "novo", _new_project, "cria um projeto a partir de um PGN e das opções dadas")
    new.add_argument("pgn", help="arquivo PGN")
    new.add_argument("-o", "--output", required=True, metavar="PROJETO", help="arquivo .json a criar")
    new.add_argument("--book", dest="books", action="append", metavar="ARQUIVO",
                     help="livro que o projeto vai gerar; repita para vários (padrão: PDF com o nome do projeto)")
    new.add_argument("--force", action="store_true", help="troca o arquivo se ele já existe")
    _add_all_options(new)
    check = _command(actions, "validar", _check_project, "confere o projeto sem gravar nada")
    check.add_argument("projeto", help="arquivo .json")
    _command(actions, "esquema", _schema, "mostra o JSON Schema do projeto")


def _parser_covers(add):
    parser = add("capa", _cover, "grava só a capa, em PNG, SVG ou PDF")
    parser.add_argument("entrada", nargs="?", help="projeto .json (opcional)")
    parser.add_argument("-o", "--output", required=True, metavar="ARQUIVO", help="capa .png, .svg ou .pdf")
    parser.add_argument("--full", action="store_true", help="capa completa: contracapa, lombada e capa")
    parser.add_argument("--print", dest="print_ready", action="store_true",
                        help="PDF/X-1a em CMYK com sangria e marcas de corte (precisa do DesignCraft)")
    cli_options.add_page_size_option(parser)
    cli_options.add_info_options(parser)
    cli_options.add_cover_options(parser)

    parser = add("capas", _covers, "procura modelos de capa e os compara numa imagem")
    parser.add_argument("entrada", nargs="?", help="projeto .json, para usar o título e o autor dele (opcional)")
    parser.add_argument("--layout", default="", metavar="ESTILO", help="só este estilo")
    parser.add_argument("--palette", default="", metavar="PALETA", help="só esta paleta")
    parser.add_argument("--typography", default="", metavar="TIPOGRAFIA", help="só esta tipografia")
    parser.add_argument("--category", default="", choices=[key for key, _label in cover.CATEGORIES],
                        help="só esta categoria")
    parser.add_argument("--search", default="", metavar="TEXTO", help="palavras no nome do modelo")
    parser.add_argument("-n", "--limit", type=_positive, default=12, metavar="N", help="quantos modelos (padrão 12)")
    parser.add_argument("--sheet", metavar="IMAGEM.png", help="grava uma imagem com as capas lado a lado")
    cli_options.add_info_options(parser)
    cli_options.add_cover_options(parser)


def _parser_preview(add):
    parser = add("previa", _preview, "grava páginas do livro em PNG, para conferir a diagramação")
    parser.add_argument("entrada", help="arquivo PGN ou projeto .json")
    parser.add_argument("-o", "--output", required=True, metavar="PASTA", help="pasta das imagens")
    parser.add_argument("--pages", default="1-3", metavar="N-M,N", help="páginas (padrão 1-3)")
    parser.add_argument("--game", type=_positive, metavar="N",
                        help="só esta partida; --pages conta a partir da página em que ela começa")
    parser.add_argument("--width", type=_positive, default=900, metavar="PX", help="largura da imagem (padrão 900)")
    _add_all_options(parser)


def _parser_diagrams(add):
    parser = add("diagramas", _diagrams, "lista os diagramas que o livro vai ter e os mostra numa imagem")
    parser.add_argument("entrada", help="arquivo PGN ou projeto .json")
    parser.add_argument("--sheet", metavar="IMAGEM.png", help="grava uma imagem com os diagramas lado a lado")
    _add_all_options(parser)


def _parser_pgn(add):
    parser = add("analisar", _inspect, "lista as partidas e os problemas de um PGN")
    parser.add_argument("pgn", help="arquivo PGN")
    parser.add_argument("--search", default="", metavar="TEXTO", help="palavras em jogador, evento, ECO ou resultado")
    parser.add_argument("-n", "--limit", type=_positive, default=50, metavar="N", help="quantas partidas mostrar")

    parser = add("ler", _read, "mostra uma partida do PGN, com comentários e variantes")
    parser.add_argument("pgn", help="arquivo PGN")
    parser.add_argument("--game", type=_positive, default=1, metavar="N", help="número da partida (padrão 1)")

    parser = add("partidas", _games, "escolhe, junta e ordena partidas de um ou mais PGN num PGN novo")
    parser.add_argument("pgns", nargs="+", metavar="PGN", help="arquivos de origem (não são alterados)")
    parser.add_argument("-o", "--output", required=True, metavar="ARQUIVO.pgn", help="PGN a criar")
    parser.add_argument("--games", metavar="N-M,N", help="só estas; a numeração segue de um arquivo para o outro")
    parser.add_argument("--search", default="", metavar="TEXTO", help="palavras em jogador, evento, ECO ou resultado")
    parser.add_argument("--sort", default="", choices=pgn_edit.SORTS, help="ordena (padrão: a ordem dos arquivos)")
    parser.add_argument("--unique", action="store_true",
                        help="tira as repetidas (mesmos jogadores e lances); fica a mais comentada")
    parser.add_argument("--force", action="store_true", help="troca o arquivo se ele já existe")

    parser = add("validar", _validate, "relatório completo dos problemas de um PGN")
    parser.add_argument("pgn", help="arquivo PGN")

    parser = add("diagrama", _diagram, "grava o diagrama de uma posição em PNG ou SVG")
    parser.add_argument("fen", nargs="?", help="posição em FEN, entre aspas")
    parser.add_argument("--pgn", help="tira a posição de uma partida deste arquivo")
    parser.add_argument("--game", type=_positive, default=1, metavar="N", help="número da partida (padrão 1)")
    parser.add_argument("--move", default="", metavar="N", help="posição depois do lance 17 (brancas) ou 17... "
                        "(pretas); sem isto, a final")
    parser.add_argument("-o", "--output", required=True, metavar="ARQUIVO", help="diagrama .png ou .svg")
    parser.add_argument("--size", type=_positive, default=600, metavar="PX", help="lado da imagem (padrão 600)")
    parser.add_argument("--flip", action="store_true", help="pretas embaixo")


def _parser_design(add):
    parser = add("opcoes", _options, "lista temas, estilos de capa, paletas, variáveis e o mais que se escolhe")
    parser.add_argument("secao", nargs="?", default="", help="só esta seção: " + ", ".join(book_build.OPTIONS))
    parser.add_argument("--theme", default="", metavar="TEMA", help="tema de que mostrar as variáveis")

    parser = add("css", _css, "mostra ou grava o CSS final do livro")
    parser.add_argument("entrada", nargs="?", help="projeto .json (opcional)")
    parser.add_argument("-o", "--output", metavar="ARQUIVO.css", help="grava em vez de mostrar")
    cli_options.add_layout_options(parser)


def _parser_ai(add):
    add("guia", _guide, "explica a uma IA (ou a você) como criar capas e diagramação")
    parser = add("mcp", _serve, "servidor MCP: uma IA usa o programa como ferramenta (stdio)")
    parser.add_argument("--root", action="append", metavar="PASTA",
                        help="pasta em que a IA pode ler e gravar; repita para várias (padrão: a pasta atual)")
    parser.add_argument("--engine", default="", metavar="EXECUTÁVEL", help="motor UCI que a IA pode usar na análise")


def _command(subparsers, name, action, summary):
    parser = subparsers.add_parser(name, help=summary, description=summary[0].upper() + summary[1:] + ".")
    parser.add_argument("--json", action="store_true", help="resultado em JSON no stdout")
    parser.set_defaults(action=action)
    return parser


def build_parser():
    parser = argparse.ArgumentParser(
        prog="pgn-to-html", description="Converte PGN em livro de xadrez, com capa e diagramação.",
        epilog="Forma curta: pgn-to-html partidas.pgn -o livro.pdf [opções do comando converter]. "
               "pgn-to-html COMANDO --help mostra as opções de cada comando.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--list-covers", action="store_true", help="lista todos os modelos de capa e sai")
    subparsers = parser.add_subparsers(dest="comando", metavar="COMANDO")

    def add(name, action, summary):
        return _command(subparsers, name, action, summary)

    for group in (_parser_convert, _parser_batch, _parser_project, _parser_covers, _parser_preview, _parser_diagrams, _parser_pgn, _parser_design,
                  _parser_ai):
        group(add)
    parser.commands = tuple(subparsers.choices)
    return parser


def _arguments(parser, argv):
    """argv com o comando: a forma curta (PGN direto) e o comando converter."""
    general = ("-h", "--help", "--version", "--list-covers")
    if not argv or argv[0] in parser.commands or argv[0] in general:
        return argv or ["--help"]
    return ["--list-covers"] if "--list-covers" in argv else ["converter", *argv]


def _print_anything():
    """O console em cp1252 nao tem todo caractere: escapa em vez de falhar depois de gravar o livro.

    Num pipe (script, IA) a saida e UTF-8, que e o que quem le JSON espera."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace", **({} if stream.isatty() else {"encoding": "utf-8"}))


def main(argv=None):
    _print_anything()
    logging.getLogger("chess.pgn").setLevel(logging.CRITICAL)  # os erros do PGN ja saem como avisos nossos
    parser = build_parser()
    args = parser.parse_args(_arguments(parser, list(sys.argv[1:] if argv is None else argv)))
    if args.list_covers:
        return _list_covers()
    if args.comando == "converter" and not args.books and not args.entrada.lower().endswith(".json"):
        parser.error("informe o arquivo PGN e a saída (-o)")
    try:
        return args.action(args)
    except Exception as exc:
        return _fail(args, exc)


if __name__ == "__main__":
    sys.exit(main())
