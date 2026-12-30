# -*- coding: utf-8 -*-
"""Opcoes do livro na linha de comando -> projeto (book_project)."""
import os

try:
    from . import book_index, book_project, book_suggest, converter, html_export, page_size, theme_presets
    from .book_project import COVER_SCHEMA, ProjectError, closest
except ImportError:
    import book_index
    import book_project
    import book_suggest
    import converter
    import html_export
    import page_size
    import theme_presets
    from book_project import COVER_SCHEMA, ProjectError, closest

_HAS_OWN_OPTION = ("template", "image", "svg")
COVER_FIELDS = [name for name in COVER_SCHEMA["properties"] if name not in _HAS_OWN_OPTION]


def add_info_options(parser):
    group = parser.add_argument_group("dados do livro")
    group.add_argument("--title", help="título do livro")
    group.add_argument("--subtitle", help="subtítulo (capa e metadados)")
    group.add_argument("--author", help="autor (metadados de todos os formatos)")
    group.add_argument("--publisher", help="editora (capa e metadados)")
    group.add_argument("--footer", help="texto no fim do livro, antes da data de geração")


def add_cover_options(parser):
    group = parser.add_argument_group("capa (exige título e autor)")
    group.add_argument("--cover", metavar="MODELO", help="modelo do catálogo: estilo, estilo.paleta ou "
                       "estilo.paleta.tipografia (veja o comando capas)")
    group.add_argument("--cover-image", metavar="IMAGEM",
                       help="imagem da capa (PNG, JPEG...); sem --cover, usa o modelo de foto em página inteira")
    group.add_argument("--cover-svg", metavar="ARQUIVO", help="capa desenhada em SVG (veja o comando guia)")
    group.add_argument("--cover-set", metavar="CAMPO=VALOR", action="append", default=[],
                       help="ajuste da capa, quantas vezes quiser: " + ", ".join(COVER_FIELDS))


def add_layout_options(parser):
    group = parser.add_argument_group("diagramação")
    group.add_argument("--theme", metavar="TEMA", help="tema do livro (lista: pgn-to-html opcoes temas)")
    group.add_argument("--comments", choices=[key for key, _label in theme_presets.COMMENT_STYLES],
                       help="estilo dos comentários: em caixa, faixa sem recuo ou recuo sem fundo")
    group.add_argument("--var", metavar="NOME=VALOR", action="append", default=[],
                       help="variável do tema, quantas vezes quiser: accent=#7A1F1F, size=110%% (lista: opcoes variaveis)")
    group.add_argument("--css", metavar="ARQUIVO", help="CSS somado no fim do tema")
    group.add_argument("--dark-adapt", action="store_true", help="o HTML escurece quando o leitor usa modo escuro")
    group.add_argument("--style", help="diagramas: classic (imagem), fonte (a fonte de diagrama padrão; merida "
                       "também vale) ou font:<arquivo>")
    group.add_argument("--flip", action="store_true",
                       help="tabuleiro do lado de quem joga: pretas embaixo quando as pretas jogam "
                            "([%%diag flip] no comentário inverte um diagrama só, com ou sem esta opção)")


def add_page_size_option(parser):
    parser.add_argument("--page-size", choices=list(page_size.PAGE_SIZES),
                        help="formato da página no PDF, no DOCX e na capa: a4 (padrão) ou 17x24, em cm, o de livro impresso")


def add_content_options(parser):
    group = parser.add_argument_group("conteúdo")
    group.add_argument("--games", metavar="N-M,N", help="só estas partidas, por número: 1-3,7")
    group.add_argument("--search", metavar="TEXTO", help="só as partidas com estas palavras (jogador, evento, ECO, resultado)")
    group.add_argument("--diagram", dest="diagrams", action="append", default=[], metavar="PARTIDA:LANCE",
                       help="diagrama depois de um lance: 1:17 (brancas), 1:17... (pretas), 1:0 (início), 1 (final); "
                            "repita para vários")
    group.add_argument("--auto-diagrams", type=int, metavar="N",
                       help="até N diagramas por partida nos momentos decisivos, pelo que o anotador marcou")
    group.add_argument("--chapters-by", choices=book_project.CHAPTERS_BY,
                       help="capítulos que o PGN já indica: titles (entradas sem lances, como Prefácio e Capítulo 1), "
                            "white, event, year ou opening (um capítulo a cada mudança)")
    group.add_argument("--chapter", dest="chapters", action="append", default=[], metavar="PARTIDA:TÍTULO",
                       help="capítulo antes de uma partida: \"5:Finais de torre\"; repita para vários "
                            "(com texto: content.chapters no projeto)")
    group.add_argument("--exercise-mode", choices=["book", "exercises", "both"],
                       help="livro (padrão), só os exercícios ou os dois")
    group.add_argument("--index", choices=book_index.KINDS,
                       help="índices no fim do livro: players (jogadores), openings (aberturas), both (os dois)")
    add_page_size_option(group)
    group.add_argument("--inline-limit", type=int, metavar="N",
                       help="comentário de até N caracteres fica no parágrafo de lances (padrão 120; 0: nunca)")
    group.add_argument("--engine", metavar="EXECUTÁVEL", help="analisa os lances com um motor UCI (Stockfish)")
    group.add_argument("--depth", type=int, metavar="N", help="profundidade da análise (padrão 12)")
    group.add_argument("--no-timestamp", action="store_true", help="sem data de geração: saída reproduzível")


def _assignments(items, option):
    pairs = {}
    for item in items:
        name, separator, value = item.partition("=")
        if not separator or not name.strip():
            raise ProjectError([f"{option}: escreva NOME=VALOR, não {item!r}."])
        pairs[name.strip()] = value.strip()
    return pairs


def _diagram_notes(items):
    notes = []
    for item in items:
        game, _separator, move = item.partition(":")
        if not game.strip().isdigit():
            raise ProjectError([f"--diagram: escreva PARTIDA:LANCE (exemplo: 1:17...), não {item!r}."])
        notes.append({"game": int(game), "move": move.strip(), "diagram": True})
    return notes


def _chapters(items):
    chapters = []
    for item in items:
        game, _separator, title = item.partition(":")
        if not game.strip().isdigit() or not title.strip():
            raise ProjectError([f"--chapter: escreva PARTIDA:TÍTULO (exemplo: 5:Finais de torre), não {item!r}."])
        chapters.append({"title": title.strip(), "before": int(game)})
    return chapters


def _cover_value(name, text):
    """Texto da linha de comando no tipo que o campo da capa pede."""
    if name not in COVER_FIELDS:
        raise ProjectError([f"--cover-set: campo desconhecido: {name}.{closest(name, COVER_FIELDS)}"])
    kind = COVER_SCHEMA["properties"][name]["type"]
    if kind == "boolean":
        return {"true": True, "sim": True, "1": True, "false": False, "não": False, "nao": False, "0": False}.get(
            text.lower(), text)
    try:
        return {"number": float, "integer": int}.get(kind, str)(text)
    except ValueError:
        return text  # a validacao do projeto explica o tipo esperado


def _theme(name, comments):
    """(tema, comentarios) de um nome da lista ou de um apelido ('revista', 'magazine-plain')."""
    try:
        theme, own_comments = theme_presets.split_preset(html_export.normalize_css_preset(name))
    except ValueError:
        keys = [key for key, _label in theme_presets.THEMES]
        raise ProjectError([f"--theme: tema desconhecido: {name}.{closest(name, keys)}"]) from None
    return theme, comments or (own_comments if own_comments != "boxed" else None)


def _path(value):
    return os.path.abspath(value) if value else None


def _given(**values):
    """So o que foi pedido: opcao ausente nao apaga o que esta no projeto."""
    return {name: value for name, value in values.items() if value not in (None, False, {}, [])}


def changes_from(args):
    """Projeto parcial com as opcoes dadas. args pode vir de um comando que so tem parte delas."""
    def get(name):
        return getattr(args, name, None)

    theme, comments = _theme(get("theme"), get("comments")) if get("theme") else (None, get("comments"))
    inline, depth = get("inline_limit"), get("depth")
    cover = {name: _cover_value(name, value)
             for name, value in _assignments(get("cover_set") or [], "--cover-set").items()}
    cover.update(_given(template=get("cover"), image=_path(get("cover_image")), svg=_path(get("cover_svg"))))
    changes = _given(
        output=[_path(path) for path in get("books") or []],
        book=_given(**{name: get(name) for name in ("title", "subtitle", "author", "publisher", "footer", "index",
                                                  "page_size")}),
        content=_given(games=get("games"), search=get("search"), mode=get("exercise_mode"),
                       chapters_by=get("chapters_by"), chapters=_chapters(get("chapters") or []),
                       notes=_diagram_notes(get("diagrams") or [])),
        layout=_given(theme=theme, comments=comments, diagram_style=get("style"), flip=get("flip"),
                      dark_adapt=get("dark_adapt"), css_file=_path(get("css")),
                      variables=_assignments(get("var") or [], "--var")),
        cover=cover,
        engine=_given(path=get("engine"), depth=depth),
    )
    if inline is not None:
        changes.setdefault("content", {})["inline_limit"] = inline
    if get("auto_diagrams") is not None:
        changes.setdefault("content", {})["auto_diagrams"] = get("auto_diagrams")
    if get("no_timestamp"):
        changes["timestamp"] = False
    return changes


def _suggested(pgn):
    """Projeto de um PGN com o titulo e o autor que o arquivo sugere, como a janela faz ao abrir."""
    path = os.path.abspath(pgn)
    text = converter.read_pgn_file(path)[0] if os.path.isfile(path) else ""  # ausente: o erro sai ao gerar
    title, author = book_suggest.suggest(path, text)
    return {"pgn": path, "book": _given(title=title, author=author)}


def project_from(source, args):
    """Projeto completo: o arquivo dado (.json, um projeto; qualquer outro, um PGN) mais as opcoes."""
    if source and source.lower().endswith(".json"):
        base = book_project.load(source)
    else:
        base = _suggested(source) if source else {}
    changes = changes_from(args)
    for name in {"notes", "chapters"} & set(changes.get("content", {})):  # --diagram e --chapter somam aos do projeto
        changes["content"][name] = base.get("content", {}).get(name, []) + changes["content"][name]
    project = book_project.merge(base, changes)
    if getattr(args, "cover", None) and not getattr(args, "cover_svg", None):
        project["cover"].pop("svg", None)  # pedir um modelo troca a capa desenhada do projeto
    return book_project.validate(project)
