# -*- coding: utf-8 -*-
"""O que o programa faz, sem janela: gerar livro e capa, previa em imagem, analise do PGN e opcoes.

Cada funcao recebe um projeto (book_project, com caminhos absolutos) e devolve dados simples: a linha
de comando e o servidor MCP so formatam. Erro do usuario sai como ValueError (ou ProjectError).
"""
import os
import re
import shutil
import tempfile
import zlib

import chess
import chess.pgn
import chess.svg

try:
    from . import auto_diagrams, book_project, book_suggest, chapter_plan, chapters, chess_diagrams, converter, cover
    from . import cover_spread, cover_svg, css_vars
    from . import games_filter, html_export, pgn_edit, theme_presets
    from .book_project import ProjectError, closest
    from .game_html import INLINE_COMMENT_MAX
    from .page_size import PAGE_SIZES
    from .models import BookInfo
    from .safe_write import ensure_folder, write_bytes, write_text
except ImportError:
    import auto_diagrams
    import book_project
    import book_suggest
    import chapter_plan
    import chapters
    import chess_diagrams
    import converter
    import cover
    import cover_spread
    import cover_svg
    import css_vars
    import games_filter
    import html_export
    import pgn_edit
    import theme_presets
    from book_project import ProjectError, closest
    from game_html import INLINE_COMMENT_MAX
    from page_size import PAGE_SIZES
    from models import BookInfo
    from safe_write import ensure_folder, write_bytes, write_text

# Nome no projeto -> campo de cover.CoverSettings (os outros tem o mesmo nome).
_COVER_FIELDS = {"template": "template_id", "image": "image_path", "title_font": "title_family"}
PHOTO_LAYOUT = "foto-cheia"  # so com a imagem, sem modelo
PREVIEW_GAMES = 3
AUTO_TEMPLATE = "auto"


# ----------------------------------------------------------------- capa

def resolve_template(name):
    """Id completo de um modelo a partir de 'estilo', 'estilo.paleta' ou do id inteiro."""
    template = cover.get_template(name)
    if template:
        return template.id
    layout, _dot, palette = name.partition(".")
    found = cover.filter_templates(cover.list_templates(), layout_id=layout, palette_id=palette) if layout else []
    if found:
        return found[0].id
    layouts = [item.id for item in cover.LAYOUTS]
    if layout in layouts:  # o estilo existe: o erro esta na paleta ou na tipografia
        tail = palette.partition(".")[0]
        hint = closest(tail, [item.id for item in cover.PALETTES])
    else:
        hint = closest(layout, layouts)
    raise ProjectError([f"cover.template: modelo de capa desconhecido: {name}.{hint} "
                        "(veja: pgn-to-html capas ou --list-covers)"])


def auto_template(project):
    """Modelo escolhido pelo titulo e autor: o mesmo livro sai sempre igual, e livros diferentes variam."""
    has_image = bool(project.get("cover", {}).get("image"))
    pool = [template.id for template in cover.list_templates()
            if template.layout.uses_image == has_image and not template.layout.uses_position]
    book = project.get("book", {})
    return pool[zlib.crc32(f"{book.get('title')}|{book.get('author')}".encode()) % len(pool)]


def cover_settings(project):
    """cover.CoverSettings do projeto; o que from_dict trocaria pelo padrao em silencio vira erro."""
    data = {_COVER_FIELDS.get(name, name): value for name, value in project.get("cover", {}).items() if name != "svg"}
    problems = []
    if data.get("image_path"):
        problem = cover.check_image(data["image_path"])
        problems += [f"cover.image: {problem} ({data['image_path']})"] if problem else []
    if data.get("position") and cover.read_position(data["position"]) is None:
        problems.append(f"cover.position: FEN inválido: {data['position']!r}.")
    if data.get("isbn"):
        problem = cover_spread.normalize_isbn(data["isbn"])[1]
        problems += [f"cover.isbn: {problem}"] if problem else []
    if problems:
        raise ProjectError(problems)
    if data.get("template_id") == AUTO_TEMPLATE:
        data["template_id"] = auto_template(project)
    data["template_id"] = resolve_template(data.get("template_id") or (
        PHOTO_LAYOUT if data.get("image_path") else cover.default_template_id()))
    return cover.CoverSettings.from_dict(data)


def book_info(project):
    return BookInfo(**project.get("book", {}))


def _cover_text(project):
    book = project.get("book", {})
    errors = cover.cover_errors(book.get("title") or BookInfo.title, book.get("author"))
    if errors:
        raise ProjectError(["a capa exige título e autor: " + " ".join(errors.values())])
    return cover.CoverText.from_info(book_info(project))


def _read_text(path):
    with open(path, encoding="utf-8-sig") as file_obj:
        return file_obj.read()


def draw_cover(project):
    """(SVG da capa, avisos). A capa do modelo ou, com cover.svg, a desenhada pelo usuario."""
    try:
        from . import cover_raster
    except ImportError:
        import cover_raster

    cover_raster._ensure_gui_app()  # a quebra de linhas mede com a fonte de verdade
    text, settings = _cover_text(project), cover_settings(project)
    own = project.get("cover", {}).get("svg")
    if own:
        source = own if book_project.is_inline_svg(own) else _read_text(own)
        composed = cover_svg.compose(source, text, settings.image_path, (settings.focus_x, settings.focus_y))
        svg, notes = composed.svg, composed.notes
    else:
        svg, notes = cover.render_cover_svg(settings, text), _template_notes(settings)
    return svg, notes + _contrast_notes(cover_raster.text_contrasts(svg))


def _template_notes(settings):
    """Opcoes que o estilo escolhido ignora."""
    layout = cover.get_template(settings.template_id).layout
    notes = []
    if layout.uses_image and not settings.image_path:
        notes.append(f"O estilo {layout.id} é de foto: sem cover.image, sai um fundo de exemplo.")
    if settings.image_path and not layout.uses_image:
        notes.append(f"O estilo {layout.id} não usa imagem; os de foto começam por foto- (e capa-propria).")
    if settings.position and not layout.uses_position:
        notes.append(f"O estilo {layout.id} não mostra posição; cover.position foi ignorado.")
    return notes


def _contrast_notes(contrasts):
    return [f'Contraste baixo em "{text[:60]}": {ratio}:1 (mínimo {minimum}:1).'
            for text, ratio, minimum in contrasts if ratio < minimum]


def cover_design(project):
    """De onde vem a capa: 'svg' (desenho proprio) ou o id do modelo do catalogo."""
    return "svg" if project.get("cover", {}).get("svg") else cover_settings(project).template_id


def cover_png(project, width=800):
    """(PNG da capa, avisos)."""
    try:
        from .cover_raster import svg_to_png_bytes
    except ImportError:
        from cover_raster import svg_to_png_bytes
    svg, notes = draw_cover(project)
    return svg_to_png_bytes(svg, width), notes


def write_cover(project, path, print_ready=False, full=False):
    """Grava a capa: .png, .svg ou .pdf. full: contracapa, lombada e capa; print_ready: PDF/X-1a."""
    try:
        from . import cover_print, cover_raster
    except ImportError:
        import cover_print
        import cover_raster

    if print_ready and not path.lower().endswith(".pdf"):
        raise ValueError(f"a capa para gráfica é um .pdf: {path}")
    svg, notes = draw_cover(project)
    info, spread = book_info(project), None
    if full:
        own = svg if project.get("cover", {}).get("svg") else ""
        spread = cover_raster.build_spread(cover_settings(project), _cover_text(project), front_svg=own,
                                           page_size=info.page_size)
        svg = spread.svg
        notes += ["A sinopse não coube inteira na contracapa."] if spread.overflow else []
    ensure_folder(path)
    if print_ready:
        cover_print.write_print_pdf(svg, path, info.title, info.author, spread=spread, page_size=info.page_size)
    elif spread and path.lower().endswith(".pdf"):
        cover_raster.write_spread_pdf(spread, path, info.title)
    else:
        cover_raster.write_cover_file(svg, path, info.title, PAGE_SIZES[info.page_size].size_mm)
    report = {"files": [_file_entry(path)], "warnings": notes, "design": cover_design(project)}
    if spread:
        report["spine_mm"] = spread.spine_mm
    return report


def pick_templates(count, has_image=False, **filters):
    """Ids de modelos variados que passam nos filtros (estilo, paleta, tipografia, categoria, busca)."""
    found = [template for template in cover.filter_templates(cover.list_templates(), **filters)
             if has_image or filters.get("image_only") or not template.layout.uses_image]
    step = max(1, len(found) // count) if filters.get("layout_id") else 1  # um estilo so: varia as cores
    return [template.id for template in found[::step][:count]], len(found)


def compare_covers(project, templates, width=360):
    """(PNG com as capas lado a lado, avisos por modelo)."""
    try:
        from . import page_images
    except ImportError:
        import page_images
    items, notes = [], {}
    for name in templates:
        variant = book_project.merge(project, {"cover": {"template": name}})
        variant["cover"].pop("svg", None)
        template_id = resolve_template(name)
        png, found = cover_png(variant, width)
        items.append((template_id, png))
        if found:
            notes[template_id] = found
    return page_images.contact_sheet(items, width=width), notes


# ----------------------------------------------------------------- diagramacao (CSS)

def _variable_name(name):
    name = name if name.startswith("--") else "--" + name
    return name if name.startswith("--book-") else "--book-" + name[2:]


def theme_css(layout, diagram_style):
    preset = theme_presets.join_preset(layout.get("theme", "classic"), layout.get("comments", "boxed"))
    return html_export.build_css(diagram_style=diagram_style, preset=preset)


def _custom_variables(variables, known):
    """Regra :root com as variaveis do projeto; nome desconhecido ou valor que quebra o CSS e erro."""
    problems, lines = [], []
    for name, value in variables.items():
        full_name = _variable_name(name)
        if full_name not in known:
            short = [item.removeprefix("--book-") for item in known]
            problems.append(f"layout.variables: variável desconhecida: {name}."
                            f"{closest(full_name.removeprefix('--book-'), short)}")
        elif not value.strip() or re.search(r"[;{}<>]", value):
            problems.append(f"layout.variables.{name}: valor inválido: {value!r}.")
        lines.append(f"    {full_name}: {value};")
    if problems:
        raise ProjectError(problems)
    return ":root {\n" + "\n".join(lines) + "\n}\n" if lines else ""


def book_css(project):
    """CSS do livro: tema, variaveis do projeto, modo escuro do leitor e as regras do usuario."""
    layout = project.get("layout", {})
    css = theme_css(layout, chess_diagrams.normalize_diagram_style(layout.get("diagram_style")))
    custom = _custom_variables(layout.get("variables", {}), css_vars.root_variables(css))
    dark = layout.get("dark_adapt") and layout.get("theme") != html_export.NIGHT_THEME
    own = [_read_text(layout["css_file"])] if layout.get("css_file") else []
    own += [layout["css"]] if layout.get("css") else []
    # O modo escuro vem depois das variaveis: com cores do projeto, o leitor no escuro ainda ve o Noturno.
    parts = [css, custom, html_export.dark_adapt_css() if dark else "", *own]
    css = "\n".join(part for part in parts if part)
    if re.search(r"</\s*style", css, re.IGNORECASE):
        raise ProjectError(["layout.css: não pode ter </style>."])
    return css


def _hex_color(value):
    value = (value or "").strip()
    if re.fullmatch(r"#[0-9A-Fa-f]{3}", value):
        value = "#" + "".join(char * 2 for char in value[1:])
    return value if cover.is_color(value) else ""


# (texto, fundo): pares que o leitor le em texto corrido. Fundo transparente = o da pagina.
_READ_PAIRS = (("ink", "bg"), ("muted", "bg"), ("caption", "bg"), ("ink", "comment-bg"), ("ink", "variant-bg"),
               ("ink", "exercise-bg"))


def css_notes(css):
    """Avisos de contraste das variaveis de cor (so as escritas em hexadecimal)."""
    variables = css_vars.root_variables(css)
    page = _hex_color(variables.get("--book-bg"))
    notes = []
    for ink_name, bg_name in _READ_PAIRS:
        ink = _hex_color(variables.get(f"--book-{ink_name}"))
        background = _hex_color(variables.get(f"--book-{bg_name}")) or page
        if ink and background and cover.contrast(ink, background) < 4.5:
            notes.append(f"Contraste baixo entre {ink_name} ({ink}) e {bg_name} ({background}): "
                         f"{cover.contrast(ink, background):.1f}:1 (mínimo 4.5:1).")
    return notes


# ----------------------------------------------------------------- livro

def _source_text(project):
    if not project.get("pgn"):
        raise ProjectError(["pgn: informe o arquivo PGN."])
    text, warning = converter.read_pgn_file(project["pgn"])
    return pgn_edit.annotate(text, project.get("content", {}).get("notes")), warning


def _selected_games(content, text):
    """Numeros das partidas pedidas (games e search juntos), ou None para todas."""
    if not (content.get("games") or content.get("search")):
        return None
    summaries = converter.scan_pgn_headers(text)
    if content.get("search"):
        summaries = games_filter.filter_games(summaries, content["search"])
        if not summaries:
            raise ProjectError([f"content.search: nenhuma partida com {content['search']!r}."])
    found = {summary.index for summary in summaries}
    if not content.get("games"):
        return found
    wanted = book_project.parse_numbers(content["games"], "content.games")
    missing = [number for number in wanted if number not in found]
    if missing:
        raise ProjectError([f"content.games: partida {missing[0]} não encontrada (há {len(found)} para escolher)."])
    return set(wanted)


def _book_text(project, text):
    """(texto com os diagramas automaticos, partidas escolhidas ou None)."""
    content = project.get("content", {})
    selected = _selected_games(content, text)
    if content.get("auto_diagrams"):
        text = auto_diagrams.add(text, content["auto_diagrams"], selected)
    return text, selected


def list_diagrams(project):
    """Diagramas que o livro vai ter: {"game", "white", "black", "move", "fen", "flip"}; move "0" e o inicio."""
    text, selected = _book_text(project, _source_text(project)[0])
    selected = chapter_plan.plan(project.get("content", {}), text, selected)[1]
    to_move = project.get("layout", {}).get("flip", False)
    found = []
    for entry in converter.parse_book(text).entries:
        game = entry.game
        if (selected is not None and entry.index not in selected) or not hasattr(game, "moves"):
            continue
        # A posicao de uma partida que comeca de um FEN e sempre desenhada.
        start = game.initial_fen if game.wants_initial_diagram else game.headers.get("FEN")
        spots = [("0", start, game.initial_diagram_flipped)] if start else []
        spots += [(f"{move.move_number}{'.' if move.white else '...'}{move.san}", move.fen_after, move.diagram_flipped)
                  for move in game.moves if move.wants_diagram]
        found += [{"game": entry.index, "white": game.headers.get("White") or "?", "black": game.headers.get("Black") or "?",
                   "move": move, "fen": fen, "flip": flip != (to_move and fen.split()[1] == "b")}
                  for move, fen, flip in spots]
    return found


def diagram_sheet(diagrams, width=280):
    """PNG com os diagramas de list_diagrams lado a lado."""
    try:
        from . import page_images
    except ImportError:
        import page_images
    items = []
    for item in diagrams:
        svg = chess.svg.board(chess.Board(item["fen"]), size=width, flipped=item["flip"])
        players = "-".join(re.split(r"[,\s]", item[side].strip())[0][:10] for side in ("white", "black"))
        items.append((f"{item['game']} {players} {item['move']}", diagram_png(svg, width)))
    return page_images.contact_sheet(items, width=width)


def find_engine(path):
    """Executavel do motor: o caminho dado ou um nome no PATH."""
    found = path if os.path.isfile(path) else shutil.which(path)
    if not found:
        raise ProjectError([f"engine.path: motor não encontrado: {path}"])
    return found


def _convert_options(project):
    layout, content, engine = (project.get(name, {}) for name in ("layout", "content", "engine"))
    if engine and not engine.get("path"):
        raise ProjectError(["engine.path: informe o executável do motor."])
    analysis = {"engine_path": find_engine(engine["path"]), "engine_depth": engine.get("depth", 12),
                "include_engine_analysis": True} if engine else {}
    return {
        "diagram_style": chess_diagrams.normalize_diagram_style(layout.get("diagram_style")),
        "exercise_mode": content.get("mode", "book"),
        "inline_comment_max": content.get("inline_limit", INLINE_COMMENT_MAX),
        "diagram_side": chess_diagrams.DIAGRAM_SIDE_TO_MOVE if layout.get("flip") else chess_diagrams.DIAGRAM_SIDE_WHITE,
        **analysis,
    }


def _write_html(path, result, css, info, timestamp):
    """HTML com Diagrams/ e Fonts/ ao lado (a conversao foi feita numa pasta temporaria)."""
    ensure_folder(path)
    folder = os.path.join(os.path.dirname(path), "Diagrams")
    if result.diagram_assets:
        os.makedirs(folder, exist_ok=True)
    for asset in result.diagram_assets:
        for source in (asset.svg_path, asset.png_path):
            if source and os.path.isfile(source):
                shutil.copyfile(source, os.path.join(folder, os.path.basename(source)))
    html_export.write_html_bundle(path, result, timestamp=timestamp, info=info, css_text=css)


def _write_epub(path, result, css, info, timestamp):
    try:
        from .epub_export import write_epub_file
    except ImportError:
        from epub_export import write_epub_file
    write_epub_file(path, result, css_text=css, info=info, timestamp=timestamp)


def _write_docx(path, result, css, info, timestamp):
    try:
        from .docx_export import write_docx_file
    except ImportError:
        from docx_export import write_docx_file
    write_docx_file(path, result, timestamp=timestamp, info=info)


def _write_pdf(path, result, css, info, timestamp):
    try:
        from .pdf_export import write_pdf_file
    except ImportError:
        from pdf_export import write_pdf_file
    write_pdf_file(path, result, css_text=css, info=info, timestamp=timestamp)


WRITERS = {".html": _write_html, ".htm": _write_html, ".docx": _write_docx, ".epub": _write_epub, ".pdf": _write_pdf}


def _extension(path):
    return os.path.splitext(path)[1].lower()


def _file_entry(path):
    return {"path": os.path.abspath(path), "format": _extension(path)[1:], "bytes": os.path.getsize(path)}


def _finished_info(project, notes):
    """BookInfo com a capa pronta, se o projeto pede uma."""
    info = book_info(project)
    if "cover" not in project:
        return info
    try:
        from .cover_raster import book_cover_from_svg
    except ImportError:
        from cover_raster import book_cover_from_svg
    svg, cover_notes = draw_cover(project)
    notes += cover_notes
    return BookInfo(**{**project.get("book", {}), "cover": book_cover_from_svg(svg, _cover_text(project))})


def build_book(project, progress=None):
    """Grava cada saida do projeto. A conversao (e a analise com motor) e feita uma vez so."""
    book_project.validate(project)
    outputs = project.get("output") or []
    if not outputs:
        raise ProjectError(["output: informe ao menos um arquivo de saída."])
    text, encoding_warning = _source_text(project)
    notes = [encoding_warning] if encoding_warning else []
    options, css = _convert_options(project), book_css(project)
    layout, timestamp = project.get("layout", {}), project.get("timestamp", True)
    if layout.get("variables"):
        notes += css_notes(css)
    if any(_extension(path) == ".docx" for path in outputs) and _styled(layout):
        notes.append("O DOCX não usa tema, variáveis nem CSS: sai com a formatação própria dele.")
    text, selected = _book_text(project, text)
    planned, selected, chapter_notes = chapter_plan.plan(project.get("content", {}), text, selected)
    notes += chapter_notes
    info = _finished_info(project, notes)
    with tempfile.TemporaryDirectory(prefix="pgn_livro_") as folder:
        result = converter.convert_pgn(text, output_dir=folder, selected_game_indexes=selected,
                                       progress_callback=progress, **options)
        chapters.insert(result, planned)
        if planned and not selected and selected is not None:
            result.warnings.clear()  # so capitulos: "nenhuma partida selecionada" nao e problema aqui
        for path in outputs:
            if progress:
                progress(f"Gravando {path}...")
            WRITERS[_extension(path)](os.path.abspath(path), result, css, info, timestamp)
    return {
        "files": [_file_entry(path) for path in outputs],
        "blocks": len(result.blocks),
        "chapters": sum(map(chapters.is_chapter, result.blocks)),
        "games": len(result.summaries),
        "invalid_games": result.invalid_games,
        "diagrams": sum(block.count('<figure class="diagram') for block in result.blocks),
        "exercises": len(result.exercises),
        "warnings": notes + list(result.warnings),
    }


def _styled(layout):
    return any(layout.get(name) for name in ("variables", "css", "css_file")) or any(
        layout.get(name, default) != default for name, default in (("theme", "classic"), ("comments", "boxed")))


def _anchor_pages(path):
    try:
        from .pdf_export import anchor_pages
    except ImportError:
        from pdf_export import anchor_pages
    return anchor_pages(path)


def preview_pages(project, pages="1-3", width=900, game=None):
    """Paginas do livro como no PDF: {"pages": [(numero, PNG)], "total_pages", "partial", "warnings"}.

    Sem content.games, so as primeiras partidas: conferir a diagramacao nao precisa do livro inteiro.
    game: so essa partida, e `pages` conta a partir da pagina em que ela comeca."""
    try:
        from . import page_images
    except ImportError:
        import page_images
    wanted = book_project.parse_numbers(pages, "pages")
    content, partial = project.get("content", {}), False
    if game:
        project = {**project, "content": {
            **content, "games": str(game), "search": "",
            "chapters": [item for item in content.get("chapters", []) if item.get("before") == game]}}
    elif not (content.get("games") or content.get("search")):
        count = len(converter.scan_pgn_headers(_source_text(project)[0]))
        partial = count > PREVIEW_GAMES
        if partial:
            project = book_project.merge(project, {"content": {"games": f"1-{PREVIEW_GAMES}"}})
    with tempfile.TemporaryDirectory(prefix="pgn_previa_") as folder:
        path = os.path.join(folder, "previa.pdf")
        report = build_book({**project, "output": [path]})
        if game:
            before = min(_anchor_pages(path).values(), default=1) - 1
            wanted = [number + before for number in wanted]
        images, total = page_images.pdf_pages(path, wanted, width)
    if not images:
        raise ProjectError([f"pages: o livro tem {total} página(s)."])
    return {"pages": images, "total_pages": total, "partial": partial, "warnings": report["warnings"]}


# ----------------------------------------------------------------- PGN

def issue_entry(issue):
    return {"game": issue.game_index, "line": issue.line, "severity": issue.severity, "message": issue.message}


def inspect_pgn(path, search="", limit=50):
    """Partidas, problemas e sugestao de titulo e autor de um PGN."""
    text, encoding_warning = converter.read_pgn_file(path)
    games = games_filter.filter_games(converter.scan_pgn_headers(text), search)
    issues = converter.validate_pgn(text)
    title, author = book_suggest.suggest(path, text)
    return {
        "file": os.path.abspath(path),
        "suggested_title": title or "", "suggested_author": author or "",
        "suggested_chapters_by": chapter_plan.TITLES if chapter_plan.has_titles(text) else "",
        "total_games": len(games),
        "games": [game_entry(game) for game in games[:limit]],
        "total_issues": len(issues),
        "issues": [issue_entry(issue) for issue in issues[:limit]],
        "warnings": [encoding_warning] if encoding_warning else [],
    }


def position_after(path, game_number=1, move=""):
    """FEN depois de um lance da linha principal: '17' (das brancas), '17...' (das pretas); vazio = final."""
    try:
        game, _source = pgn_edit.find_game(converter.read_pgn_file(path)[0], game_number)
        index = pgn_edit.move_index(game, move)
    except ValueError as exc:
        raise ValueError(f"{os.path.basename(path)}, partida {game_number}: {exc}") from exc
    board = game.board()
    for played in list(game.mainline_moves())[:index]:
        board.push(played)
    return board.fen()


def write_games(paths, output, games="", overwrite=False, **choice):
    """Junta, escolhe e ordena partidas de um ou mais PGN num PGN novo."""
    if _extension(output) != ".pgn":
        raise ValueError(f"a saída é um arquivo .pgn: {output}")
    if os.path.realpath(output) in {os.path.realpath(path) for path in paths}:
        raise ValueError(f"a saída é o próprio arquivo de entrada: {output}")
    if os.path.exists(output) and not overwrite:
        raise ValueError(f"já existe: {output}")
    read = [converter.read_pgn_file(path) for path in paths]
    numbers = book_project.parse_numbers(games) if games else None
    text, chosen = pgn_edit.choose_games([text for text, _warning in read], numbers, **choice)
    save_text(output, text)
    return {"files": [_file_entry(output)], "total_games": len(chosen), "games": [game_entry(game) for game in chosen],
            "warnings": [warning for _text, warning in read if warning]}


def game_entry(game):
    return {"number": game.index, "white": game.white, "black": game.black, "event": game.event, "date": game.date,
            "eco": game.eco, "result": game.result}


def write_diagram(fen, path, size=600, flipped=False):
    """Diagrama avulso em .svg ou .png."""
    try:
        svg = chess.svg.board(chess.Board(fen), size=size, flipped=flipped)
    except ValueError as exc:
        raise ValueError(f"FEN inválido: {fen!r} ({exc})") from exc
    if _extension(path) not in (".svg", ".png"):
        raise ValueError(f"formato de diagrama não suportado: {path} (use .svg ou .png)")
    ensure_folder(path)
    if _extension(path) == ".svg":
        write_text(path, svg)
    else:
        write_bytes(path, diagram_png(svg, size))
    return {"files": [_file_entry(path)], "fen": fen, "caption": chess_diagrams.position_caption(fen), "warnings": []}


def diagram_png(svg, size):
    with tempfile.TemporaryDirectory(prefix="pgn_diagrama_") as folder:
        path = os.path.join(folder, "diagrama.png")
        chess_diagrams.generate_png(svg, path, size=size)
        with open(path, "rb") as file_obj:
            return file_obj.read()


# ----------------------------------------------------------------- opcoes

def _pairs(pairs):
    return [{"id": key, "name": label} for key, label in pairs]


def _named(items):
    return [{"id": item.id, "name": item.name} for item in items]


def _layout_entry(layout):
    return {"id": layout.id, "name": layout.name, "category": layout.category, "uses_image": layout.uses_image,
            "uses_position": layout.uses_position}


def _palette_entry(palette):
    return {"id": palette.id, "name": palette.name, "bg": palette.bg, "fg": palette.fg, "accent": palette.accent}


def theme_variables(theme="classic", comments="boxed"):
    """Variaveis --book-* do tema, com os valores dele, pelo nome curto que o projeto aceita."""
    css = theme_css({"theme": theme, "comments": comments}, chess_diagrams.CLASSIC_DIAGRAM_STYLE)
    return {name.removeprefix("--book-"): value for name, value in css_vars.root_variables(css).items()
            if name.startswith("--book-")}


OPTIONS = {
    "temas": lambda: _pairs(theme_presets.THEMES),
    "comentarios": lambda: _pairs(theme_presets.COMMENT_STYLES),
    "variaveis": theme_variables,
    "diagramas": lambda: [{"id": key, "name": label} for label, key in chess_diagrams.get_diagram_style_options()],
    "estilos-de-capa": lambda: [_layout_entry(layout) for layout in cover.LAYOUTS],
    "categorias-de-capa": lambda: _pairs(cover.CATEGORIES),
    "paletas": lambda: [_palette_entry(palette) for palette in cover.PALETTES],
    "tipografias": lambda: _named(cover.TYPEPAIRS),
    "texturas": lambda: [{"id": key, "name": value[0]} for key, value in cover.TEXTURES.items()],
    "fontes-de-titulo": lambda: list(cover.TITLE_FONTS),
    "papeis": lambda: _named(cover_spread.PAPERS),
}


def options(section="", theme=""):
    """Tudo o que se pode escolher, ou uma secao. theme: tema das variaveis."""
    if section and section not in OPTIONS:
        raise ValueError(f"seção desconhecida: {section}.{closest(section, OPTIONS)} Seções: {', '.join(OPTIONS)}.")
    names = [section] if section else list(OPTIONS)
    theme_name = theme or "classic"
    if theme_name not in dict(theme_presets.THEMES):
        raise ValueError(f"tema desconhecido: {theme_name}.{closest(theme_name, dict(theme_presets.THEMES))}")
    return {name: theme_variables(theme_name) if name == "variaveis" else OPTIONS[name]() for name in names}


# ----------------------------------------------------------------- arquivos avulsos

def save_png(path, data):
    if _extension(path) != ".png":
        raise ValueError(f"a imagem é um .png: {path}")
    ensure_folder(path)
    write_bytes(path, data)
    return {"files": [_file_entry(path)]}


def save_text(path, text):
    ensure_folder(path)
    write_text(path, text)
    return {"files": [_file_entry(path)]}


def check_project(project):
    """Confere o projeto abrindo os arquivos dele, sem gravar nada: PGN, partidas, capa, CSS e motor."""
    text, warning = _source_text(project)
    _convert_options(project)
    content = project.get("content", {})
    _chapters, selected, notes = chapter_plan.plan(content, text, _selected_games(content, text))
    notes += [warning] if warning else []
    if project.get("layout", {}).get("variables"):
        notes += css_notes(book_css(project))
    else:
        book_css(project)
    if "cover" in project:
        notes += draw_cover(project)[1]
    total = len(converter.scan_pgn_headers(text))
    return {"games": total if selected is None else len(selected), "warnings": notes}
