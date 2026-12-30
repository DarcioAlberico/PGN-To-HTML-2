# -*- coding: utf-8 -*-
"""Indices no fim do livro (jogadores e aberturas) nos quatro formatos, na janela e na linha de comando."""
import io
import os
import re
import tempfile
import unittest
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import book_index
import cli
import converter
import docx_export
import eco_names
import epub_export
import html_export
import pdf_export
import qt_pdf
from models import BookInfo, GameSummary

try:
    import pgn_qt_window
except ImportError:
    pgn_qt_window = None


def summary(index, white="", black="", eco="", opening="", result="1-0", date=""):
    return GameSummary(index=index, white=white, black=black, eco=eco, opening=opening, result=result, date=date,
                       anchor=f"game-{index}")


def shown(entries):
    return [(entry.name, [game.index for game in entry.games]) for entry in entries]


def game(white, black, eco="?", opening="", comment=""):
    tag = f'[Opening "{opening}"]\n' if opening else ""
    return (f'[Event "T"]\n[White "{white}"]\n[Black "{black}"]\n[Result "1-0"]\n[ECO "{eco}"]\n{tag}\n'
            f'1. e4 {{{comment} [%diag]}} e5 2. Nf3 Nc6 1-0\n')


BOOK = "\n".join((
    game("Tal, Mikhail", "Álvarez, José", "B90"),
    game("Botvinnik, Mikhail", "Tal,Mikhail", "C18"),
    game("NN", "Ábalos <b>", "B90", "Siciliana, Najdorf"),
))
EXERCISES = game("Tal, Mikhail", "Smyslov, Vassily", "C18", comment="#exercise Jogam as pretas.")


def convert(text=BOOK, folder=None, **options):
    return converter.convert_pgn(text, output_dir=folder or tempfile.mkdtemp(), **options)


class EcoTests(unittest.TestCase):
    def test_codigo(self):
        for text, code in (("B90", "B90"), ("b90", "B90"), ("B90a", "B90"), ("B90/12", "B90"), (" E 97 ", "E97"),
                           ("", ""), (None, ""), ("F12", ""), ("B9", ""), ("B901", ""), ("Siciliana", "")):
            with self.subTest(texto=text):
                self.assertEqual(eco_names.eco_code(text), code)

    def test_faixas_em_ordem_e_sem_repeticao(self):
        starts = [start for start, _name in eco_names.FAMILIES]
        self.assertEqual(starts, sorted(set(starts)))
        self.assertTrue(all(eco_names.eco_code(start) == start for start in starts))

    def test_limites_das_faixas(self):
        for code, name in (("A00", "Aberturas irregulares"), ("A39", "Abertura Inglesa"), ("A99", "Defesa Holandesa"),
                           ("B19", "Defesa Caro-Kann"), ("B20", "Defesa Siciliana"), ("B99", "Defesa Siciliana"),
                           ("C19", "Defesa Francesa"), ("C43", "Defesa Petrov"), ("C99", "Abertura Espanhola"),
                           ("D19", "Defesa Eslava"), ("D69", "Gambito da Dama Recusado"), ("E59", "Defesa Nimzo-Índia"),
                           ("E99", "Defesa Índia do Rei"), ("", "")):
            with self.subTest(codigo=code):
                self.assertEqual(eco_names.family_name(code), name)


class JogadoresTests(unittest.TestCase):
    def test_ordem_sem_acentos_e_partidas_na_ordem_do_livro(self):
        entries = book_index.player_entries([summary(1, "Zukertort", "Álvarez"), summary(2, "Bird", "Zukertort"),
                                             summary(5, "Alekhine", "Bird")])
        self.assertEqual(shown(entries), [("Alekhine", [5]), ("Álvarez", [1]), ("Bird", [2, 5]), ("Zukertort", [1, 2])])

    def test_grafias_da_mesma_pessoa(self):
        entries = book_index.player_entries([summary(1, "Tal, Mikhail", "NN"), summary(2, "Tal,Mikhail", "TAL,  MIKHAIL"),
                                             summary(3, "N.N.", "Tal, M")])
        self.assertEqual(shown(entries), [("Tal, M", [3]), ("Tal, Mikhail", [1, 2])])  # iniciais: nao adivinha

    def test_reticencias_depois_da_inicial(self):
        entries = book_index.player_entries([summary(1, "Huzman, A...", "NN"), summary(2, "Huzman, A.", "NN")])
        self.assertEqual(shown(entries), [("Huzman, A.", [1, 2])])

    def test_so_partida_entre_dois_jogadores(self):
        """Casos de livros reais: capitulos e exercicios trazem o titulo na tag White."""
        for white, black, result, date, played in (
            ("Rogers", "Velimirovic", "", "1988.??.??", True),
            ("Averbakh", "Thal", "0-1", "", True),
            ("AliKa2810", "Chessexplained", "0-1", "2020.04.20", True),
            ("", "", "1-0", "1990", False),
            ("Selezniev, Alexey", "", "1/2-1/2", "1920", False),  # estudo: so o autor
            ("Chapter 10 (2)", "Game 16", "", "", False),
            ("Mate em 2", "Brancas jogam", "", "1994.??.??", False),
            ("Diagram 3", "Chapter 2", "1-0", "", False),
            ("Slav for White", "Introduction", "", "", False),
        ):
            with self.subTest(white=white):
                entries = book_index.player_entries([summary(1, white, black, result=result, date=date)])
                self.assertEqual(len(entries), 2 if played else 0)


class AberturasTests(unittest.TestCase):
    def test_nome_da_familia_sem_a_tag_opening(self):
        entries = book_index.opening_entries([summary(1, eco="E97"), summary(2, eco="b12"), summary(3, eco="B12a")])
        self.assertEqual(shown(entries), [("B12 Defesa Caro-Kann", [2, 3]), ("E97 Defesa Índia do Rei", [1])])

    def test_um_nome_so_no_codigo_vale_para_todas(self):
        entries = book_index.opening_entries([summary(1, eco="B90"), summary(2, eco="B90", opening="Najdorf"),
                                              summary(3, eco="B90", opening="NAJDORF")])
        self.assertEqual(shown(entries), [("B90 Najdorf", [1, 2, 3])])

    def test_dois_nomes_no_codigo_ficam_separados(self):
        entries = book_index.opening_entries([summary(1, eco="B90"), summary(2, eco="B90", opening="Najdorf"),
                                              summary(3, eco="B90", opening="Ataque Inglês")])
        self.assertEqual(shown(entries), [("B90 Ataque Inglês", [3]), ("B90 Defesa Siciliana", [1]), ("B90 Najdorf", [2])])

    def test_so_nome_vai_depois_dos_codigos(self):
        entries = book_index.opening_entries([summary(1, opening="Abertura Bird"), summary(2, eco="E60"),
                                              summary(3, eco="Siciliana"), summary(4)])
        self.assertEqual(shown(entries), [("E60 Defesa Índia do Rei", [2]), ("Abertura Bird", [1]), ("Siciliana", [3])])


class ConstrucaoTests(unittest.TestCase):
    GAMES = [summary(1, "Tal", "Bird", "B90"), summary(2, "Tal", "Bird", "C18")]

    def ids(self, kind, games=None):
        return [index.id for index in book_index.build_indexes(kind, self.GAMES if games is None else games)]

    def test_quais_indices(self):
        self.assertEqual(self.ids("none"), [])
        self.assertEqual(self.ids("players"), ["index-players"])
        self.assertEqual(self.ids("openings"), ["index-openings"])
        self.assertEqual(self.ids(" BOTH "), ["index-players", "index-openings"])
        self.assertEqual(self.ids("both", []), [])

    def test_indice_vazio_nao_aparece(self):
        self.assertEqual(self.ids("both", [summary(1, "Tal", "Bird")]), ["index-players"])

    def test_valor_desconhecido_e_recusado(self):
        with self.assertRaises(ValueError):
            BookInfo(index="jogadores")

    def test_pagina_repetida_aparece_uma_vez(self):
        entry = book_index.Entry("Tal", tuple(summary(i, "Tal") for i in (1, 2, 3)))
        pages = {"game-1": 9, "game-2": 9, "game-3": 4}
        self.assertEqual([(ref.text, ref.anchor) for ref in book_index.references(entry, pages)],
                         [("4", "game-3"), ("9", "game-1")])
        self.assertEqual([ref.text for ref in book_index.references(entry)], ["1", "2", "3"])


class HtmlTests(unittest.TestCase):
    def book(self, kind, **options):
        result = convert(**options)
        return html_export.gerar_html_final(result.blocks, summaries=result.summaries, timestamp=False,
                                            info=BookInfo(index=kind))

    def test_sem_indices_o_livro_nao_muda(self):
        result = convert()
        before = html_export.gerar_html_final(result.blocks, summaries=result.summaries, timestamp=False)
        self.assertEqual(self.book("none"), before)
        self.assertNotIn("book-index", before)

    def test_todo_link_tem_destino(self):
        for options in ({}, {"text": EXERCISES, "exercise_mode": "exercises"}, {"text": EXERCISES, "exercise_mode": "both"}):
            with self.subTest(opcoes=options):
                document = self.book("both", **options)
                links = re.findall(r'href="#([^"]+)"', document)
                self.assertIn("index-players", links)  # o sumario leva aos indices
                self.assertEqual([link for link in links if f'id="{link}"' not in document], [])

    def test_conteudo_escapado_e_no_fim(self):
        document = self.book("both")
        self.assertIn("Ábalos &lt;b&gt;", document)
        self.assertNotIn("<b>", document)
        self.assertGreater(document.index('id="index-players"'), document.rindex('class="game"'))
        self.assertIn(book_index.GAME_NOTE, document)
        self.assertRegex(document, r'Tal, Mikhail</span> <a href="#game-1"[^>]*>1</a>, <a href="#game-2"[^>]*>2</a>')


@unittest.skipUnless(epub_export.HAS_EPUB, "ebooklib indisponivel")
class EpubTests(unittest.TestCase):
    def test_links_para_o_capitulo_certo(self):
        text = BOOK + "\n" + EXERCISES
        for mode in ("book", "both"):
            with self.subTest(modo=mode), tempfile.TemporaryDirectory() as folder:
                path = os.path.join(folder, "a.epub")
                epub_export.write_epub_file(path, convert(text, folder, exercise_mode=mode), info=BookInfo(index="both"))
                with zipfile.ZipFile(path) as book:
                    files = {os.path.basename(name): book.read(name).decode("utf-8", "replace")
                             for name in book.namelist()}
                links = re.findall(r'href="(p\d+\.xhtml)#([^"]+)"', files["index-players.xhtml"])
                self.assertEqual(len(links), 7)  # cada jogador de cada partida
                self.assertTrue(all(f'id="{anchor}"' in files[name] for name, anchor in links))
                self.assertIn("index-openings.xhtml", files["nav.xhtml"])
                self.assertIn(".book-index", files["style.css"])


@unittest.skipUnless(docx_export.HAS_DOCX, "python-docx indisponivel")
class DocxTests(unittest.TestCase):
    def xml(self, **options):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.docx")
            docx_export.write_docx_file(path, convert(folder=folder), timestamp=False, info=BookInfo(**options))
            with zipfile.ZipFile(path) as book:
                return book.read("word/document.xml").decode("utf-8")

    def test_links_para_indicadores_que_existem(self):
        xml = self.xml(index="both")
        marks = re.findall(r'w:bookmarkStart w:id="(\d+)" w:name="([^"]+)"', xml)
        self.assertEqual([name for _id, name in marks], ["game_1", "game_2", "game_3", "index_players", "index_openings"])
        self.assertEqual(len({mark_id for mark_id, _name in marks}), 5)
        links = re.findall(r'w:hyperlink w:anchor="([^"]+)"', xml)
        self.assertEqual(set(links), {name for _id, name in marks})
        self.assertRegex(xml, r'w:name="game_2"/><w:bookmarkEnd w:id="1"/>.{0,80}\(2\) Botvinnik')

    def test_duas_colunas_so_nos_indices(self):
        columns = re.findall(r"<w:cols ([^>]*)/>", self.xml(index="players"))
        self.assertEqual(["w:num=\"2\"" in cols for cols in columns], [False, True, False])

    def test_sem_indices_nada_muda(self):
        xml = self.xml()
        self.assertNotIn("bookmarkStart", xml)
        self.assertEqual(xml.count("<w:sectPr"), 1)


class PdfTests(unittest.TestCase):
    def test_numeracao_so_onde_o_tema_nao_tem(self):
        result = convert()
        plain = pdf_export._numbered_css("body{}", result)
        self.assertIn("counter(page)", plain)
        own = "@page{@top-left{content:counter(page)}}"
        self.assertEqual(pdf_export._numbered_css(own, result), own)
        self.assertIn("counter(page)", pdf_export._numbered_css(None, result))

    def _prints(self, kind, with_destinations):
        """HTML de cada impressao, com um impressor de mentira: uma pagina por partida."""
        from pypdf import PdfWriter

        seen = []

        def printer(html_path, pdf_path):
            with open(html_path, encoding="utf-8") as file_obj:
                seen.append(file_obj.read())
            writer = PdfWriter()
            for number in range(5):
                writer.add_blank_page(100, 100)
                if with_destinations and 1 <= number <= 3:
                    writer.add_named_destination(f"/game-{number}", number)
            writer.write(pdf_path)

        with tempfile.TemporaryDirectory() as folder:
            pdf_export.write_pdf_file(os.path.join(folder, "a.pdf"), convert(folder=folder), renderer=printer,
                                      info=BookInfo(index=kind))
        return seen

    def test_segunda_impressao_com_a_pagina(self):
        self.assertEqual(len(self._prints("none", True)), 1)
        first, second = self._prints("both", True)
        self.assertIn(book_index.GAME_NOTE, first)
        self.assertIn(book_index.PAGE_NOTE, second)
        self.assertRegex(second, r'Tal, Mikhail</span> <a href="#game-1"[^>]*>2</a>, <a href="#game-2"[^>]*>3</a>')

    def test_sem_destinos_ficam_os_numeros_das_partidas(self):
        only, = self._prints("both", False)
        self.assertIn(book_index.GAME_NOTE, only)

    def test_paginas_com_capa_seguem_o_numero_impresso(self):
        from pypdf import PdfReader, PdfWriter

        def blank(pages):
            writer, buffer = PdfWriter(), io.BytesIO()
            for _page in range(pages):
                writer.add_blank_page(100, 100)
            writer.write(buffer)
            return buffer.getvalue()

        with tempfile.TemporaryDirectory() as folder:
            printed = os.path.join(folder, "b.pdf")
            with open(printed, "wb") as file_obj:
                file_obj.write(blank(3))
            data = pdf_export.finished_pdf(printed, blank(1), BookInfo(), page_labels=True)
        self.assertEqual(PdfReader(io.BytesIO(data)).page_labels, ["Capa", "1", "2", "3"])

    @unittest.skipUnless(qt_pdf.available(), "Qt WebEngine indisponivel")
    def test_pdf_de_verdade_numero_impresso_e_a_pagina_da_partida(self):
        from pypdf import PdfReader

        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.pdf")
            pdf_export.write_pdf_file(path, convert(folder=folder), info=BookInfo(index="both"), timestamp=False)
            with PdfReader(path) as reader:
                texts = [page.extract_text() for page in reader.pages]
        index_page = next(text for text in texts if book_index.PAGE_NOTE in text)
        numbers = [int(number) for number in re.search(r"Tal, Mikhail ([\d, ]+)", index_page).group(1).split(",")]
        games = [next(n for n, text in enumerate(texts, 1) if f"({k}) " in text) for k in (1, 2)]
        self.assertEqual(numbers, sorted(set(games)))
        self.assertIn(str(games[0]), texts[games[0] - 1].split())  # numero no pe da pagina


class LinhaDeComandoTests(unittest.TestCase):
    def test_index(self):
        with tempfile.TemporaryDirectory() as folder:
            source, target = os.path.join(folder, "a.pgn"), os.path.join(folder, "a.html")
            with open(source, "w", encoding="utf-8") as file_obj:
                file_obj.write(BOOK)
            cli.main([source, "-o", target, "--index", "openings"])
            with open(target, encoding="utf-8") as file_obj:
                document = file_obj.read()
        self.assertIn('id="index-openings"', document)
        self.assertNotIn('id="index-players"', document)


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class JanelaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import conftest

        cls.conftest = conftest
        cls.app = conftest.shared_window()

    def setUp(self):
        self.conftest.reset_window(self.app)
        self.addCleanup(self.conftest.reset_window, self.app)

    def test_opcoes_sao_as_do_livro(self):
        combo = self.app.book_index_combo
        self.assertEqual({combo.itemData(i) for i in range(combo.count())}, set(book_index.KINDS))
        self.assertEqual(self.app.get_book_info().index, "none")

    def test_escolha_vai_para_o_livro_e_fica_gravada(self):
        import settings_schema

        app = self.app
        app.book_index_combo.setCurrentIndex(app.book_index_combo.findData("both"))
        self.assertEqual(app.get_book_info().index, "both")
        app.flush_user_settings()
        saved = settings_schema.load(app.load_user_settings())
        self.assertEqual(saved["book_index"], "both")
        self.conftest.reset_window(app)
        app.apply_user_settings(settings_schema.load({"version": 2, "book_index": "players"}))
        self.assertEqual(app.get_book_info().index, "players")

    def test_mudar_avisa_que_a_previa_esta_desatualizada(self):
        import ui_actions

        before = self.app.generation_inputs()
        self.app.book_index_combo.setCurrentIndex(1)
        self.assertEqual(ui_actions.stale_reasons(self.app.generation_inputs(), before), ["índices"])


if __name__ == "__main__":
    unittest.main()
