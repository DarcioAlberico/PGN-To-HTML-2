# -*- coding: utf-8 -*-
"""Projeto do livro (book_project) e motor sem janela (book_build), pela linha de comando."""
import contextlib
import io
import json
import re
import sys
import zipfile

import pytest

import book_build
import book_project
import cli
from book_project import ProjectError

GAME = '[Event "{event}"]\n[White "{white}"]\n[Black "Bia"]\n[Result "1-0"]\n[ECO "C41"]\n\n1. e4 e5 2. Nf3 {{#diagram}} d6 1-0\n\n'
PGN = "".join(GAME.format(event=f"Torneio {n}", white=name) for n, name in enumerate(("Ana", "Caio", "Davi", "Eva"), 1))


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main([str(arg) for arg in args])
    return code, out.getvalue(), err.getvalue()


def run_json(*args):
    code, out, _err = run(*args, "--json")
    return code, json.loads(out)


@pytest.fixture
def pgn(tmp_path):
    path = tmp_path / "Souza - Partidas.pgn"
    path.write_text(PGN, encoding="utf-8")
    return path


# ---------------------------------------------------------------- validacao

@pytest.mark.parametrize("project, expected", [
    ({"boook": {}}, "boook: campo desconhecido. Você quis dizer book"),
    ({"layout": {"theme": "magazin"}}, "Você quis dizer magazine"),
    ({"cover": {"bg": "azul"}}, "cover.bg: formato inválido"),
    ({"cover": {"title_scale": 3}}, "fora do intervalo"),
    ({"timestamp": "sim"}, "timestamp: deveria ser true ou false"),
    ({"content": {"inline_limit": True}}, "número inteiro"),
    ({"output": ["livro.txt"]}, "não suportado"),
    ({"pgn": "a.pgn", "layout": {"css_file": "x.html"}, "output": ["x.html"]}, "próprio arquivo de entrada"),
])
def test_projeto_invalido_diz_o_campo(project, expected):
    with pytest.raises(ProjectError) as raised:
        book_project.validate(project)
    assert expected in str(raised.value)


def test_validacao_mostra_todos_os_problemas_de_uma_vez():
    with pytest.raises(ProjectError) as raised:
        book_project.validate({"cover": {"bg": "x", "align": "meio"}, "layout": {"theme": "z"}})
    assert len(raised.value.problems) == 3


def test_numeros_de_partidas():
    assert book_project.parse_numbers("1-3, 7;2") == [1, 2, 3, 7]
    for text in ("", "0", "3-1", "a", "1-999999999"):
        with pytest.raises(ProjectError):
            book_project.parse_numbers(text)


def test_gravar_e_ler_mantem_o_projeto_e_usa_caminhos_relativos(tmp_path):
    project = {"pgn": str(tmp_path / "a.pgn"), "output": [str(tmp_path / "s" / "l.pdf")],
               "cover": {"svg": "<svg/>", "image": str(tmp_path / "f.png")}}
    path = tmp_path / "l.json"
    saved = book_project.save(project, str(path))
    assert (saved["pgn"], saved["output"], saved["cover"]["svg"]) == ("a.pgn", ["s/l.pdf"], "<svg/>")
    assert book_project.load(str(path)) == {"version": 1, **project}


def test_todo_campo_da_capa_chega_as_escolhas_da_capa(tmp_path):
    """Campo novo no esquema sem par em CoverSettings seria ignorado em silencio."""
    import cover

    names = {book_build._COVER_FIELDS.get(name, name) for name in book_project.COVER_SCHEMA["properties"]} - {"svg"}
    assert names == set(cover.CoverSettings().to_dict())


# ---------------------------------------------------------------- converter

def test_forma_curta_e_comando_converter_dao_o_mesmo_livro(pgn, tmp_path):
    for folder, command in (("a", []), ("b", ["converter"])):
        assert run(*command, pgn, "-o", tmp_path / folder / "l.html", "--no-timestamp", "--theme", "revista")[0] == 0
    assert (tmp_path / "a/l.html").read_bytes() == (tmp_path / "b/l.html").read_bytes()


def test_indices_pelo_projeto(pgn, tmp_path):
    project = {"pgn": str(pgn), "output": [str(tmp_path / "livro.html")], "book": {"index": "players"}}
    book_build.build_book(project)
    html = (tmp_path / "livro.html").read_text(encoding="utf-8")
    assert 'id="index-players"' in html and 'id="index-openings"' not in html


def test_html_leva_os_diagramas_que_referencia(pgn, tmp_path):
    out = tmp_path / "saida" / "l.html"
    assert run(pgn, "-o", out)[0] == 0
    sources = re.findall(r'<img src="([^"]+)"', out.read_text(encoding="utf-8"))
    assert sources and all((out.parent / source).is_file() for source in sources)


def test_varias_saidas_e_tema_com_variavel(pgn, tmp_path):
    code, report = run_json("converter", pgn, "-o", tmp_path / "l.html", "-o", tmp_path / "l.epub",
                            "--theme", "night", "--comments", "plain", "--var", "accent=#FFCC00")
    assert (code, report["ok"], report["games"], report["diagrams"]) == (0, True, 4, 4)
    assert "--book-accent: #FFCC00;" in (tmp_path / "l.html").read_text(encoding="utf-8")
    with zipfile.ZipFile(tmp_path / "l.epub") as book:
        assert "#FFCC00" in book.read("EPUB/style/style.css").decode("utf-8")


def test_partidas_por_numero_e_por_busca(pgn, tmp_path):
    out = tmp_path / "l.html"
    assert run_json(pgn, "-o", out, "--games", "2-3")[1]["games"] == 2
    assert run_json(pgn, "-o", out, "--search", "eva")[1]["games"] == 1
    code, report = run_json(pgn, "-o", out, "--games", "9")
    assert code == 1 and "partida 9" in report["error"]["message"]


def test_docx_avisa_que_nao_usa_o_tema(pgn, tmp_path):
    code, _out, err = run(pgn, "-o", tmp_path / "l.docx", "--theme", "night")
    assert code == 2 and "DOCX não usa tema" in err
    assert run(pgn, "-o", tmp_path / "l.docx")[0] == 0


@pytest.mark.parametrize("options, expected", [
    (["--var", "acent=#000000"], "Você quis dizer accent"),
    (["--var", "accent=red;} body{"], "valor inválido"),
    (["--var", "accent"], "NOME=VALOR"),
    (["--theme", "revitsa"], "tema desconhecido"),
    (["--cover-set", "pages=muitas", "--author", "A"], "cover.pages: deveria ser um número inteiro"),
    (["--cover", "cavallo", "--author", "A"], "cavalo"),
    (["--cover", "cavalo.marino", "--author", "A"], "Você quis dizer marinho"),
    (["--cover", "cavalo", "--author", " "], "autor"),
    (["--engine", "motor-que-nao-existe"], "motor não encontrado"),
    (["--depth", "9"], "informe o executável"),
])
def test_opcao_errada_nao_grava_nada(pgn, tmp_path, options, expected):
    out = tmp_path / "l.html"
    code, _out, err = run(pgn, "-o", out, *options)
    assert code == 1 and expected in err
    assert not out.exists()


def test_css_nao_fecha_o_style(pgn, tmp_path):
    css = tmp_path / "x.css"
    css.write_text("</style><script>1</script>", encoding="utf-8")
    code, _out, err = run(pgn, "-o", tmp_path / "l.html", "--css", css)
    assert code == 1 and "</style>" in err


def test_variaveis_ilegiveis_geram_aviso(pgn, tmp_path):
    code, _out, err = run(pgn, "-o", tmp_path / "l.html", "--var", "ink=#aaa", "--var", "bg=#ffffff")
    assert code == 2 and "Contraste baixo entre ink" in err


def test_motor_uci_de_verdade_entra_no_livro(pgn, tmp_path, monkeypatch):
    """Motor minimo num processo a parte: a opcao --engine chega ate a analise."""
    engine = tmp_path / "motor.py"
    engine.write_text(
        "import sys\n"
        "for line in sys.stdin:\n"
        "    command = line.split()\n"
        "    if command[:1] == ['uci']: print('id name T\\nuciok', flush=True)\n"
        "    elif command[:1] == ['isready']: print('readyok', flush=True)\n"
        "    elif command[:1] == ['go']: print('info depth 1 score cp 77\\nbestmove 0000', flush=True)\n"
        "    elif command[:1] == ['quit']: break\n", encoding="utf-8")
    import chess.engine

    original = chess.engine.SimpleEngine.popen_uci
    monkeypatch.setattr(chess.engine.SimpleEngine, "popen_uci",
                        lambda path, **options: original([sys.executable, path], **options))
    out = tmp_path / "l.html"
    assert run(pgn, "-o", out, "--games", "1", "--engine", engine, "--depth", "3")[0] == 0
    assert "0.77" in out.read_text(encoding="utf-8")


# ---------------------------------------------------------------- projeto

def test_projeto_novo_sugere_titulo_e_gera_o_livro(pgn, tmp_path):
    path = tmp_path / "livro.json"
    assert run("projeto", "novo", pgn, "-o", path, "--book", tmp_path / "l.html", "--cover", "cavalo")[0] == 0
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["book"] == {"title": "Partidas", "author": "Souza"}
    assert run_json("projeto", "validar", path) == (0, {"ok": True, "games": 4, "warnings": []})
    assert run("converter", path)[0] == 0
    assert 'class="book-cover"' in (tmp_path / "l.html").read_text(encoding="utf-8")


def test_projeto_novo_nao_apaga_arquivo_existente(pgn, tmp_path):
    path = tmp_path / "livro.json"
    path.write_text("{}", encoding="utf-8")
    assert run("projeto", "novo", pgn, "-o", path)[0] == 1
    assert path.read_text(encoding="utf-8") == "{}"


def test_projeto_vale_de_qualquer_pasta(pgn, tmp_path, monkeypatch):
    path = tmp_path / "livro.json"
    run("projeto", "novo", pgn, "-o", path, "--book", tmp_path / "l.html")
    (tmp_path / "outra").mkdir()
    monkeypatch.chdir(tmp_path / "outra")
    assert run("converter", path)[0] == 0
    assert (tmp_path / "l.html").is_file()


def test_validar_projeto_acha_o_que_so_se_ve_abrindo_os_arquivos(pgn, tmp_path):
    path = tmp_path / "livro.json"
    for section, expected in (({"content": {"games": "8"}}, "partida 8"), ({"layout": {"variables": {"x": "1"}}}, "x"),
                              ({"cover": {"image": "nada.png"}}, "nada.png")):
        book = {"pgn": pgn.name, "book": {"title": "T", "author": "A"}, **section}
        path.write_text(json.dumps(book), encoding="utf-8")
        code, report = run_json("projeto", "validar", path)
        assert code == 1 and expected in report["error"]["message"]


def test_esquema_e_json():
    assert json.loads(run("projeto", "esquema")[1])["properties"]["cover"]


# ---------------------------------------------------------------- capa, previa, PGN e opcoes

def test_capa_avulsa_e_completa(tmp_path):
    from PIL import Image

    options = ["--title", "Finais", "--author", "Ana", "--cover", "medalhao.noite"]
    assert run("capa", "-o", tmp_path / "c.png", *options)[0] == 0
    code, report = run_json("capa", "-o", tmp_path / "f.png", "--full", "--cover-set", "pages=200", *options)
    assert code == 0 and report["spine_mm"] == 10.0
    with Image.open(tmp_path / "c.png") as front, Image.open(tmp_path / "f.png") as full:
        assert front.width < front.height and full.width > full.height


def test_capa_avisa_opcao_que_o_estilo_ignora(tmp_path):
    code, _out, err = run("capa", "-o", tmp_path / "c.svg", "--title", "T", "--author", "A", "--cover", "minimalista",
                          "--cover-set", "position=8/8/8/4k3/8/8/4P3/4K3 w - - 0 1")
    assert code == 2 and "não mostra posição" in err


def test_capas_filtra_e_monta_a_folha(tmp_path):
    from PIL import Image

    code, report = run_json("capas", "--layout", "cavalo", "-n", "3", "--sheet", tmp_path / "f.png")
    ids = [item["id"] for item in report["templates"]]
    assert code == 0 and len(set(ids)) == 3 and all(item.startswith("cavalo.") for item in ids)
    assert len({item.split(".")[1] for item in ids}) > 1  # cores diferentes, para comparar
    with Image.open(tmp_path / "f.png") as sheet:
        assert sheet.width > 700
    assert run("capas", "--palette", "azul")[0] == 1


def test_previa_em_png_so_das_primeiras_partidas(pgn, tmp_path):
    from PIL import Image

    code, report = run_json("previa", pgn, "-o", tmp_path / "p", "--pages", "1-2", "--width", "300")
    assert code == 0 and report["partial"]
    with Image.open(tmp_path / "p" / "pagina-001.png") as page:
        assert page.size == (300, 424)
        assert len(page.convert("L").getcolors()) > 5  # ha texto na pagina


def test_analisar_e_validar(pgn, tmp_path):
    code, report = run_json("analisar", pgn, "--search", "caio")
    assert (code, report["total_games"], report["games"][0]["number"]) == (0, 1, 2)
    bad = tmp_path / "ruim.pgn"
    bad.write_text('[White "A"]\n[Black "B"]\n[Result "*"]\n\n1. e4 e5 2. Bh6 *\n', encoding="utf-8")
    code, report = run_json("validar", bad)
    assert code == 2 and any(issue["severity"] == "error" for issue in report["issues"])


def test_diagrama_da_partida(pgn, tmp_path):
    out = tmp_path / "d.png"
    fens = [run_json("diagrama", "--pgn", pgn, "-o", out, *move)[1]["fen"].split()[0]
            for move in (["--move", "1"], ["--move", "1..."], [])]
    assert fens == ["rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR", "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR",
                    "rnbqkbnr/ppp2ppp/3p4/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R"]
    assert out.read_bytes().startswith(b"\x89PNG")
    for wrong in (["--move", "40"], ["--move", "x"], ["--game", "9"]):
        assert run("diagrama", "--pgn", pgn, "-o", out, *wrong)[0] == 1
    assert run("diagrama", "nada", "-o", out)[0] == 1


def test_toda_opcao_listada_e_aceita():
    found = book_build.options()
    for theme in found["temas"]:
        for comments in found["comentarios"]:
            assert book_build.theme_css({"theme": theme["id"], "comments": comments["id"]}, "classic")
    for layout in found["estilos-de-capa"]:
        assert book_build.resolve_template(layout["id"]).startswith(layout["id"] + ".")
    assert book_build.book_css({"layout": {"variables": found["variaveis"]}})
    assert run("opcoes", "tema")[0] == 1


def test_css_e_guia(tmp_path):
    assert "--book-bg" in run("css", "--theme", "sepia")[1]
    assert run("css", "--theme", "sepia", "-o", tmp_path / "x.css")[0] == 0
    assert "text-box" in run("guia")[1]


def test_ajuda_de_todos_os_comandos():
    commands = cli.build_parser().commands
    for command in commands:
        with contextlib.redirect_stdout(io.StringIO()) as out, pytest.raises(SystemExit) as raised:
            cli.main([command, "--help"])
        assert raised.value.code == 0 and command in out.getvalue()
