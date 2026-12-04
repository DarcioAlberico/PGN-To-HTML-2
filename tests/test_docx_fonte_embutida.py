# -*- coding: utf-8 -*-
"""DOCX com a fonte de diagrama embutida (docx_fonts).

Sem a fonte instalada, o Word mostrava o diagrama em fonte como letras soltas. As fontes
do pacote tem licenca aberta, entao o DOCX as leva junto. Conferido no Word 365 numa
maquina sem a ChessCuernavaca instalada: o tabuleiro aparece inteiro
(docs/imagens/docx-fonte-embutida.jpg).
"""
import os
import re
import tempfile
import unittest
import zipfile
from unittest import mock

import chess_diagrams
import docx_fonts
import PGN_para_Livro_PERFEITO8 as app

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
GAME = '[Event "E"]\n[SetUp "1"]\n[FEN "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"]\n\n1. Kd2 {#diagram} Kd5 *'


def write_book(directory, style, timestamp=True, name="livro.docx"):
    result = app.convert_pgn(GAME, output_dir=directory, diagram_style=style)
    path = os.path.join(directory, name)
    app.write_docx_file(path, result, timestamp=timestamp)
    return path


def font_path():
    return chess_diagrams.get_diagram_font_spec("fonte")["font_path"]


class ObfuscationTests(unittest.TestCase):
    KEY = "{00112233-4455-6677-8899-AABBCCDDEEFF}"

    def test_key_bytes_go_from_last_to_first(self):
        # ECMA-376 17.8.1: XOR dos 32 primeiros bytes com a chave invertida, duas vezes.
        reversed_key = bytes.fromhex("FFEEDDCCBBAA99887766554433221100")
        self.assertEqual(docx_fonts.obfuscate(bytes(40), self.KEY), reversed_key * 2 + bytes(8))

    def test_obfuscation_is_its_own_inverse(self):
        with open(font_path(), "rb") as source:
            data = source.read()
        hidden = docx_fonts.obfuscate(data, self.KEY)
        self.assertNotEqual(hidden[:32], data[:32])
        self.assertEqual(hidden[32:], data[32:])
        self.assertEqual(docx_fonts.obfuscate(hidden, self.KEY), data)

    def test_font_key_is_a_guid_derived_from_the_font(self):
        key = docx_fonts.font_key(b"fonte")
        self.assertRegex(key, r"^\{[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}\}$")
        self.assertEqual(key, docx_fonts.font_key(b"fonte"))
        self.assertNotEqual(key, docx_fonts.font_key(b"outra"))


class PackagedFontMetricsTests(unittest.TestCase):
    def test_fonts_allow_embedding_and_have_no_line_gap(self):
        """fsType 0 (embutir permitido). sTypoLineGap zerado no pacote: o original (500,
        com USE_TYPO_METRICS) fazia o Word separar as fileiras do tabuleiro em 1,5 em."""
        from fontTools.ttLib import TTFont

        for spec in chess_diagrams.get_diagram_font_specs():
            with self.subTest(fonte=spec["font_filename"]):
                os2 = TTFont(spec["font_path"])["OS/2"]
                self.assertEqual(os2.fsType & 0x0002, 0)
                self.assertEqual(os2.sTypoLineGap, 0)
                self.assertEqual(os2.sTypoAscender - os2.sTypoDescender, TTFont(spec["font_path"])["head"].unitsPerEm)


class EmbeddedFontTests(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.dir = self._folder.name

    def tearDown(self):
        self._folder.cleanup()

    def test_font_diagram_carries_its_font(self):
        path = write_book(self.dir, "fonte")
        with zipfile.ZipFile(path) as package:
            names = package.namelist()
            font_table = package.read("word/fontTable.xml").decode("utf-8")
            rels = package.read("word/_rels/fontTable.xml.rels").decode("utf-8")
            settings = package.read("word/settings.xml").decode("utf-8")
            types = package.read("[Content_Types].xml").decode("utf-8")
            odttf = package.read("word/fonts/ChessCuernavaca.odttf")
        family = re.search(r'<w:font w:name="ChessCuernavaca">(.*?)</w:font>', font_table).group(1)
        rel_id, key = re.search(r'<w:embedRegular r:id="([^"]+)" w:fontKey="([^"]+)"/>', family).groups()
        self.assertIn(f'Id="{rel_id}"', rels)
        self.assertIn('Target="fonts/ChessCuernavaca.odttf"', rels)
        with open(font_path(), "rb") as source:
            self.assertEqual(docx_fonts.obfuscate(odttf, key), source.read())
        self.assertIn("word/fonts/ChessCuernavaca.odttf", names)
        self.assertIn('Extension="odttf" ContentType="application/vnd.openxmlformats-officedocument.obfuscatedFont"', types)
        # Ordem do esquema: w:embedTrueTypeFonts vem depois de w:zoom e antes de w:proofState.
        self.assertRegex(settings, r"<w:zoom [^>]*/><w:embedTrueTypeFonts/>")
        self.assertEqual(len(app.Document(path).tables), 2)  # diagrama inicial e #diagram; o python-docx ainda abre

    def test_classic_diagram_carries_no_font(self):
        path = write_book(self.dir, "classic")
        with zipfile.ZipFile(path) as package:
            self.assertFalse([name for name in package.namelist() if name.endswith(".odttf")])
            self.assertNotIn(b"embedTrueTypeFonts", package.read("word/settings.xml"))

    def test_book_without_diagrams_carries_no_font(self):
        result = app.convert_pgn('[Event "E"]\n\n1. e4 e5 *', output_dir=self.dir, diagram_style="fonte",
                                 exercise_mode="book")
        for elements in result.block_elements:  # tira os diagramas iniciais, se houver
            elements[:] = [e for e in elements if type(e).__name__ != "Figure"]
        path = os.path.join(self.dir, "sem.docx")
        app.write_docx_file(path, result)
        with zipfile.ZipFile(path) as package:
            self.assertFalse([name for name in package.namelist() if name.endswith(".odttf")])

    def test_same_book_twice_gives_the_same_file(self):
        first = write_book(self.dir, "fonte", timestamp=False, name="a.docx")
        second = write_book(self.dir, "fonte", timestamp=False, name="b.docx")
        with open(first, "rb") as a, open(second, "rb") as b:
            self.assertEqual(a.read(), b.read())

    def test_font_that_forbids_embedding_stays_out(self):
        with mock.patch.object(docx_fonts, "embedding_allowed", return_value=False):
            path = write_book(self.dir, "fonte")
        with zipfile.ZipFile(path) as package:
            self.assertFalse([name for name in package.namelist() if name.endswith(".odttf")])

    def test_embedding_rule_reads_fstype(self):
        from fontTools.ttLib import TTFont

        restricted = os.path.join(self.dir, "Restrita.ttf")
        font = TTFont(font_path())
        font["OS/2"].fsType = 0x0002
        font.save(restricted)
        self.assertFalse(docx_fonts.embedding_allowed(restricted))
        self.assertTrue(docx_fonts.embedding_allowed(font_path()))
        self.assertFalse(docx_fonts.embedding_allowed(os.path.join(self.dir, "x.otf")))

    def test_table_failure_falls_back_to_a_described_picture(self):
        """Se a tabela falhar, o diagrama vira imagem (PNG da fonte) com a mesma descricao."""
        import docx_export

        with mock.patch.object(docx_export.DocxWriter, "_font_diagram",
                               lambda writer, text, title, description:
                               writer._font_diagram_as_picture(text, writer.diagram_font["font_path"], description)):
            path = write_book(self.dir, "fonte")
        shapes = app.Document(path).inline_shapes
        self.assertEqual(len(shapes), 2)
        self.assertTrue(shapes[0]._inline.docPr.get("descr").startswith("Diagrama da posição."))

    def test_diagram_paragraph_mark_uses_the_chess_font(self):
        # Sem isso, a Georgia da marca de paragrafo aumentava a linha e separava as fileiras.
        path = write_book(self.dir, "fonte")
        paragraph = app.Document(path).tables[0].cell(0, 0).paragraphs[0]
        r_pr = paragraph._p.pPr.find(f"{W}rPr")
        self.assertEqual(r_pr.find(f"{W}rFonts").get(f"{W}ascii"), "ChessCuernavaca")
        self.assertEqual(r_pr.find(f"{W}sz").get(f"{W}val"), "56")
        self.assertEqual(paragraph.paragraph_format.line_spacing, 1.0)



class EmbedFontUnitTests(unittest.TestCase):
    """embed_font direto, sem passar pelo livro inteiro."""

    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.dir = self._folder.name

    def tearDown(self):
        self._folder.cleanup()

    def book(self):
        return write_book(self.dir, "classic")  # DOCX sem fonte embutida

    def other_font(self):
        return chess_diagrams.get_diagram_font_spec("font:chesstepoztlan.ttf")["font_path"]

    def test_returns_true_when_embedded_and_false_when_not_allowed(self):
        path = self.book()
        with open(path, "rb") as source:
            before = source.read()
        with mock.patch.object(docx_fonts, "embedding_allowed", return_value=False):
            self.assertFalse(docx_fonts.embed_font(path, font_path(), "ChessCuernavaca"))
        with open(path, "rb") as source:
            self.assertEqual(source.read(), before)  # recusada: o arquivo fica como estava
        self.assertTrue(docx_fonts.embed_font(path, font_path(), "ChessCuernavaca"))

    def test_two_fonts_get_two_relationships(self):
        path = self.book()
        self.assertTrue(docx_fonts.embed_font(path, font_path(), "ChessCuernavaca"))
        self.assertTrue(docx_fonts.embed_font(path, self.other_font(), "ChessTepoztlan"))
        with zipfile.ZipFile(path) as package:
            rels = package.read("word/_rels/fontTable.xml.rels").decode("utf-8")
            font_table = package.read("word/fontTable.xml").decode("utf-8")
            names = package.namelist()
        ids = re.findall(r'Id="(rIdFont\d+)"', rels)
        self.assertEqual(len(ids), 2)
        self.assertEqual(len(set(ids)), 2)
        for family, rel_id in re.findall(r'<w:font w:name="(Chess\w+)"><w:embedRegular r:id="([^"]+)"', font_table):
            with self.subTest(fonte=family):
                self.assertIn(rel_id, ids)
        self.assertEqual(sorted(n for n in names if n.endswith(".odttf")),
                         ["word/fonts/ChessCuernavaca.odttf", "word/fonts/ChessTepoztlan.odttf"])

    def test_rewritten_parts_keep_the_xml_declaration(self):
        path = self.book()
        docx_fonts.embed_font(path, font_path(), "ChessCuernavaca")
        with zipfile.ZipFile(path) as package:
            for part in (docx_fonts.FONT_TABLE, docx_fonts.FONT_TABLE_RELS, docx_fonts.SETTINGS,
                         docx_fonts.CONTENT_TYPES):
                with self.subTest(parte=part):
                    head = package.read(part)[:60]
                    self.assertTrue(head.startswith(b"<?xml version='1.0' encoding='UTF-8' standalone='yes'?>"), head)

    def test_package_without_settings_is_left_alone(self):
        path = os.path.join(self.dir, "incompleto.docx")
        with zipfile.ZipFile(self.book()) as source, zipfile.ZipFile(path, "w") as target:
            for info in source.infolist():
                if info.filename != docx_fonts.SETTINGS:
                    target.writestr(info, source.read(info.filename))
        self.assertFalse(docx_fonts.embed_font(path, font_path(), "ChessCuernavaca"))
        with zipfile.ZipFile(path) as package:
            self.assertFalse([n for n in package.namelist() if n.endswith(".odttf")])

    def test_embedding_flag_goes_first_when_nothing_comes_before_it(self):
        settings = (b'<?xml version="1.0"?><w:settings xmlns:w="' + W[1:-1].encode() + b'">'
                    b'<w:proofState w:spelling="clean"/></w:settings>')
        root = docx_fonts._turn_on_embedding(settings)
        self.assertEqual([child.tag for child in root], [f"{W}embedTrueTypeFonts", f"{W}proofState"])
        self.assertIs(docx_fonts._turn_on_embedding(docx_fonts._xml(root)).find(f"{W}embedTrueTypeFonts") is not None, True)
        self.assertEqual(len(docx_fonts._turn_on_embedding(docx_fonts._xml(root))), 2)  # nao duplica

    def test_unreadable_font_is_not_embedded(self):
        broken = os.path.join(self.dir, "Quebrada.ttf")
        with open(broken, "wb") as out:
            out.write(b"isto nao e uma fonte")
        self.assertFalse(docx_fonts.embedding_allowed(broken))

if __name__ == "__main__":
    unittest.main()
