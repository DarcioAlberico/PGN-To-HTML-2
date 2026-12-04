# -*- coding: utf-8 -*-
"""UI-RNF-03: nenhuma acao bloqueia a janela por mais de 100 ms com ate 300 partidas.

O bloqueio que sobrava era o realce do HTML gerado: o QSyntaxHighlighter realca o documento
inteiro de uma vez quando o texto e trocado (300 partidas: 600 mil caracteres, ~140 ms). Agora
o editor recebe o texto na hora e o realce anda em lotes de linhas a cada volta do laco de
eventos, de cima para baixo."""
import json
import os
import subprocess
import sys
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    import pgn_qt_window
    from PySide6.QtGui import QTextDocument
    from PySide6.QtWidgets import QApplication
    from ui.widgets import HtmlEditorHighlighter
except ImportError:  # PySide6 ausente
    pgn_qt_window = None

import conftest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STYLE = "<style>\nbody { color: red; }\np.x { margin: 0; }\n</style>\n"


def document_text(lines):
    body = "\n".join(f'<p class="move" id="m{n}">1. e4 <!-- {n} --></p>' for n in range(lines))
    return "<!DOCTYPE html>\n<html><head>\n" + STYLE + "</head><body>\n" + body + "\n</body></html>"


def block_formats(document):
    block, found = document.firstBlock(), []
    while block.isValid():
        found.append(tuple((r.start, r.length, r.format.foreground().color().name()) for r in block.layout().formats()))
        block = block.next()
    return found


def run_until(predicate, timeout=10):
    end = time.monotonic() + timeout
    while not predicate() and time.monotonic() < end:
        QApplication.processEvents()
    return predicate()


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class RealceEmLotesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = conftest.shared_window()

    def full(self, text):
        document = QTextDocument()
        highlighter = HtmlEditorHighlighter(document)
        document.setPlainText(text)
        highlighter.rehighlight()
        return block_formats(document)

    def test_em_lotes_termina_igual_ao_realce_inteiro(self):
        text = document_text(3000)
        document = QTextDocument()
        highlighter = HtmlEditorHighlighter(document)
        highlighter.begin_progressive()
        document.setPlainText(text)
        highlighter.continue_progressive()
        self.assertTrue(highlighter.progressive)
        last = document.lastBlock().previous()
        self.assertEqual(last.layout().formats(), [])  # o fim ainda nao foi realcado
        self.assertTrue(run_until(lambda: not highlighter.progressive))
        self.assertEqual(block_formats(document), self.full(text))

    def test_documento_pequeno_realca_na_hora(self):
        text = document_text(50)
        document = QTextDocument()
        highlighter = HtmlEditorHighlighter(document)
        highlighter.begin_progressive()
        document.setPlainText(text)
        highlighter.continue_progressive()
        self.assertFalse(highlighter.progressive)
        self.assertEqual(block_formats(document), self.full(text))

    def test_janela_poe_o_html_grande_na_hora_e_realca_depois(self):
        conftest.reset_window(self.app)
        text = document_text(3000)
        self.app.set_html_text(text)
        self.assertTrue(self.app.html_highlighter.progressive)
        self.assertTrue(run_until(lambda: not self.app.html_highlighter.progressive))
        self.assertEqual(block_formats(self.app.txt_html.document()), self.full(self.app.txt_html.toPlainText()))

    def test_troca_de_modo_de_cor_tambem_em_lotes(self):
        conftest.reset_window(self.app)
        self.app.set_html_text(document_text(3000))
        run_until(lambda: not self.app.html_highlighter.progressive)
        self.app.set_color_mode("dark", save=False)
        self.addCleanup(self.app.set_color_mode, "system", False)
        self.assertTrue(self.app.html_highlighter.progressive)
        self.assertTrue(run_until(lambda: not self.app.html_highlighter.progressive))


@unittest.skipUnless(os.environ.get("PGN_TESTES_LENTOS"), "defina PGN_TESTES_LENTOS=1 para rodar")
class PulsacaoTests(unittest.TestCase):
    def test_300_partidas_sem_bloqueio_acima_de_100_ms(self):
        done = subprocess.run([sys.executable, os.path.join(REPO, "tools", "ui_perf.py"), "pulsacao"],
                              capture_output=True, text=True, timeout=600, env=conftest.child_env())
        report = json.loads(done.stdout.strip().splitlines()[-1])
        self.assertLessEqual(report["pulsacao_300_partidas_max_ms"], 100, report)


if __name__ == "__main__":
    unittest.main()
