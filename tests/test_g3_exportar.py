# -*- coding: utf-8 -*-
"""G3 (3.7, A07): exportacao com progresso e cancelamento, inclusive o PDF em subprocesso."""
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import converter
import qt_pdf

try:
    import pgn_qt_window
except ImportError:  # PySide6 ausente
    pgn_qt_window = None

import conftest

GAME = '[Event "T"]\n[White "A"]\n[Black "B"]\n[Result "*"]\n\n1. e4 e5 *'


class ExportBookTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = os.path.join(self.folder.name, "livro.x")

    def test_progresso_chega_ao_chamador(self):
        seen = []
        converter.export_book(GAME, self.path, lambda path, result: open(path, "w").close(),
                              progress_callback=seen.append)
        self.assertIn("Processando partida 1/1...", seen)

    def test_cancelada_nao_grava(self):
        cancel = threading.Event()
        cancel.set()
        writer = mock.Mock()
        with self.assertRaises(converter.ExportCancelled):
            converter.export_book(GAME, self.path, writer, cancel_event=cancel)
        writer.assert_not_called()
        self.assertFalse(os.path.exists(self.path))


class PdfCancelTests(unittest.TestCase):
    def test_cancelar_encerra_o_filho(self):
        script = os.path.join(tempfile.gettempdir(), "dorme_pgn_teste.py")
        with open(script, "w", encoding="utf-8") as file_obj:
            file_obj.write("import time\ntime.sleep(30)\n")
        self.addCleanup(os.remove, script)
        cancel = threading.Event()
        threading.Timer(0.5, cancel.set).start()
        started = time.monotonic()
        with mock.patch.object(qt_pdf, "child_command", return_value=[sys.executable, script]):
            with self.assertRaises(converter.ExportCancelled):
                qt_pdf.render_pdf_with_qt("x.html", "x.pdf", cancel_event=cancel)
        self.assertLess(time.monotonic() - started, 10)

    def test_filho_lento_sem_cancelamento_termina_normal(self):
        command = [sys.executable, "-c", "import time; time.sleep(0.6)"]
        with mock.patch.object(qt_pdf, "child_command", return_value=command):
            qt_pdf.render_pdf_with_qt("x.html", "x.pdf")  # sem cancel_event: espera o filho
            qt_pdf.render_pdf_with_qt("x.html", "x.pdf", cancel_event=threading.Event())

    def test_sem_cancelamento_o_erro_do_filho_continua_sendo_erro(self):
        with mock.patch.object(qt_pdf, "child_command", return_value=[sys.executable, "-c", "import sys; sys.exit(3)"]):
            with self.assertRaises(RuntimeError):
                qt_pdf.render_pdf_with_qt("x.html", "x.pdf", cancel_event=threading.Event())


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class JanelaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = conftest.shared_window()

    def setUp(self):
        conftest.reset_window(self.app)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def finish(self):
        self.assertTrue(self.app.worker.wait(60), "o worker nao terminou")
        self.app.check_queue()

    def test_exportacao_cancelada_avisa_no_status_sem_erro(self):
        path = os.path.join(self.folder.name, "livro.pdf")
        with open(path, "w", encoding="utf-8") as file_obj:
            file_obj.write("anterior")
        self.app.txt_pgn.setPlainText(GAME)
        gate = threading.Event()

        def slow_export(*args, **kwargs):
            gate.wait(10)
            raise converter.ExportCancelled()

        with mock.patch.object(pgn_qt_window.QFileDialog, "getSaveFileName", return_value=(path, "")), \
                mock.patch.object(self.app.backend, "export_book", slow_export), \
                mock.patch.object(pgn_qt_window.App, "show_error") as show_error:
            self.app.salvar_pdf()
            self.assertEqual(self.app.toolbar_cancel.text(), "Cancelar exportação")
            self.app.cancelar_processamento()
            gate.set()
            self.finish()
        show_error.assert_not_called()
        self.assertEqual(self.app.status_lbl.text(), "Exportação cancelada. Nenhum arquivo foi gravado.")
        self.assertFalse(self.app._cancel_requested)
        with open(path, encoding="utf-8") as file_obj:
            self.assertEqual(file_obj.read(), "anterior")
        self.assertTrue(self.app.open_folder_button.isHidden())

    def test_exportar_repassa_progresso_e_cancelamento(self):
        path = os.path.join(self.folder.name, "livro.docx")
        self.app.txt_pgn.setPlainText(GAME)
        calls = {}

        def fake_export(pgn_text, out, writer, **options):
            calls.update(options)
            return converter.convert_pgn(pgn_text, output_dir=self.folder.name)

        with mock.patch.object(pgn_qt_window.QFileDialog, "getSaveFileName", return_value=(path, "")), \
                mock.patch.object(self.app.backend, "export_book", fake_export):
            self.app.salvar_docx()
            self.finish()
        self.assertIn("progress_callback", calls)
        self.assertIn("cancel_event", calls)


if __name__ == "__main__":
    unittest.main()
