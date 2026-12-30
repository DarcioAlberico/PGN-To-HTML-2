# -*- coding: utf-8 -*-
"""Comandos ler, partidas e lote, notas nos lances, título sugerido e capa automática."""
import contextlib
import io
import json
import os

import pytest

import book_batch
import book_build
import cli
import converter
import mcp_server
import pgn_edit
import pgn_parsing
from book_project import ProjectError

GAME = """[White "Ana"]
[Black "Bia"]
[Date "2001.01.01"]
[Result "1-0"]

1. e4 {bom (1. d4)} (1. d4 d5 2. c4) 1... e5! $14 {centro} ; linha 2. a3
% 2. a4
2. Nf3+ {x} (2. f4 exf4 (2... d5 3. exd5) 3. Nf3) Nc6 3. O-O?! 1-0
""".replace("Nf3+", "Bc4").replace("O-O", "Qh5")
OTHER = '[White "Caio"]\n[Black "Davi"]\n[Date "1999.05.05"]\n[ECO "C41"]\n\n1. e4 e5 *\n'
POSITION = '[White "Estudo"]\n[SetUp "1"]\n[FEN "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"]'


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main([str(arg) for arg in args])
    return code, out.getvalue(), err.getvalue()


def write(path, *games):
    path.write_text("\n\n".join(games), encoding="utf-8")
    return path


def moves(text, game=0):
    return pgn_parsing.parse_book(text).entries[game].game.moves


# ---------------------------------------------------------------- notas

@pytest.mark.parametrize("move, index", [("1", 0), ("1...", 1), ("2.", 2), ("2...", 3), ("3", 4), ("", 4)])
def test_nota_cai_no_lance_pedido_e_nao_muda_o_resto(move, index):
    note = {"game": 1, "move": move, "diagram": True, "comment": "nota {nova}"}
    before, after = moves(GAME), moves(pgn_edit.annotate(GAME, [note]))
    assert [item.san for item in after] == [item.san for item in before]
    assert [item.wants_diagram for item in after] == [number == index for number in range(5)]
    assert after[index].comment.endswith("nota (nova)")
    assert after[index].variations == before[index].variations and after[index].nags == before[index].nags


def test_varias_notas_em_varias_partidas():
    text = pgn_edit.annotate(f"{GAME}\n{OTHER}", [
        {"game": 2, "move": "1", "flip": True}, {"game": 1, "move": "0", "comment": "Abertura"},
        {"game": 1, "move": "1", "comment": "A"}, {"game": 1, "move": "1", "exercise": 'Qual "lance"?'}])
    entries = pgn_parsing.parse_book(text).entries
    assert len(entries) == 2 and entries[1].game.moves[0].diagram_flipped
    assert entries[0].game.intro_comment == "Abertura"
    assert entries[0].game.moves[0].exercise_question == "Qual 'lance'?"


@pytest.mark.parametrize("source", [POSITION, POSITION + "\n\n *", POSITION + "\n\n{ [%evp\n0,29]\n[#] 1... ? }"])
def test_nota_em_partida_so_com_posicao(source):
    """O comentário na linha da última tag sumia; linha de comentário com [ não é tag."""
    text = pgn_edit.annotate(source, [{"game": 1, "move": "0", "diagram": True}])
    assert pgn_parsing.parse_book(text).entries[0].game.wants_initial_diagram


@pytest.mark.parametrize("note, expected", [
    ({"game": 9, "diagram": True}, "partida 9 não encontrada"),
    ({"game": 1, "move": "40", "diagram": True}, "não tem o lance 40"),
    ({"game": 1, "move": "Nf3", "diagram": True}, "lance inválido"),
    ({"game": 1}, "diga comment, diagram ou exercise"),
])
def test_nota_errada_diz_qual(note, expected):
    with pytest.raises(ProjectError, match=expected):
        pgn_edit.annotate(GAME, [note])


def test_nota_recusa_partida_com_erro():
    with pytest.raises(ProjectError, match="erro de PGN"):
        pgn_edit.annotate('[White "A"]\n\n1. e4 e5 2. Bh6 *\n', [{"game": 1, "diagram": True}])


def test_notas_no_projeto_e_na_linha_de_comando(tmp_path):
    pgn = write(tmp_path / "p.pgn", GAME)
    project = tmp_path / "l.json"
    project.write_text(json.dumps({"pgn": "p.pgn", "output": ["l.html"], "content": {
        "notes": [{"game": 1, "move": "1", "comment": "Do projeto", "diagram": True}]}}), encoding="utf-8")
    code, out, _err = run("converter", project, "--diagram", "1:2...", "--diagram", "1", "--json")
    assert code == 0 and json.loads(out)["diagrams"] == 3
    assert "Do projeto" in (tmp_path / "l.html").read_text(encoding="utf-8")
    assert pgn.read_text(encoding="utf-8") == GAME
    code, _out, err = run("converter", project, "--diagram", "x")
    assert code == 1 and "PARTIDA:LANCE" in err


# ---------------------------------------------------------------- PGN com defeito

def test_parentese_sobrando_nao_derruba_a_leitura():
    """Quebrava com IndexError no python-chess, em analisar, na prévia e na lista de partidas da janela."""
    broken = "1. e4 (1. Qh8 d5) ) (1. c4)) e5 (1... c5) *\n"
    assert len(list(converter.iter_pgn_games(broken))) == 1
    assert converter.validate_pgn(broken)


# ---------------------------------------------------------------- ler e partidas

def test_ler(tmp_path):
    pgn = write(tmp_path / "p.pgn", OTHER, GAME)
    code, out, _err = run("ler", pgn, "--game", 2, "--json")
    report = json.loads(out)
    assert code == 0 and report["headers"]["White"] == "Ana" and report["moves"] == 5 and "{centro}" in report["pgn"]
    assert run("ler", pgn, "--game", 3)[0] == 1


def test_partidas_junta_ordena_e_tira_repetidas(tmp_path):
    bare = "\n".join(line for line in GAME.splitlines() if not line.startswith("%")).replace("{centro} ", "")
    first, second = write(tmp_path / "a.pgn", bare), write(tmp_path / "b.pgn", GAME, OTHER)
    out = tmp_path / "novo.pgn"
    assert run("partidas", first, second, "-o", out, "--unique", "--sort", "data")[0] == 0
    text = out.read_text(encoding="utf-8")
    assert text.index("Caio") < text.index("Ana") and text.count("[White ") == 2 and "{centro}" in text
    assert run("partidas", first, second, "-o", out)[0] == 1  # existe
    assert run("partidas", first, second, "-o", out, "--force", "--games", "3")[0] == 0
    assert "Caio" in out.read_text(encoding="utf-8")
    code, _out, err = run("partidas", first, "-o", first, "--force")
    assert code == 1 and "próprio arquivo" in err
    assert run("partidas", first, "-o", out, "--force", "--games", "2")[0] == 1


# ---------------------------------------------------------------- titulo e capa

def test_titulo_e_autor_vem_do_nome_do_arquivo(tmp_path):
    pgn = write(tmp_path / "Tal - Ataques.pgn", GAME)
    run(pgn, "-o", tmp_path / "a.html")
    assert "<title>Ataques</title>" in (tmp_path / "a.html").read_text(encoding="utf-8")
    run(pgn, "-o", tmp_path / "a.html", "--title", "Meu")
    assert "<title>Meu</title>" in (tmp_path / "a.html").read_text(encoding="utf-8")


def test_capa_automatica_e_estavel_e_varia():
    def chosen(title, **cover):
        return book_build.auto_template({"book": {"title": title, "author": "A"}, "cover": cover})
    assert chosen("Um") == chosen("Um")
    assert len({chosen(f"Livro {number}") for number in range(20)}) > 15
    layout = book_build.cover.get_template(chosen("Um", image="foto.jpg")).layout
    assert layout.uses_image


# ---------------------------------------------------------------- lote

def test_lote(tmp_path):
    source = tmp_path / "pgns"
    (source / "sub").mkdir(parents=True)
    write(source / "Tal - Ataques.pgn", GAME)
    write(source / "sub" / "Finais.pgn", OTHER)
    model = tmp_path / "modelo.json"
    model.write_text(json.dumps({"pgn": "x.pgn", "output": ["x.pdf"], "book": {"title": "Não usar", "publisher": "Ed"},
                                 "content": {"games": "7"}, "cover": {"template": "auto"}}), encoding="utf-8")
    command = ["lote", source, "-r", "-o", tmp_path / "livros", "--format", "html", "--format", "epub", "--model", model]
    code, out, err = run(*command, "--json")
    report = json.loads(out)
    assert code == 2 and (report["done"], report["failed"]) == (2, 0) and "[2/2]" in err
    assert [book["title"] for book in report["books"]] == ["Ataques", "Finais"]
    assert len(report["warnings"]) == 1 and "sem capa" in report["warnings"][0]
    assert (tmp_path / "livros" / "Tal - Ataques" / "Tal - Ataques.html").is_file()
    assert (tmp_path / "livros" / "sub" / "Finais.epub").is_file()

    assert json.loads(run(*command, "--json")[1])["skipped"] == 2  # nada mudou
    later = os.path.getmtime(tmp_path / "livros" / "sub" / "Finais.epub") + 10
    os.utime(source / "sub" / "Finais.pgn", (later, later))
    code, out, _err = run(*command, "--dry-run", "--json")
    assert [os.path.basename(book["pgn"]) for book in json.loads(out)["books"]] == ["Finais.pgn"]


def test_lote_segue_depois_de_um_erro(tmp_path):
    write(tmp_path / "bom.pgn", GAME)
    write(tmp_path / "ruim.pgn", OTHER)
    code, out, _err = run("lote", tmp_path, "-o", tmp_path / "l", "--format", "html", "--search", "Ana", "--json")
    books = {os.path.basename(book["pgn"]): book for book in json.loads(out)["books"]}
    assert code == 1 and books["bom.pgn"]["status"] == "gerado"
    assert books["ruim.pgn"]["status"] == "erro" and "nenhuma partida" in books["ruim.pgn"]["error"]


def test_lote_recusa_o_que_e_de_um_livro_so(tmp_path):
    write(tmp_path / "a.pgn", GAME)
    for option in (["--title", "X"], ["--games", "1"], ["--diagram", "1:1"]):
        code, _out, err = run("lote", tmp_path, "-o", tmp_path / "l", *option)
        assert code == 1 and option[0] in err
    assert run("lote", tmp_path / "nada", "-o", tmp_path / "l")[0] == 1


def test_lote_nao_mistura_arquivos_de_mesmo_nome():
    books = book_batch.plan([("C:/a/x.pgn", ""), ("C:/b/x.pgn", "")], "saida", ["pdf"])
    assert [os.path.basename(outputs[0]) for _pgn, outputs in books] == ["x.pdf", "x (2).pdf"]


# ---------------------------------------------------------------- MCP

def test_ferramentas_da_ia(tmp_path):
    write(tmp_path / "p.pgn", GAME, OTHER)
    server = mcp_server.Server([str(tmp_path)])

    def call(name, **arguments):
        result = server.call(name, arguments)
        text = result["content"][0]["text"]
        return text if result["isError"] else json.loads(text)
    assert call("ler_partida", pgn="p.pgn", game=1)["moves"] == 5
    assert call("escolher_partidas", pgns=["p.pgn"], output="n.pgn", games="2")["total_games"] == 1
    assert "overwrite" in call("escolher_partidas", pgns=["p.pgn"], output="n.pgn")
    assert "fora das pastas" in call("escolher_partidas", pgns=["../x.pgn"], output="m.pgn")
    assert "fora das pastas" in call("escolher_partidas", pgns=["p.pgn"], output="../m.pgn")
    call("salvar_projeto", project_file="l.json", changes={"pgn": "p.pgn", "output": ["l.html"], "content": {
        "notes": [{"game": 1, "move": "1...", "diagram": True}]}})
    assert call("gerar_livro", project_file="l.json")["diagrams"] == 1
    assert "move" in call("previa", project_file="l.json", changes={"content": {"notes": [{"game": 1, "mov": "1"}]}})
