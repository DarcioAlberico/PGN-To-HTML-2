# -*- coding: utf-8 -*-
"""Capítulos do projeto e do PGN nos quatro formatos, e marcadores do PDF."""
import contextlib
import io
import json
import re
import zipfile

import docx
import pytest
from pypdf import PdfReader

import book_build
import chapter_plan
import chapters
import cli
import converter
from book_project import ProjectError


def entry(white="Ana", black="Bia", moves="1. e4 e5", **tags):
    lines = "".join(f'[{name} "{value}"]\n' for name, value in {"White": white, "Black": black, **tags}.items())
    return f"{lines}\n{moves} *\n\n"


BOOK = (entry("Prefácio", "?", "{Primeiro <b>.\n\nSegundo.}") + entry(Event="Rio", Date="1997.01.01", ECO="B90")
        + entry("Capítulo 2", "O ataque", "{Texto.}") + entry("Caio", Event="Rio", Date="1998.??.??", ECO="B33")
        + entry("Davi", Event="Lima", Date="1998.??.??", ECO="C50"))


@pytest.fixture
def pgn(tmp_path):
    path = tmp_path / "Autor - Livro.pgn"
    path.write_text(BOOK, encoding="utf-8")
    return path


def planned(selected=None, text=BOOK, **content):
    found, games, notes = chapter_plan.plan(content, text, selected)
    return [(chapter.title, chapter.game) for chapter in found], games, notes


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main([str(arg) for arg in args])
    return code, out.getvalue(), err.getvalue()


# ---------------------------------------------------------------- de onde vem

def test_entradas_de_texto_viram_capitulos():
    assert planned(chapters_by="titles") == ([("Prefácio", 1), ("Capítulo 2", 3)], {2, 4, 5}, [])
    found = chapter_plan.plan({"chapters_by": "titles"}, BOOK)[0]
    assert found[0].text == ("Primeiro <b>.", "Segundo.") and found[1].subtitle == "O ataque"


def test_posicao_ou_lance_nao_e_capitulo():
    fen = {"SetUp": "1", "FEN": "8/8/8/4k3/8/8/4K3/4R3 w - - 0 1"}
    text = entry("Final 1", "?", "{Texto}", **fen) + entry("Capítulo", "?", "{x} 1. e4") + entry("?", "?", "{solto}")
    assert planned(text=text, chapters_by="titles")[0] == []
    assert planned(text=entry("Nota", "?", "1. -- {Texto}"), chapters_by="titles")[0] == [("Nota", 1)]


@pytest.mark.parametrize("by, titles", [
    ("event", [("Rio", 2), ("Outras partidas", 3), ("Rio", 4), ("Lima", 5)]),
    ("year", [("1997", 2), ("Outras partidas", 3), ("1998", 4)]),
])
def test_um_capitulo_a_cada_mudanca(by, titles):
    assert planned(chapters_by=by)[0] == titles


def test_titulo_repetido_e_pgn_sem_capitulo_avisam():
    assert "título repetido" in planned(chapters_by="event")[2][0]
    assert "Nenhum capítulo" in planned(text=entry(), chapters_by="titles")[2][0]


def test_so_os_capitulos_das_partidas_escolhidas():
    own = [{"title": "A", "before": 1}, {"title": "B", "before": 1}, {"title": "C", "before": 4}, {"title": "Fim"}]
    assert planned({2}, chapters=own)[0] == [("A", 1), ("B", 1), ("Fim", None)]
    assert planned({5}, chapters=own)[0] == [("C", 4), ("Fim", None)]


def test_capitulo_do_projeto_vem_antes_do_pgn_e_erros_dizem_o_campo():
    own = [{"title": "Fim"}, {"title": "Meu", "before": 3}]
    assert planned(chapters=own, chapters_by="titles")[0] == [("Prefácio", 1), ("Meu", 3), ("Capítulo 2", 3), ("Fim", None)]
    with pytest.raises(ProjectError, match=r"chapters\[0\].before: partida 9"):
        planned(chapters=[{"title": "X", "before": 9}])
    with pytest.raises(ProjectError, match="informe o título"):
        planned(chapters=[{"title": " "}])


# ---------------------------------------------------------------- nos blocos

def test_grupo_sem_partida_no_livro_sai(tmp_path):
    result = converter.convert_pgn(entry(), str(tmp_path))
    chapters.insert(result, [chapters.Chapter("Vazio", game=1, grouped=True), chapters.Chapter("Cheio", game=1, grouped=True),
                             chapters.Chapter("Fim", game=9, grouped=True)])
    assert [part.title for part in chapters.parts(result.blocks, result.summaries)] == ["Cheio"]
    assert result.block_titles[0] == "Cheio" and len(result.block_elements) == len(result.blocks) == 2


def test_livro_sem_capitulo_nao_muda():
    assert chapters.join_blocks(["a", "b"]) == "a<hr>b" and chapters.style_html(["a"]) == ""


# ---------------------------------------------------------------- nos formatos

@pytest.fixture
def book(pgn, tmp_path):
    outputs = [str(tmp_path / f"l.{kind}") for kind in ("html", "epub", "docx", "pdf")]
    report = book_build.build_book({
        "pgn": str(pgn), "output": outputs, "book": {"title": "L", "author": "A", "index": "both"},
        "content": {"chapters_by": "titles", "chapters": [{"title": "Fim & <i>", "text": "Adeus."}]}})
    assert (report["chapters"], report["games"], report["warnings"]) == (3, 3, [])
    return tmp_path


def test_html(book):
    page = (book / "l.html").read_text(encoding="utf-8")
    assert '<h2>Prefácio</h2><p class="chapter-text">Primeiro &lt;b&gt;.</p><p class="chapter-text">Segundo.</p>' in page
    assert re.search(r'toc-chapter"><a href="#chapter-1">Prefácio</a><ol><li value="2"><a href="#game-2">', page)
    assert '<a href="#chapter-3">Fim &amp; &lt;i&gt;</a></li>' in page
    assert page.index('id="game-2"') < page.index('id="chapter-2"') < page.index('id="game-4"') < page.index('id="chapter-3"')
    assert page.count("<hr>") == 1  # so entre as partidas 4 e 5


def test_epub(book):
    with zipfile.ZipFile(book / "l.epub") as epub:
        nav = re.sub(r"\s+", "", epub.read("EPUB/nav.xhtml").decode())
        assert ".book-chapter" in epub.read("EPUB/style/style.css").decode()
    assert '<ahref="p1.xhtml">Prefácio</a><ol><li><ahref="p2.xhtml">' in nav
    assert "<ol/>" not in nav and "<ol></ol>" not in nav


def test_docx(book):
    levels = [(paragraph.text, level[0]) for paragraph in docx.Document(str(book / "l.docx")).paragraphs
              if (level := paragraph._p.xpath("./w:pPr/w:outlineLvl/@w:val"))]
    assert [level for _text, level in levels] == ["0", "1", "0", "1", "1", "0"]
    assert levels[0][0] == "Prefácio" and levels[-1][0] == "Fim & <i>"


def test_pdf(book):
    reader = PdfReader(book / "l.pdf")
    outline = [[child.title for child in item] if isinstance(item, list) else item.title for item in reader.outline]
    assert outline[:5] == ["Prefácio", ["Ana – Bia [B90]"], "Capítulo 2", ["Caio – Bia [B33]", "Davi – Bia [C50]"], "Fim & <i>"]
    assert outline[5:] == ["Índice de jogadores", "Índice de aberturas"]
    for item in (reader.outline[0], reader.outline[2]):
        assert item.title in reader.pages[reader.get_destination_page_number(item)].extract_text()


# ---------------------------------------------------------------- linha de comando

def test_linha_de_comando_soma_aos_capitulos_do_projeto(pgn, tmp_path):
    project = tmp_path / "l.json"
    project.write_text(json.dumps({"pgn": pgn.name, "output": ["x.html"], "content": {"chapters": [{"title": "Fim"}]}}),
                       encoding="utf-8")
    code, out, _err = run("converter", project, "--chapter", "2:Meio: parte 1", "--json")
    assert code == 0 and json.loads(out)["chapters"] == 2
    assert "<h2>Meio: parte 1</h2>" in (tmp_path / "x.html").read_text(encoding="utf-8")
    assert run("converter", project, "--chapter", "Meio")[0] == 1


def test_analisar_sugere_e_previa_de_uma_partida_mostra_so_o_capitulo_dela(pgn):
    assert json.loads(run("analisar", pgn, "--json")[1])["suggested_chapters_by"] == "titles"
    content = {"chapters": [{"title": "A", "before": 1}, {"title": "B", "before": 4}]}
    pages = [book_build.preview_pages({"pgn": str(pgn), "content": content}, "1", game=game)["pages"][0][0] for game in (4, 5)]
    assert all(page > 1 for page in pages)
    only_text = book_build.preview_pages({"pgn": str(pgn), "content": {"chapters_by": "titles"}}, "1", game=1)
    assert only_text["pages"] and not only_text["warnings"]
