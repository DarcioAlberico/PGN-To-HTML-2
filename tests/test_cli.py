# -*- coding: utf-8 -*-
"""Linha de comando (RF-13): arquivo de saida, avisos no stderr e codigo de saida.

Codigos: 0 sem avisos, 2 com avisos (o arquivo e gravado mesmo assim), 1 erro.
"""
import contextlib
import io
import os
import tempfile
import unittest
import zipfile

import cli
import docx_export
import epub_export

VALID = '[Event "Ok"]\n[White "Ana"]\n[Black "Bia"]\n[SetUp "1"]\n[FEN "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"]\n\n1. Kd2 *\n'
INVALID = '[Event "Bad"]\n\n1. e4 e5 2. Bh6 *\n'


class CliTests(unittest.TestCase):
    def setUp(self):
        self._directory = tempfile.TemporaryDirectory()
        self.directory = self._directory.name

    def tearDown(self):
        self._directory.cleanup()

    def write_pgn(self, text, name="entrada.pgn"):
        path = os.path.join(self.directory, name)
        with open(path, "w", encoding="utf-8") as file_obj:
            file_obj.write(text)
        return path

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_html_with_diagram_and_title(self):
        output = os.path.join(self.directory, "livro.html")
        code, out, err = self.run_cli(self.write_pgn(VALID), "-o", output, "--title", "Finais <básicos>")
        self.assertEqual((code, err), (0, ""))
        with open(output, encoding="utf-8") as file_obj:
            document = file_obj.read()
        self.assertIn("<title>Finais &lt;básicos&gt;</title>", document)
        self.assertTrue(os.listdir(os.path.join(self.directory, "Diagrams")))
        self.assertIn("livro.html", out)

    def test_warnings_go_to_stderr_with_exit_code_2(self):
        output = os.path.join(self.directory, "livro.html")
        code, _out, err = self.run_cli(self.write_pgn(INVALID), "-o", output)
        self.assertEqual(code, 2)
        self.assertIn("Bh6", err)
        self.assertTrue(os.path.isfile(output))

    def test_no_timestamp_gives_identical_html(self):
        pgn = self.write_pgn(VALID)
        outputs = []
        for name in ("a.html", "b.html"):
            path = os.path.join(self.directory, name)
            self.run_cli(pgn, "-o", path, "--no-timestamp")
            with open(path, "rb") as file_obj:
                outputs.append(file_obj.read())
        self.assertEqual(outputs[0], outputs[1])
        self.assertNotIn(b"Gerado em", outputs[0])

    @unittest.skipUnless(docx_export.HAS_DOCX, "python-docx indisponivel")
    def test_docx_output(self):
        output = os.path.join(self.directory, "livro.docx")
        code, _out, _err = self.run_cli(self.write_pgn(VALID), "-o", output, "--style", "merida")
        self.assertEqual(code, 0)
        self.assertTrue(zipfile.is_zipfile(output))
        self.assertEqual(sorted(os.listdir(self.directory)), ["entrada.pgn", "livro.docx"])

    @unittest.skipUnless(epub_export.HAS_EPUB, "ebooklib indisponivel")
    def test_epub_output_uses_the_title(self):
        output = os.path.join(self.directory, "livro.epub")
        code, _out, _err = self.run_cli(self.write_pgn(VALID), "-o", output, "--title", "Finais")
        self.assertEqual(code, 0)
        with zipfile.ZipFile(output) as archive:
            opf = archive.read(next(n for n in archive.namelist() if n.endswith(".opf"))).decode("utf-8")
        self.assertIn("<dc:title>Finais</dc:title>", opf)

    def test_exercise_mode_is_passed_on(self):
        pgn = self.write_pgn('[Event "E"]\n\n1. e4 {#exercise Qual?} e5 *\n')
        output = os.path.join(self.directory, "livro.html")
        self.run_cli(pgn, "-o", output, "--exercise-mode", "exercises", "--no-timestamp")
        with open(output, encoding="utf-8") as file_obj:
            document = file_obj.read()
        self.assertIn("Exercício 1", document)
        self.assertNotIn('class="mainline"', document)

    def test_errors_exit_with_code_1(self):
        missing = os.path.join(self.directory, "nao_existe.pgn")
        cases = [
            (missing, os.path.join(self.directory, "x.html")),
            (self.write_pgn(VALID), os.path.join(self.directory, "x.txt")),
        ]
        for source, output in cases:
            with self.subTest(saida=os.path.basename(output)):
                code, _out, err = self.run_cli(source, "-o", output)
                self.assertEqual(code, 1)
                self.assertTrue(err.startswith("erro:"))

    def test_output_is_required(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            cli.main([self.write_pgn(VALID)])
        self.assertEqual(raised.exception.code, 2)

    def test_unknown_style_is_an_error(self):
        code, _out, err = self.run_cli(self.write_pgn(VALID), "-o", os.path.join(self.directory, "x.html"),
                                       "--style", "inexistente")
        self.assertEqual(code, 1)
        self.assertIn("inexistente", err)



class VersionTests(unittest.TestCase):
    def test_version_shown_is_the_one_in_pyproject(self):
        import subprocess
        import sys
        import tomllib

        repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(repo, "pyproject.toml"), "rb") as source:
            expected = tomllib.load(source)["project"]["version"]
        done = subprocess.run([sys.executable, os.path.join(repo, "PGN_To_HTML_2", "cli.py"), "--version"],
                              capture_output=True, text=True, check=True)
        self.assertEqual(done.stdout.strip(), f"pgn-to-html {expected}")


if __name__ == "__main__":
    unittest.main()
