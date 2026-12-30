# -*- coding: utf-8 -*-
"""Diagramas automáticos, folha de diagramas, prévia de uma partida, leitura em bloco e --watch."""
import contextlib
import io
import json
import os

import pytest

import auto_diagrams
import book_build
import cli
import mcp_server
import pgn_edit
import pgn_parsing

# 30 lances de cavalos indo e voltando: posição legal e nenhuma anotação.
SHUFFLE = ["Nf3 Nf6", "Ng1 Ng8"] * 15


def game(marks=None, tags=""):
    """marks: {(lance, 'w' ou 'b'): texto que vem depois do lance}."""
    marks = marks or {}
    moves = " ".join(f"{number}. {white}{marks.get((number, 'w'), '')} {number}... {black}{marks.get((number, 'b'), '')}"
                     for number, (white, black) in enumerate((pair.split() for pair in SHUFFLE), 1))
    return f'[White "Ana"]\n[Black "Bia"]\n{tags}[Result "1-0"]\n\n{moves} 1-0\n'


def chosen(text, count):
    return auto_diagrams.choose(pgn_parsing.parse_book(text).entries[0].game, count)


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main([str(arg) for arg in args])
    return code, out.getvalue(), err.getvalue()


@pytest.fixture
def pgn(tmp_path):
    path = tmp_path / "Autor - Livro.pgn"
    path.write_text(f"{game({(20, 'w'): ' $4'})}\n{game({(12, 'b'): ' $3'})}", encoding="utf-8")
    return path


# ---------------------------------------------------------------- escolha

def test_lance_bom_mostra_a_posicao_antes_e_erro_a_de_depois():
    assert chosen(game({(12, "b"): " $3"}), 3) == [23]
    assert chosen(game({(20, "w"): " $4"}), 3) == [39]


def test_os_mais_importantes_primeiro_e_separados():
    marks = {(12, "w"): " $2", (13, "w"): " $4", (20, "w"): " $4", (28, "w"): " {" + "x" * 300 + "}"}
    assert chosen(game(marks), 1) == [39]
    assert chosen(game(marks), 2) == [25, 39]
    assert chosen(game(marks), 5) == [25, 39, 55]  # 12 fica a dois meios-lances de 13


def test_abertura_nao_ganha_diagrama_e_partida_sem_nota_ganha_a_posicao_final():
    assert chosen(game({(4, "w"): " $3"}), 2) == [60]
    assert chosen(game(), 2) == [60]
    assert chosen("1. e4 e5 *", 2) == []


def test_salto_da_avaliacao():
    assert chosen(game({(18, "w"): " {[%eval 0.1]}", (18, "b"): " {[%eval 3.4]}"}), 2) == [36]
    assert chosen(game({(18, "b"): " {[%eval #4]}"}), 2) == [36]


def test_conta_os_que_a_partida_ja_tem():
    marks = {(10, "w"): " {#diagram}", (20, "w"): " $4"}
    assert chosen(game(marks), 1) == []
    assert chosen(game(marks), 2) == [39]
    assert chosen(game({(10, "w"): " {#diagram}"}), 3) == []  # não acrescenta a posição final


def test_no_livro_e_so_nas_partidas_escolhidas(pgn, tmp_path):
    original = pgn.read_text(encoding="utf-8")
    code, out, _err = run(pgn, "-o", tmp_path / "l.html", "--auto-diagrams", 2, "--games", 2, "--json")
    assert code == 0 and json.loads(out)["diagrams"] == 1
    assert pgn.read_text(encoding="utf-8") == original
    assert run(pgn, "-o", tmp_path / "l.html", "--auto-diagrams", 99)[0] == 1


@pytest.mark.parametrize("raw, clean", [
    ("melhor é 18.Qxe7 +- [%diag]", "melhor é 18.Qxe7 +-"), (", e ganham: [%diag flip]", ", e ganham:"),
    ("ganha +- #diagram", "ganha +-"), ("#diagram -+ decide", "-+ decide"), ("#diagram - legenda", "legenda"),
    ("veja: #diagram", "veja"),
])
def test_marcador_nao_leva_o_simbolo_da_avaliacao(raw, clean):
    """'+-' (vantagem decisiva) virava '+' em todo comentário com marcador."""
    assert pgn_parsing.strip_diagram_marker(raw) == clean


def test_partida_ilegivel_fica_como_esta():
    broken = '[White "A"]\n\n1. e4 e5 2. Bh6 *\n'
    assert pgn_edit.annotate(broken, [{"game": 1, "diagram": True}], skip_unreadable=True) == broken


# ---------------------------------------------------------------- folha

def test_lista_e_folha(pgn, tmp_path):
    sheet = tmp_path / "f.png"
    code, out, _err = run("diagramas", pgn, "--auto-diagrams", 2, "--sheet", sheet, "--json")
    report = json.loads(out)
    assert code == 0 and [(item["game"], item["move"]) for item in report["diagrams"]] == [(1, "20.Ng1"), (2, "12.Ng1")]
    assert sheet.read_bytes().startswith(b"\x89PNG")
    assert json.loads(run("diagramas", pgn, "--json")[1])["total"] == 0


def test_lista_tem_os_mesmos_diagramas_do_livro(tmp_path):
    fen = '[SetUp "1"]\n[FEN "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"]\n'
    source = tmp_path / "p.pgn"
    source.write_text(game({(15, "b"): " {#diagram}"}, fen) + "\n" + game({(3, "w"): " {[%diag flip]}"}), encoding="utf-8")
    project = {"pgn": str(source), "output": [str(tmp_path / "l.html")], "layout": {"flip": True}}
    found = book_build.list_diagrams(project)
    assert len(found) == book_build.build_book(project)["diagrams"] == 3
    assert [(item["move"], item["flip"]) for item in found] == [("0", False), ("15...Nf6", False), ("3.Nf3", False)]


# ---------------------------------------------------------------- previa de uma partida

def test_previa_de_uma_partida_comeca_nela(pgn, tmp_path):
    result = book_build.preview_pages({"pgn": str(pgn)}, "1", game=2)
    first, _png = result["pages"][0]
    assert first > 1 and not result["partial"]  # depois da folha de rosto
    assert run("previa", pgn, "-o", tmp_path / "x", "--game", 9)[0] == 1


# ---------------------------------------------------------------- watch

def test_watch_gera_de_novo_quando_muda_e_segue_depois_do_erro(pgn, tmp_path, monkeypatch):
    project = tmp_path / "l.json"
    project.write_text(json.dumps({"pgn": pgn.name, "output": ["l.html"]}), encoding="utf-8")
    args = cli.build_parser().parse_args(["converter", str(project), "--watch"])
    built = []
    monkeypatch.setattr(cli, "_convert_once", lambda args: built.append(cli.cli_options.project_from(args.entrada, args)) or 0)
    good = project.read_text(encoding="utf-8")

    def touch(path, text, step):
        path.write_text(text, encoding="utf-8")
        os.utime(path, (step * 100, step * 100))
    steps = iter([
        lambda: None,  # nada mudou
        lambda: touch(pgn, game(), 1),
        lambda: touch(project, "{quebrado", 2),
        lambda: touch(project, good, 3),
    ])

    def wait(_seconds):
        step = next(steps, None)
        if step is None:
            raise KeyboardInterrupt
        step()
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        assert cli._watch(args, wait) == 0
    assert len(built) == 3 and "não é um JSON válido" in err.getvalue()


# ---------------------------------------------------------------- MCP

def test_ferramentas_da_ia(pgn, tmp_path):
    server = mcp_server.Server([str(tmp_path)])

    def call(name, **arguments):
        content = server.call(name, arguments)
        text = content["content"][0]["text"]
        return (text if content["isError"] else json.loads(text)), len(content["content"]) - 1
    assert [item["number"] for item in call("ler_partida", pgn=pgn.name, games="1-2")[0]["games"]] == [1, 2]
    assert "até 8" in call("ler_partida", pgn=pgn.name, games="1-9")[0]
    assert "game" in call("ler_partida", pgn=pgn.name)[0]
    call("salvar_projeto", project_file="l.json", changes={"pgn": pgn.name, "content": {"auto_diagrams": 1}})
    report, images = call("ver_diagramas", project_file="l.json")
    assert (report["total"], images) == (2, 1)
    report, images = call("ver_diagramas", project_file="l.json", changes={"content": {"auto_diagrams": 0}})
    assert (report["total"], images) == (0, 0)
    assert call("ver_diagramas", project_file="l.json", games="2")[0]["total"] == 1
    assert call("previa", project_file="l.json", game=2, pages="1")[1] == 1
