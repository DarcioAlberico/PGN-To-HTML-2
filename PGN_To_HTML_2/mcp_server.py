# -*- coding: utf-8 -*-
"""Servidor MCP (Model Context Protocol): uma IA usa o programa como ferramenta.

    pgn-to-html mcp --root C:/Livros

JSON-RPC 2.0, uma mensagem por linha, em stdin e stdout, sem dependencia nova. As imagens (capa, paginas)
voltam na resposta: a IA ve o que fez e corrige. Ela so le e grava dentro das pastas de --root, nao troca
livro ja gravado sem overwrite e so usa o motor de --engine (rodar outro executavel seria outro programa).

Tudo na thread principal, uma chamada por vez: o Qt das capas exige isso.
"""
import base64
import io
import json
import os
import re
import sys

import chess
import chess.svg

try:
    from . import ai_guide, book_build, book_project, chess_diagrams, converter, pgn_edit
    from .book_project import COVER_SCHEMA, SCHEMA, ProjectError
except ImportError:
    import ai_guide
    import book_build
    import book_project
    import chess_diagrams
    import converter
    import pgn_edit
    from book_project import COVER_SCHEMA, SCHEMA, ProjectError

PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS = -32700, -32600, -32601, -32602
MAX_PAGES = 4  # paginas por chamada de previa: cada uma e uma imagem na conversa
MAX_COVERS = 16
MAX_READ = 8  # partidas por chamada de ler_partida
MAX_DIAGRAMS = 20
MAX_GAMES = 50  # partidas listadas na resposta
JPEG_ABOVE = 250_000  # bytes: acima disto a imagem vai em JPEG (ha clientes com limite de 1 MB)


class RpcError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _params(required=(), **properties):
    return {"type": "object", "properties": properties, "required": list(required), "additionalProperties": False}


_FILE = {"type": "string", "description": "Arquivo de projeto (.json)"}
_BOOK = SCHEMA["properties"]["book"]
_OVERWRITE = {"type": "boolean", "description": "true: troca o arquivo que já existe"}


def _text(description, **extra):
    return {"type": "string", "description": description, **extra}


def _integer(description, low, high):
    return {"type": "integer", "description": description, "minimum": low, "maximum": high}


class Server:
    def __init__(self, roots, engine=""):
        self.roots = [os.path.realpath(root) for root in roots]
        self.engine = engine
        self.notify = lambda message: None  # serve() troca pelo aviso de andamento
        self.tools = {
            "guia": (self.guide, "Como criar capas (inclusive desenhadas em SVG) e diagramação. Leia antes de desenhar "
                     "uma capa própria ou escrever CSS.", _params()),
            "opcoes": (self.options, "Temas, variáveis, diagramas, estilos de capa, paletas, tipografias, texturas e fontes "
                       "disponíveis.", _params(
                           section=_text("Só esta seção", enum=list(book_build.OPTIONS)),
                           theme=_text("Tema de que mostrar as variáveis"))),
            "analisar_pgn": (self.inspect, "Partidas, problemas e título e autor sugeridos de um arquivo PGN.", _params(
                ["pgn"], pgn=_text("Arquivo PGN"), search=_text("Palavras em jogador, evento, ECO ou resultado"),
                limit=_integer("Quantas partidas e problemas listar (padrão 50)", 1, 500))),
            "ler_partida": (self.read_game, "Partidas inteiras do PGN: cabeçalho, lances, comentários e variantes.", _params(
                ["pgn"], pgn=_text("Arquivo PGN"), game=_integer("Número da partida", 1, 1_000_000),
                games=_text(f"No lugar de game, várias de uma vez: '1-4,7' (até {MAX_READ})"))),
            "ver_diagramas": (self.diagrams, "Todos os diagramas que o livro vai ter, lado a lado numa imagem (do PGN, de "
                              "content.notes e de auto_diagrams). Confira aqui, não página por página.", _params(
                ["project_file"], project_file=_FILE,
                games=_text(f"Só destas partidas: '5-8' (a imagem mostra até {MAX_DIAGRAMS} diagramas)"),
                changes={**SCHEMA, "description": "Mudanças para experimentar sem gravar no projeto"})),
            "escolher_partidas": (self.choose_games, "Junta, escolhe e ordena partidas de um ou mais PGN num PGN novo.", _params(
                ["pgns", "output"], pgns={"type": "array", "items": {"type": "string"}, "description": "Arquivos PGN"},
                output=_text("PGN a criar"),
                games=_text("Só estas: '1-3,7'. A numeração segue de um arquivo para o outro"),
                search=_text("Palavras em jogador, evento, ECO ou resultado"),
                sort=_text("Ordem das partidas", enum=list(pgn_edit.SORTS)),
                unique={"type": "boolean", "description": "Tira as repetidas; fica a mais comentada"},
                overwrite=_OVERWRITE)),
            "salvar_projeto": (self.save_project, "Cria o projeto do livro ou muda os campos enviados de um que existe.",
                               _params(["project_file", "changes"], project_file=_FILE, changes=SCHEMA,
                                       replace={"type": "boolean", "description": "true: descarta o que estava no projeto"})),
            "capa": (self.cover, "Desenha a capa e devolve a imagem. Com output, grava também (.png, .svg ou .pdf).", _params(
                project_file=_FILE, book=_BOOK, cover=COVER_SCHEMA, output=_text("Arquivo a gravar (opcional)"),
                full={"type": "boolean", "description": "Capa completa: contracapa, lombada e capa (com output)"},
                print_ready={"type": "boolean", "description": "PDF/X-1a para gráfica (com output .pdf)"},
                overwrite=_OVERWRITE)),
            "comparar_capas": (self.compare_covers, "Várias capas lado a lado numa imagem. Diga os modelos ou os filtros.",
                               _params(
                                   project_file=_FILE, book=_BOOK, cover=COVER_SCHEMA,
                                   templates={"type": "array", "items": {"type": "string"},
                                              "description": "Modelos a comparar (estilo.paleta.tipografia)"},
                                   layout=_text("Só este estilo (várias paletas)"), palette=_text("Só esta paleta"),
                                   typography=_text("Só esta tipografia"), category=_text("Só esta categoria"),
                                   search=_text("Palavras no nome do modelo"),
                                   count=_integer("Quantas capas (padrão 9)", 1, MAX_COVERS))),
            "previa": (self.preview, "Páginas do livro como imagem, para conferir a diagramação (antes das partidas vêm capa, folha de "
                       "rosto e sumário). Nada é gravado.", _params(
                ["project_file"], project_file=_FILE,
                pages=_text(f"Páginas: '1-3' (padrão) ou '5,8'; até {MAX_PAGES} por vez"),
                game=_integer("Só esta partida; pages conta a partir da página em que ela começa", 1, 1_000_000),
                changes={**SCHEMA, "description": "Mudanças para experimentar sem gravar no projeto"})),
            "gerar_livro": (self.build, "Grava os livros que estão em output no projeto.", _params(
                ["project_file"], project_file=_FILE, overwrite=_OVERWRITE)),
            "diagrama": (self.diagram, "Imagem de uma posição, dada em FEN ou tirada de uma partida. Devolve o FEN.", _params(
                fen=_text("Posição em FEN"), pgn=_text("Arquivo PGN, no lugar do FEN"),
                game=_integer("Número da partida (padrão 1)", 1, 1_000_000),
                move=_text("Depois do lance '17' (brancas) ou '17...' (pretas); sem isto, a posição final"),
                flip={"type": "boolean", "description": "Pretas embaixo"},
                output=_text("Arquivo .png ou .svg a gravar (opcional)"), overwrite=_OVERWRITE)),
        }

    # -- arquivos
    def path(self, value):
        """Caminho absoluto dentro das pastas permitidas; relativo vale a partir da primeira."""
        path = os.path.abspath(os.path.join(self.roots[0], value))
        real = os.path.realpath(path)
        if not any(os.path.normcase(real + os.sep).startswith(os.path.normcase(os.path.join(root, "")))
                   for root in self.roots):
            raise ValueError(f"fora das pastas permitidas ({', '.join(self.roots)}): {value}")
        return path

    def _target(self, value, overwrite):
        path = self.path(value)
        if os.path.exists(path) and not overwrite:
            raise ValueError(f"já existe: {path} (use overwrite: true para trocar)")
        return path

    def _allowed(self, project):
        """Projeto com todos os caminhos dentro das pastas permitidas e o motor do servidor."""
        book_project.map_paths(project, self.path)
        layout = project.get("layout", {})
        for css in (layout.get("css", ""), *layout.get("variables", {}).values(), _css_file(layout)):
            _refuse_external(css)
        if "engine" in project:
            if not self.engine:
                raise ProjectError(["engine: análise desligada; o usuário liga com: pgn-to-html mcp --engine CAMINHO."])
            project = {**project, "engine": {**project["engine"], "path": self.engine}}
        return project

    def _load(self, project_file):
        path = self._project_path(project_file)
        if not os.path.isfile(path):
            raise ValueError(f"projeto não encontrado: {path} (crie com salvar_projeto)")
        return book_project.load(path), os.path.dirname(path)

    def _project_path(self, value):
        path = self.path(value)
        if not path.lower().endswith(".json"):
            raise ValueError(f"o projeto é um arquivo .json: {value}")
        return path

    def _draft(self, project_file=None, book=None, cover=None):
        """Projeto para desenhar uma capa: o do arquivo, se houver, com as mudancas da chamada."""
        base, folder = self._load(project_file) if project_file else ({}, self.roots[0])
        changes = book_project.absolute({"book": book or {}, "cover": cover or {}}, folder)
        project = book_project.merge(base, changes)
        if cover and "template" in cover and "svg" not in cover:
            project["cover"].pop("svg", None)
        return self._allowed(project)

    # -- ferramentas: cada uma devolve (dados, [PNG])
    def guide(self):
        return f"{ai_guide.INSTRUCTIONS}\n{ai_guide.DESIGN}", []

    def options(self, section="", theme=""):
        return book_build.options(section, theme), []

    def inspect(self, pgn, search="", limit=50):
        return book_build.inspect_pgn(self.path(pgn), search, limit), []

    def read_game(self, pgn, game=None, games=""):
        if bool(game) == bool(games):
            raise ValueError("informe game (uma partida) ou games (várias)")
        text, _warning = converter.read_pgn_file(self.path(pgn))
        if game:
            return pgn_edit.read_game(text, game), []
        numbers = book_project.parse_numbers(games, "games")
        if len(numbers) > MAX_READ:
            raise ValueError(f"games: peça até {MAX_READ} partidas por vez")
        return {"games": pgn_edit.read_games(text, numbers)}, []

    def diagrams(self, project_file, games="", changes=None):
        base, folder = self._load(project_file)
        project = self._allowed(book_project.merge(base, book_project.absolute(changes or {}, folder)))
        found = book_build.list_diagrams(project)
        if games:
            wanted = set(book_project.parse_numbers(games, "games"))
            found = [item for item in found if item["game"] in wanted]
        shown = found[:MAX_DIAGRAMS]
        report = {"total": len(found), "diagrams": [{name: item[name] for name in ("game", "move", "fen")} for item in shown]}
        if len(found) > len(shown):
            report["note"] = f"Mostrados os {len(shown)} primeiros; veja os outros com games."
        return report, [book_build.diagram_sheet(shown)] if shown else []

    def choose_games(self, pgns, output, games="", search="", sort="", unique=False, overwrite=False):
        if not pgns:
            raise ValueError("pgns: informe ao menos um arquivo")
        report = book_build.write_games([self.path(pgn) for pgn in pgns], self._target(output, overwrite), games, overwrite,
                                        search=search, sort=sort, unique=unique)
        return {**report, "games": report["games"][:MAX_GAMES]}, []

    def save_project(self, project_file, changes, replace=False):
        path = self._project_path(project_file)
        # Um .json que nao e projeto da erro aqui, tambem com replace: nunca e apagado.
        base = self._load(project_file)[0] if os.path.exists(path) else {}
        project = book_project.merge({} if replace else base, book_project.absolute(changes, os.path.dirname(path)))
        if "template" in changes.get("cover", {}) and "svg" not in changes["cover"]:
            project["cover"].pop("svg", None)
        self._allowed(project)
        book_project.validate(project)
        return {"file": path, "project": book_project.save(project, path)}, []

    def cover(self, project_file=None, book=None, cover=None, output="", full=False, print_ready=False, overwrite=False):
        if (full or print_ready) and not output:
            raise ValueError("full e print_ready valem com output (o arquivo a gravar)")
        project = self._draft(project_file, book, cover)
        report = {}
        if output:
            report = book_build.write_cover(project, self._target(output, overwrite), print_ready, full)
        png, notes = book_build.cover_png(project)
        return {"design": book_build.cover_design(project), "warnings": notes, **report}, [png]

    def compare_covers(self, project_file=None, book=None, cover=None, templates=(), layout="", palette="",
                       typography="", category="", search="", count=9):
        sample = {"title": "Título do livro", "author": "Nome do autor"}
        project = self._draft(project_file, book, cover)
        project = book_project.merge({"book": sample}, project)
        names, total = list(templates)[:MAX_COVERS], len(templates)
        if not names:
            names, total = book_build.pick_templates(
                count, has_image=bool(project.get("cover", {}).get("image")), layout_id=layout, palette_id=palette,
                type_id=typography, category=category, query=search)
        if not names:
            raise ValueError("nenhum modelo com esses filtros (os ids estão em opcoes)")
        png, notes = book_build.compare_covers(project, names)
        shown = [book_build.resolve_template(name) for name in names]
        return {"templates": shown, "matching": total, "warnings": notes}, [png]

    def preview(self, project_file, pages="1-3", game=None, changes=None):
        if len(book_project.parse_numbers(pages, "pages")) > MAX_PAGES:
            raise ValueError(f"pages: peça até {MAX_PAGES} páginas por vez")
        base, folder = self._load(project_file)
        project = self._allowed(book_project.merge(base, book_project.absolute(changes or {}, folder)))
        result = book_build.preview_pages(project, pages, game=game)
        report = {"pages": [number for number, _png in result["pages"]], "total_pages": result["total_pages"],
                  "warnings": result["warnings"]}
        if result["partial"]:
            report["note"] = (f"Prévia só com as {book_build.PREVIEW_GAMES} primeiras partidas; total_pages é da prévia. "
                              "Veja outra com game.")
        return report, [png for _number, png in result["pages"]]

    def build(self, project_file, overwrite=False):
        project = self._allowed(self._load(project_file)[0])
        for path in project.get("output", []):
            self._target(path, overwrite)
        return book_build.build_book(project, self.notify), []

    def diagram(self, fen="", pgn="", game=1, move="", flip=False, output="", overwrite=False):
        if bool(fen) == bool(pgn):
            raise ValueError("informe fen ou pgn (com game e move)")
        fen = fen or book_build.position_after(self.path(pgn), game, move)
        report = book_build.write_diagram(fen, self._target(output, overwrite), flipped=flip) if output else {
            "fen": fen, "caption": chess_diagrams.position_caption(fen)}
        svg = chess.svg.board(chess.Board(fen), size=480, flipped=flip)
        return report, [book_build.diagram_png(svg, 480)]

    # -- protocolo
    def call(self, name, arguments):
        """Resultado de tools/call. O erro da ferramenta volta como texto, para a IA corrigir a chamada."""
        if name not in self.tools:
            raise RpcError(INVALID_PARAMS, f"ferramenta desconhecida: {name}")
        action, _description, schema = self.tools[name]
        try:
            problems = book_project.check(arguments, schema, "")
            if problems:
                raise ProjectError(problems)
            data, images = action(**arguments)
        except Exception as exc:
            problems = getattr(exc, "problems", None) or [str(exc) or type(exc).__name__]
            return {"content": [{"type": "text", "text": "Erro:\n" + "\n".join(problems)}], "isError": True}
        text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=1)
        return {"content": [{"type": "text", "text": text}, *(_image(png) for png in images)], "isError": False}

    def list_tools(self):
        return [{"name": name, "description": description, "inputSchema": schema}
                for name, (_action, description, schema) in self.tools.items()]

    def handle(self, method, params):
        if method == "initialize":
            asked = params.get("protocolVersion")
            return {"protocolVersion": asked if asked in PROTOCOLS else PROTOCOLS[0],
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "pgn-to-html", "title": "PGN To HTML 2", "version": "2"},
                    "instructions": ai_guide.INSTRUCTIONS + "\nPastas permitidas: " + ", ".join(self.roots)}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": self.list_tools()}
        if method == "tools/call":
            return self.call(params.get("name"), params.get("arguments") or {})
        raise RpcError(METHOD_NOT_FOUND, f"método desconhecido: {method}")


def _css_file(layout):
    path = layout.get("css_file")
    if not path or not os.path.isfile(path):  # ausente: o erro sai ao gerar
        return ""
    with open(path, encoding="utf-8-sig", errors="replace") as file_obj:
        return file_obj.read()


def _refuse_external(css):
    """CSS que busca arquivo ou site: seria ler fora de --root, ou mandar dados para fora, pela previa."""
    plain = re.sub(r"\\([0-9A-Fa-f]{1,6})\s?", lambda match: chr(min(int(match.group(1), 16), 0x10FFFF)), css)
    plain = re.sub(r"/\*.*?\*/", "", plain.replace("\\", ""), flags=re.S)
    if re.search(r"@import|image-set\(|url\(\s*['\"]?\s*(?!data:|#|['\"\s])", plain, re.IGNORECASE):
        raise ProjectError(["layout: o CSS não pode buscar arquivos nem sites (só url(data:...) ou url(#id))."])


def _image(png):
    data, media_type = png, "image/png"
    if len(png) > JPEG_ABOVE:
        from PIL import Image

        buffer = io.BytesIO()
        with Image.open(io.BytesIO(png)) as picture:
            picture.convert("RGB").save(buffer, "JPEG", quality=85, optimize=True)
        data, media_type = buffer.getvalue(), "image/jpeg"
    return {"type": "image", "data": base64.b64encode(data).decode("ascii"), "mimeType": media_type}


def _progress_sender(send, token):
    """Avisos de andamento (notifications/progress), se o cliente pediu com um progressToken."""
    if token is None:
        return lambda message: None
    count = iter(range(1, sys.maxsize))
    return lambda message: send({"jsonrpc": "2.0", "method": "notifications/progress",
                                 "params": {"progressToken": token, "progress": next(count), "message": message}})


def answer(server, line, send):
    """Trata uma linha da entrada; notificacao (sem id) nao tem resposta."""
    request_id = None
    try:
        try:
            message = json.loads(line)
        except ValueError as exc:
            raise RpcError(PARSE_ERROR, f"JSON inválido: {exc}") from exc
        if not isinstance(message, dict) or not isinstance(message.get("method", ""), str):
            raise RpcError(INVALID_REQUEST, "mensagem inválida")
        if "id" not in message or "method" not in message:
            return
        request_id, params = message["id"], message.get("params") or {}
        if not isinstance(params, dict):
            raise RpcError(INVALID_PARAMS, "params deve ser um objeto")
        server.notify = _progress_sender(send, (params.get("_meta") or {}).get("progressToken"))
        send({"jsonrpc": "2.0", "id": request_id, "result": server.handle(message["method"], params)})
    except RpcError as exc:
        send({"jsonrpc": "2.0", "id": request_id, "error": {"code": exc.code, "message": str(exc)}})


def serve(roots, engine="", source=None, target=None):
    """Atende ate o cliente fechar a entrada."""
    missing = next((root for root in roots if not os.path.isdir(root)), None)
    if missing:
        raise ValueError(f"--root: pasta não encontrada: {missing}")
    server = Server(roots, book_build.find_engine(engine) if engine else "")
    source, target = source or sys.stdin.buffer, target or sys.stdout.buffer

    def send(message):
        target.write(json.dumps(message, ensure_ascii=False).encode("utf-8") + b"\n")
        target.flush()

    stdout, sys.stdout = sys.stdout, sys.stderr  # um print perdido nao pode entrar no protocolo
    try:
        for line in source:
            if line.strip():
                answer(server, line, send)
    finally:
        sys.stdout = stdout
    return 0
