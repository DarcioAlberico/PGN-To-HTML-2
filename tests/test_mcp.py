# -*- coding: utf-8 -*-
"""Servidor MCP: protocolo, ferramentas e os limites do que a IA pode ler e gravar."""
import base64
import io
import json
import os
import subprocess
import sys

import pytest

import mcp_server
from conftest import PROJECT_DIR, child_env

PGN = '[White "Ana"]\n[Black "Bia"]\n[Result "1-0"]\n\n1. e4 e5 2. Nf3 {#diagram} d6 1-0\n'


@pytest.fixture
def folder(tmp_path):
    root = tmp_path / "livros"
    root.mkdir()
    (root / "p.pgn").write_text(PGN, encoding="utf-8")
    return root


@pytest.fixture
def server(folder):
    return mcp_server.Server([str(folder)])


def call(server, name, **arguments):
    result = server.call(name, arguments)
    text = result["content"][0]["text"]
    if result["isError"]:
        return text, []
    images = [base64.b64decode(item["data"]) for item in result["content"][1:]]
    return json.loads(text), images


def new_project(server, **changes):
    return call(server, "salvar_projeto", project_file="l.json", changes={
        "pgn": "p.pgn", "output": ["l.html"], "book": {"title": "T", "author": "A"}, **changes})[0]


def talk(server_lines, roots):
    output = io.BytesIO()
    source = [line if isinstance(line, bytes) else json.dumps(line).encode() for line in server_lines]
    mcp_server.serve(roots, source=source, target=output)
    return [json.loads(line) for line in output.getvalue().splitlines()]


def test_protocolo(folder):
    answers = talk([
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": "x", "method": "ping"},
        {"jsonrpc": "2.0", "id": 2, "method": "nada"},
        b"{quebrado", b"[]", b"",
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "nada"}},
        {"jsonrpc": "2.0", "id": 4, "method": "initialize", "params": {"protocolVersion": "1999-01-01"}},
    ], [str(folder)])
    assert [answer["id"] for answer in answers] == [1, "x", 2, None, None, 3, 4]
    assert answers[0]["result"]["protocolVersion"] == "2025-03-26"
    assert [answer["error"]["code"] for answer in answers[2:6]] == [-32601, -32700, -32600, -32602]
    assert answers[6]["result"]["protocolVersion"] == mcp_server.PROTOCOLS[0]


def test_ferramentas_descritas(server):
    for tool in server.list_tools():
        assert tool["description"] and tool["inputSchema"]["type"] == "object"
        json.dumps(tool)


def test_fluxo_inteiro_ate_o_livro(server, folder):
    assert call(server, "analisar_pgn", pgn="p.pgn")[0]["total_games"] == 1
    new_project(server, cover={"template": "cavalo"})
    data = new_project(server, layout={"theme": "night"})
    assert data["project"]["cover"] == {"template": "cavalo"}  # a segunda chamada so mudou o tema
    report, images = call(server, "capa", project_file="l.json", cover={"template": "medalhao.noite"})
    assert report["design"].startswith("medalhao.noite.") and len(images) == 1
    own = '<svg viewBox="0 0 1200 1697"><text x="100" y="200">{title} {author}</text></svg>'
    assert call(server, "capa", project_file="l.json", cover={"svg": own})[0]["design"] == "svg"
    report, images = call(server, "previa", project_file="l.json", pages="1-2")
    assert report["pages"] == [1, 2] and len(images) == 2
    assert call(server, "gerar_livro", project_file="l.json")[0]["games"] == 1
    assert (folder / "l.html").is_file()
    assert "overwrite" in call(server, "gerar_livro", project_file="l.json")[0]
    assert call(server, "gerar_livro", project_file="l.json", overwrite=True)[0]["games"] == 1


def test_comparar_capas(server):
    report, images = call(server, "comparar_capas", category="pecas", count=4)
    assert len(report["templates"]) == 4 and len(images) == 1
    report, _images = call(server, "comparar_capas", templates=["cavalo.noite", "dama"])
    assert [name.split(".")[0] for name in report["templates"]] == ["cavalo", "dama"]


def test_diagrama_devolve_o_fen(server):
    report, images = call(server, "diagrama", pgn="p.pgn", move="1")
    assert report["fen"].startswith("rnbqkbnr/pppppppp/8/8/4P3") and images[0].startswith(b"\x89PNG")


def test_nada_fora_das_pastas_permitidas(server, folder):
    outside = folder.parent / "fora.pgn"
    outside.write_text(PGN, encoding="utf-8")
    sibling = folder.parent / "livros2"
    sibling.mkdir()
    for path in ("../fora.pgn", str(outside), str(sibling / "x.pgn")):
        assert "fora das pastas" in call(server, "analisar_pgn", pgn=path)[0]
    book = {"title": "T", "author": "A"}
    assert "fora das pastas" in call(server, "capa", book=book, output="../c.png")[0]
    assert "fora das pastas" in call(server, "capa", book=book, cover={"image": "../f.png"})[0]
    for changes in ({"output": ["../l.html"]}, {"pgn": "../fora.pgn"}, {"layout": {"css_file": "../x.css"}},
                    {"cover": {"svg": "../x.svg"}}):
        assert "fora das pastas" in new_project(server, **changes)
    # Um projeto escrito por fora tambem e conferido na hora de gerar.
    (folder / "m.json").write_text(json.dumps({"pgn": "../fora.pgn", "output": ["l.html"]}), encoding="utf-8")
    assert "fora das pastas" in call(server, "gerar_livro", project_file="m.json")[0]


@pytest.mark.parametrize("css", [
    "body{background:url(file:///C:/x.png)}", "body{background:url( 'http://x.com/a' )}", '@import "x.css";',
    r"body{background:u\72 l(http://x.com)}", "body{background:url(//x.com)}", "body{background:URL(../x.png)}",
])
def test_css_nao_busca_nada_de_fora(server, folder, css):
    assert "CSS não pode buscar" in new_project(server, layout={"css": css})
    (folder / "x.css").write_text(css, encoding="utf-8")
    assert "CSS não pode buscar" in new_project(server, layout={"css_file": "x.css"})


def test_css_comum_passa(server):
    css = "p{color:#111} .toc::before{content:'\\2022'} hr{background:url(data:image/png;base64,AAAA)}"
    assert new_project(server, layout={"css": css})["project"]["layout"]["css"] == css


def test_motor_so_o_do_servidor(folder, server):
    assert "--engine" in new_project(server, engine={"depth": 3})
    allowed = mcp_server.Server([str(folder)], engine="C:/motor.exe")
    assert allowed._allowed({"engine": {"path": "C:/outro.exe"}})["engine"]["path"] == "C:/motor.exe"


def test_json_que_nao_e_projeto_fica_intacto(server, folder):
    (folder / "l.json").write_text('{"meu": 1}', encoding="utf-8")
    for replace in (False, True):
        text = call(server, "salvar_projeto", project_file="l.json", changes={}, replace=replace)[0]
        assert "campo desconhecido" in text
    assert (folder / "l.json").read_text(encoding="utf-8") == '{"meu": 1}'


def test_erro_da_ferramenta_volta_como_texto(server):
    assert "pgn" in call(server, "analisar_pgn")[0]
    assert "campo desconhecido" in call(server, "opcoes", secao="temas")[0]
    assert "projeto não encontrado" in call(server, "previa", project_file="x.json")[0]


def test_andamento_so_para_quem_pediu(folder, server):
    new_project(server)
    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": "gerar_livro", "arguments": {"project_file": "l.json"}, "_meta": {"progressToken": "t"}}}
    *progress, answer = talk([request], [str(folder)])
    assert progress and all(item["params"]["progressToken"] == "t" for item in progress)
    assert not answer["result"]["isError"]


def test_processo_de_verdade_com_acentos(folder):
    lines = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
             {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
                 "name": "capa", "arguments": {"book": {"title": "Ópera", "author": "José"}, "output": "ópera.png"}}}]
    done = subprocess.run([sys.executable, os.path.join(PROJECT_DIR, "cli.py"), "mcp", "--root", str(folder)],
                          input="\n".join(json.dumps(line) for line in lines).encode(), capture_output=True, timeout=60,
                          env=child_env())
    answers = [json.loads(line) for line in done.stdout.decode("utf-8").splitlines()]
    assert done.returncode == 0 and len(answers) == 2, done.stderr
    assert not answers[1]["result"]["isError"] and (folder / "ópera.png").is_file()
