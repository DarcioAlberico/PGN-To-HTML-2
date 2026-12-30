# -*- coding: utf-8 -*-
"""Projeto do livro: um JSON com tudo o que define o livro (PGN, dados, diagramacao, capa, saidas).

E o formato unico da automacao: as opcoes da linha de comando e as ferramentas do servidor MCP viram
um projeto, e book_build gera o livro a partir dele. Caminhos relativos valem a partir da pasta do
arquivo de projeto. SCHEMA e um JSON Schema: valida o projeto aqui e descreve os parametros para a IA.

Puro: sem Qt. Valor invalido e erro com o nome do campo, nunca trocado em silencio pelo padrao
(quem escreve o projeto pode ser um programa, que nao ve a tela).
"""
import copy
import difflib
import json
import os
import re

try:
    from . import book_index, cover, cover_spread, page_size, theme_presets
    from .safe_write import ensure_folder, write_text
except ImportError:
    import book_index
    import cover
    import cover_spread
    import page_size
    import theme_presets
    from safe_write import ensure_folder, write_text

VERSION = 1
# De onde vem os capitulos que o PGN ja indica (chapter_plan).
CHAPTERS_BY = ("none", "titles", "white", "event", "year", "opening")
OUTPUT_FORMATS = (".html", ".htm", ".epub", ".docx", ".pdf")


def _object(description, **properties):
    return {"type": "object", "description": description, "properties": properties, "additionalProperties": False}


def _text(description, **extra):
    return {"type": "string", "description": description, **extra}


def _color(description):
    return _text(description, pattern="^#[0-9A-Fa-f]{6}$")


def _number(description, low, high, kind="number"):
    return {"type": kind, "description": description, "minimum": low, "maximum": high}


def _flag(description):
    return {"type": "boolean", "description": description}


def _keys(pairs):
    return [key for key, _label in pairs]


NOTE_SCHEMA = {**_object(
    "Nota num lance da linha principal: comentário, diagrama ou exercício. O PGN não muda.",
    game=_number("Número da partida no PGN", 1, 10_000_000, "integer"),
    move=_text("Depois do lance '17' (brancas) ou '17...' (pretas); '0' é a posição inicial; sem isto, o último lance"),
    comment=_text("Texto do comentário"),
    diagram=_flag("Diagrama da posição"),
    flip=_flag("Diagrama com as pretas embaixo"),
    exercise=_text("Pergunta: a posição vira exercício (veja content.mode)"),
), "required": ["game"]}

CHAPTER_SCHEMA = {**_object(
    "Capítulo: título em página nova, com texto opcional, antes de uma partida.",
    title=_text("Título"),
    subtitle=_text("Linha abaixo do título"),
    text=_text("Texto do capítulo (prefácio, introdução); uma linha em branco separa os parágrafos"),
    before=_number("Número, no PGN, da partida que abre o capítulo; sem isto, o capítulo fecha o livro",
                   1, 10_000_000, "integer"),
), "required": ["title"]}

COVER_SCHEMA = _object(
    "Capa. Use um modelo do catálogo (template) ou um desenho próprio (svg). Exige title e author em book.",
    template=_text("Modelo 'estilo.paleta.tipografia' (ex.: cavalo.marinho.elegante). Só o estilo, ou "
                   "'estilo.paleta', também vale; auto escolhe um pelo título e autor. As listas estão em opcoes/capas."),
    svg=_text("Capa desenhada em SVG: o texto do SVG (começa com '<') ou o caminho de um .svg. viewBox "
              "'0 0 1200 1697'. Aceita os atalhos <text-box>, <chess-piece> e <chess-board> (veja o guia)."),
    image=_text("Imagem do usuário (PNG, JPEG, WEBP, BMP, GIF) para os estilos de foto ou para href=\"@image\" no svg."),
    bg=_color("Cor de fundo, no lugar da cor da paleta"),
    fg=_color("Cor do texto"),
    accent=_color("Cor de destaque (faixas, blocos, molduras)"),
    title_font=_text("Fonte do título (família instalada no computador)"),
    title_scale=_number("Tamanho do título em relação ao do modelo", 0.5, 1.6),
    align=_text("Alinhamento dos textos", enum=["left", "center", "right"]),
    overlay=_number("Escurecimento da foto sob o texto", 0, 0.9),
    show_text=_flag("false: imagem sem título e autor por cima (só nos estilos de foto)"),
    focus_x=_number("Ponto da foto que o recorte mantém, na horizontal (0 esquerda, 1 direita)", 0, 1),
    focus_y=_number("Ponto da foto que o recorte mantém, na vertical (0 topo, 1 base)", 0, 1),
    texture=_text("Textura do fundo", enum=[key for key in cover.TEXTURES if key]),
    position=_text("FEN do diagrama, nos estilos que mostram posição"),
    back_text=_text("Sinopse da contracapa (capa completa para gráfica)"),
    isbn=_text("ISBN-10 ou ISBN-13; vira código de barras na contracapa"),
    pages=_number("Número de páginas, para calcular a lombada", 0, 5000, "integer"),
    paper=_text("Papel do miolo, para calcular a lombada", enum=[paper.id for paper in cover_spread.PAPERS]),
    spine_mm=_number("Lombada em mm (sem ela, calculada por pages e paper)", 0, cover_spread.MAX_SPINE_MM),
    back_color=_text("Cor da contracapa", enum=["bg", "accent"]),
)

LAYOUT_SCHEMA = _object(
    "Diagramação do livro. O DOCX não usa tema, variáveis nem CSS.",
    theme=_text("Tema do livro", enum=_keys(theme_presets.THEMES)),
    comments=_text("Estilo dos comentários", enum=_keys(theme_presets.COMMENT_STYLES)),
    diagram_style=_text("classic (imagem), fonte (fonte de xadrez) ou font:<arquivo>"),
    flip=_flag("Tabuleiro do lado de quem joga"),
    dark_adapt=_flag("HTML escurece quando o leitor usa modo escuro"),
    variables={"type": "object", "additionalProperties": {"type": "string"},
               "description": "Variáveis do tema: {\"accent\": \"#7A1F1F\", \"size\": \"110%\"}. Os nomes e os "
                              "valores de cada tema estão em opcoes/variaveis."},
    css=_text("CSS somado no fim do tema (regras próprias)"),
    css_file=_text("Arquivo CSS somado no fim do tema"),
)

SCHEMA = _object(
    "Projeto de livro do PGN To HTML 2.",
    version={"type": "integer", "enum": [VERSION], "description": "Versão do formato"},
    pgn=_text("Arquivo PGN de origem"),
    output={"type": "array", "items": _text("Arquivo de saída (.html, .epub, .docx ou .pdf)"),
            "description": "Livros a gravar; o formato vem da extensão"},
    book=_object(
        "Dados do livro",
        title=_text("Título"), subtitle=_text("Subtítulo"), author=_text("Autor"),
        publisher=_text("Editora"), footer=_text("Texto no fim do livro"),
        index=_text("Índices no fim do livro: jogadores, aberturas ou os dois", enum=list(book_index.KINDS)),
        page_size=_text("Formato da página no PDF, no DOCX e na capa: a4 ou 17x24 (cm, o de livro de xadrez impresso)",
                        enum=list(page_size.PAGE_SIZES)),
    ),
    content=_object(
        "O que entra no livro",
        games=_text("Partidas por número: '1-3,7' (sem isto, todas)"),
        search=_text("Só as partidas com estas palavras em jogadores, evento, ECO ou resultado"),
        mode=_text("Livro, só exercícios ou os dois", enum=["book", "exercises", "both"]),
        inline_limit=_number("Comentário de até N caracteres fica no parágrafo de lances (0: nunca)", 0, 1000, "integer"),
        auto_diagrams=_number("Até N diagramas por partida nos momentos decisivos (símbolos, comentários, variantes e "
                              "avaliações do PGN), contando os que ela já tem", 0, 10, "integer"),
        chapters={"type": "array", "items": CHAPTER_SCHEMA,
                  "description": "Capítulos do livro. Ao mudar, mande a lista inteira"},
        chapters_by=_text("Capítulos que o PGN já indica: titles (as entradas sem lances, como Prefácio e Capítulo 1, "
                          "viram capítulos com o texto delas), white (cada nome seguido em White), event, year ou "
                          "opening (cada evento, ano ou família de abertura seguidos)", enum=list(CHAPTERS_BY)),
        notes={"type": "array", "items": NOTE_SCHEMA,
               "description": "Comentários, diagramas e exercícios somados às partidas. Ao mudar, mande a lista inteira"},
    ),
    layout=LAYOUT_SCHEMA,
    cover=COVER_SCHEMA,
    engine=_object(
        "Análise com motor UCI (Stockfish)",
        path=_text("Executável do motor"),
        depth=_number("Profundidade da análise", 1, 30, "integer"),
    ),
    timestamp=_flag("false: sem data de geração (saída sempre igual)"),
)


class ProjectError(ValueError):
    """Projeto invalido. problems: uma mensagem por campo."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


# ----------------------------------------------------------------- validacao

_TYPES = {
    "object": lambda value: isinstance(value, dict),
    "array": lambda value: isinstance(value, list),
    "string": lambda value: isinstance(value, str),
    "boolean": lambda value: isinstance(value, bool),
    "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "number": lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
}
_TYPE_NAMES = {"object": "um objeto", "array": "uma lista", "string": "um texto", "boolean": "true ou false",
               "integer": "um número inteiro", "number": "um número"}


def closest(value, options):
    """' Você quis dizer X?' com as opcoes parecidas, ou ''."""
    found = difflib.get_close_matches(str(value), list(options), n=3, cutoff=0.5)
    return f" Você quis dizer {' ou '.join(found)}?" if found else ""


def check(value, schema, where="projeto"):
    """Problemas de value segundo schema (o subconjunto de JSON Schema que este programa usa)."""
    kind = schema.get("type")
    if kind and not _TYPES[kind](value):
        return [f"{where}: deveria ser {_TYPE_NAMES[kind]}."]
    if kind == "object":
        return _check_object(value, schema, where)
    if kind == "array":
        return [problem for index, item in enumerate(value)
                for problem in check(item, schema["items"], f"{where}[{index}]")]
    return _check_scalar(value, schema, where)


def _check_object(value, schema, where):
    known, extra = schema.get("properties", {}), schema.get("additionalProperties", True)
    problems = [f"{where}: falta {name}." for name in schema.get("required", ()) if name not in value]
    for name, item in value.items():
        path = name if where in ("projeto", "") else f"{where}.{name}"
        if name in known:
            problems += check(item, known[name], path)
        elif extra is False:
            problems.append(f"{path}: campo desconhecido.{closest(name, known)}")
        elif isinstance(extra, dict):
            problems += check(item, extra, path)
    return problems


def _check_scalar(value, schema, where):
    if "enum" in schema and value not in schema["enum"]:
        options = ", ".join(str(option) for option in schema["enum"])
        return [f"{where}: valor desconhecido: {value!r}.{closest(value, schema['enum'])} Opções: {options}."]
    if "pattern" in schema and not re.search(schema["pattern"], value):
        expected = " (use #RRGGBB)" if schema["pattern"].startswith("^#") else ""
        return [f"{where}: formato inválido: {value!r}{expected}."]
    if "minimum" in schema and not schema["minimum"] <= value <= schema["maximum"]:
        return [f"{where}: {value} está fora do intervalo de {schema['minimum']} a {schema['maximum']}."]
    return []


def _output_problems(project):
    return [f"output: formato de saída não suportado: {path} (use .html, .epub, .docx ou .pdf)"
            for path in project.get("output", [])
            if os.path.splitext(path)[1].lower() not in OUTPUT_FORMATS]


def _overwrite_problems(project):
    """A saida nunca pode ser um dos arquivos de entrada."""
    sources = {os.path.realpath(path) for path in input_paths(project)}
    return [f"a saída é o próprio arquivo de entrada: {path}"
            for path in project.get("output", []) if os.path.realpath(path) in sources]


def validate(project):
    """O projeto, ou ProjectError com todos os problemas de uma vez."""
    problems = check(project, SCHEMA)
    if not problems:
        problems = _output_problems(project) + _overwrite_problems(project)
    if problems:
        raise ProjectError(problems)
    return project


# ----------------------------------------------------------------- partidas

def parse_numbers(text, where="games"):
    """'1-3,7' -> [1, 2, 3, 7]."""
    numbers = []
    for part in re.split(r"[,;\s]+", text.strip()):
        match = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        first = int(match.group(1)) if match else 0
        last = int(match.group(2) or first) if match else 0
        if first < 1 or last < first or last - first > 100_000:
            raise ProjectError([f"{where}: intervalo inválido: {text!r} (exemplo: 1-3,7)."])
        numbers.extend(range(first, last + 1))
    return sorted(set(numbers))


# ----------------------------------------------------------------- caminhos e disco

def is_inline_svg(value):
    return value.lstrip("\ufeff \t\r\n").startswith("<")


def input_paths(project):
    """Arquivos que o projeto le."""
    found = []
    map_paths({**project, "output": []}, lambda path: found.append(path) or path)
    return found


def map_paths(project, change):
    """Copia do projeto com cada caminho de arquivo trocado por change(caminho)."""
    project = copy.deepcopy(project)
    if project.get("pgn"):
        project["pgn"] = change(project["pgn"])
    if "output" in project:
        project["output"] = [change(path) for path in project["output"]]
    for section, name in (("layout", "css_file"), ("cover", "image"), ("cover", "svg")):
        value = project.get(section, {}).get(name)
        if value and not (name == "svg" and is_inline_svg(value)):
            project[section][name] = change(value)
    return project


def absolute(project, folder):
    return map_paths(project, lambda path: os.path.abspath(os.path.join(folder, path)))


def _relative(path, folder):
    try:
        relative = os.path.relpath(path, folder)
    except ValueError:  # outra unidade do Windows
        return path
    return path if relative.startswith("..") else relative.replace("\\", "/")


def load(path):
    """Projeto lido do disco, validado e com caminhos absolutos."""
    with open(path, encoding="utf-8-sig") as file_obj:
        try:
            data = json.load(file_obj)
        except ValueError as exc:
            raise ProjectError([f"{os.path.basename(path)} não é um JSON válido: {exc}"]) from exc
    problems = check(data, SCHEMA)
    if problems:
        raise ProjectError(problems)
    return validate(absolute(data, os.path.dirname(os.path.abspath(path))))


def save(project, path):
    """Grava o projeto; os arquivos dentro da pasta dele ficam com caminho relativo."""
    folder = os.path.dirname(os.path.abspath(path))
    data = {"version": VERSION, **map_paths(project, lambda item: _relative(os.path.abspath(item), folder))}
    ensure_folder(path)
    write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    return data


def merge(base, changes):
    """Projeto com as secoes somadas: o que esta em changes vence."""
    merged = copy.deepcopy(base)
    for name, value in changes.items():
        if isinstance(value, dict) and isinstance(merged.get(name), dict):
            merged[name] = merge(merged[name], value)
        else:
            merged[name] = copy.deepcopy(value)
    return merged
