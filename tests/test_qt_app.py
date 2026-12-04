# -*- coding: utf-8 -*-
"""Janela Qt de verdade, offscreen (F5): worker, botoes, cache, pasta de sessao, mensagens.

So os dialogos sao substituidos: arquivo escolhido, caixas de mensagem e
gravacao das preferencias do usuario.
"""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    import pgn_qt_window
except ImportError:  # PySide6 ausente
    pgn_qt_window = None

import conftest
from figurines import figurine_html, strip_figurine_tags
import PGN_para_Livro_PERFEITO8 as backend

FEN_GAME = '[Event "Final"]\n[SetUp "1"]\n[FEN "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"]\n\n1. Kd2 Kd4 *'
BAD_GAME = '[Event "Ruim"]\n\n1. e4 e5 2. Bh6 *'


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class QtWindowTests(unittest.TestCase):
    """Uma janela por classe: o QtWebEngine (Chromium) aborta o processo se
    muitas janelas com QWebEngineView forem criadas e destruidas no mesmo
    processo. Cada teste comeca com o estado da janela zerado."""

    @classmethod
    def setUpClass(cls):
        cls.app = conftest.shared_window()  # uma janela por sessao, nunca destruida (UI-RNF-09)

    def setUp(self):
        patches = [
            mock.patch.object(pgn_qt_window.QMessageBox, "information"),
            mock.patch.object(pgn_qt_window.QMessageBox, "warning"),
            mock.patch.object(pgn_qt_window.QMessageBox, "critical"),
        ]
        self.information, _warning, self.critical = [p.start() for p in patches]
        for p in patches:
            self.addCleanup(p.stop)
        self.shown = []
        show = mock.patch.object(pgn_qt_window.App, "show_result", lambda _self, message: self.shown.append(message))
        show.start()
        self.addCleanup(show.stop)
        conftest.reset_window(self.app)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def finish(self):
        self.assertTrue(self.app.worker.wait(60), "o worker nao terminou")
        self.app.check_queue()

    def process(self, pgn):
        self.app.txt_pgn.setPlainText(pgn)
        self.app.iniciar_processamento()
        self.finish()

    def export_docx(self):
        path = os.path.join(self.folder.name, "livro.docx")
        with mock.patch.object(pgn_qt_window.QFileDialog, "getSaveFileName", return_value=(path, "")):
            self.app.salvar_docx()
        self.finish()
        return path

    def test_processing_runs_in_background_and_buttons_come_back(self):
        self.app.txt_pgn.setPlainText(FEN_GAME)
        self.app.iniciar_processamento()
        self.assertTrue(self.app.processing_active or self.app.worker.wait(0))
        self.assertTrue(all(not b.isEnabled() for b in self.app.action_buttons) or not self.app.processing_active)
        self.finish()
        self.assertTrue(all(b.isEnabled() for b in self.app.action_buttons))
        self.assertFalse(self.app.cancel_button.isEnabled())
        self.assertEqual(self.app.status_lbl.text(), "Livro gerado: 1 partida.")
        self.assertIn("Kd2", strip_figurine_tags(self.app.get_current_html_text()))
        self.assertEqual([m.title for m in self.shown], ["Sucesso"])

    def test_buttons_are_disabled_while_a_task_runs(self):
        import threading

        gate = threading.Event()
        self.app._start_job("Esperando...", lambda progress, cancel: gate.wait(5), lambda result: None)
        self.assertTrue(all(not b.isEnabled() for b in self.app.action_buttons))
        self.assertTrue(self.app.cancel_button.isEnabled())
        self.app._start_job("Outra", lambda progress, cancel: None, lambda result: None)
        self.information.assert_not_called()  # G3: aviso na barra de status, sem caixa
        self.assertEqual(self.app.status_lbl.text(), "Já existe uma tarefa em andamento. Esc cancela.")
        gate.set()
        self.finish()
        self.assertTrue(all(b.isEnabled() for b in self.app.action_buttons))

    def test_diagrams_go_to_the_session_folder_not_to_the_pgn_folder(self):
        self.app.last_dir = self.folder.name
        self.process(FEN_GAME)
        self.assertEqual(os.listdir(self.folder.name), [])
        self.assertTrue(os.listdir(os.path.join(self.app.session_dir, "Diagrams")))

    def test_export_reuses_the_processed_book(self):
        self.process(FEN_GAME)
        with mock.patch.object(backend, "export_book", side_effect=AssertionError("converteu de novo")):
            path = self.export_docx()
        self.critical.assert_not_called()
        self.assertTrue(os.path.isfile(path))
        self.assertEqual(os.listdir(self.folder.name), ["livro.docx"])
        self.assertEqual(self.shown[-1].title, "Sucesso")

    @unittest.skipUnless(backend.HAS_EPUB, "ebooklib indisponivel")
    def test_epub_export_links_the_stylesheet_and_writes_only_the_book(self):
        import zipfile

        self.process(FEN_GAME)
        path = os.path.join(self.folder.name, "livro.epub")
        with mock.patch.object(pgn_qt_window.QFileDialog, "getSaveFileName", return_value=(path, "")):
            self.app.salvar_epub()
        self.finish()
        self.assertEqual(os.listdir(self.folder.name), ["livro.epub"])
        with zipfile.ZipFile(path) as archive:
            chapter = archive.read(next(n for n in archive.namelist() if n.endswith("/p1.xhtml"))).decode("utf-8")
        self.assertIn("Kd2", strip_figurine_tags(chapter))
        self.assertRegex(chapter, r'<link[^>]+href="style/style\.css"')

    def test_book_title_goes_to_the_html_and_the_epub(self):
        import zipfile

        self.app.book_title_edit.setText("Finais <básicos>")
        self.addCleanup(self.app.book_title_edit.setText, "Livro de Xadrez")
        self.process(FEN_GAME)
        self.assertIn("<title>Finais &lt;básicos&gt;</title>", self.app.get_current_html_text())
        if backend.HAS_EPUB:
            path = os.path.join(self.folder.name, "livro.epub")
            with mock.patch.object(pgn_qt_window.QFileDialog, "getSaveFileName", return_value=(path, "")):
                self.app.salvar_epub()
            self.finish()
            with zipfile.ZipFile(path) as archive:
                opf = archive.read(next(n for n in archive.namelist() if n.endswith(".opf"))).decode("utf-8")
            self.assertIn("<dc:title>Finais &lt;básicos&gt;</dc:title>", opf)

    def test_author_footer_and_inline_limit_reach_the_book(self):
        self.app.book_author_edit.setText("Ana & Bia")
        self.app.book_footer_edit.setText("© Ana 2026")
        self.app.inline_limit_spin.setValue(0)
        self.addCleanup(self.app.book_author_edit.setText, "")
        self.addCleanup(self.app.book_footer_edit.setText, "")
        self.addCleanup(self.app.inline_limit_spin.setValue, 120)
        self.process('[Event "O"]\n\n1. e4 {Centro} e5 *')
        html = self.app.get_current_html_text()
        self.assertIn('<meta name="author" content="Ana &amp; Bia">', html)
        self.assertIn("<p>© Ana 2026</p>", html)
        self.assertIn('<p class="comment">Centro</p>', html)
        path = self.export_docx()
        document = backend.Document(path)
        self.assertEqual(document.core_properties.author, "Ana & Bia")
        self.assertIn("© Ana 2026", [p.text for p in document.paragraphs])

    def test_changing_the_inline_limit_converts_again(self):
        self.process(FEN_GAME)
        self.addCleanup(self.app.inline_limit_spin.setValue, 120)
        self.app.inline_limit_spin.setValue(10)
        with mock.patch.object(backend, "export_book", wraps=backend.export_book) as export_book:
            self.export_docx()
        export_book.assert_called_once()

    def test_book_options_are_saved_with_the_settings(self):
        self.app.book_author_edit.setText("Ana")
        self.app.book_footer_edit.setText("Fim")
        self.app.inline_limit_spin.setValue(80)
        self.addCleanup(self.app.book_author_edit.setText, "")
        self.addCleanup(self.app.book_footer_edit.setText, "")
        self.addCleanup(self.app.inline_limit_spin.setValue, 120)
        data = self.app.settings_data()
        self.assertEqual((data["book_author"], data["book_footer"], data["inline_comment_max"]), ("Ana", "Fim", 80))

    # ------------------------------------------------------------ capa

    def use_cover(self, author="Ana Souza"):
        import cover

        self.app.book_author_edit.setText(author)
        self.app.cover_settings = cover.CoverSettings(template_id=cover.default_template_id())
        self.addCleanup(self.app.book_author_edit.setText, "")
        self.addCleanup(setattr, self.app, "cover_settings", None)

    def test_export_with_cover_but_no_author_is_blocked(self):
        self.use_cover(author="")
        self.process(FEN_GAME)
        self.assertNotIn("book-cover", self.app.get_current_html_text())  # sem autor, a previa sai sem capa
        with mock.patch.object(pgn_qt_window.QMessageBox, "warning") as warning, \
                mock.patch.object(pgn_qt_window.App, "open_cover_editor") as editor:
            path = self.export_docx()
        warning.assert_not_called()  # G3: aviso na barra de status, sem caixa
        self.assertIn("exige título e autor", self.app.status_lbl.text())
        editor.assert_called_once()
        self.assertFalse(os.path.exists(path))

    def test_cover_gallery_state_is_kept_even_when_the_editor_is_cancelled(self):
        import cover_dialog

        self.addCleanup(self.app.user_settings.pop, "cover_gallery", None)
        self.app.user_settings["cover_gallery"] = {"search": "vinho"}
        editor = mock.MagicMock()
        editor.return_value.exec.return_value = 0  # Cancelar
        editor.return_value.gallery_state.return_value = {"search": "ébano", "recent": ["a.b.c"]}
        with mock.patch.object(cover_dialog, "CoverEditorDialog", editor):
            self.assertFalse(self.app.open_cover_editor())
        self.assertEqual(editor.call_args.kwargs["gallery_state"], {"search": "vinho"})
        self.assertEqual(self.app.settings_data()["cover_gallery"], {"search": "ébano", "recent": ["a.b.c"]})

    def test_closing_the_cover_editor_deletes_unused_image_copies(self):
        import cover
        import cover_dialog
        from app_settings import get_user_config_dir

        store = os.path.join(get_user_config_dir(), "capas")
        os.makedirs(store, exist_ok=True)
        used, dropped = (os.path.join(store, name) for name in ("Usada-0123456789abcdef.png",
                                                                 "Trocada-fedcba9876543210.png"))
        for path in (used, dropped):
            open(path, "wb").close()
            self.addCleanup(lambda p=path: os.path.exists(p) and os.remove(p))
        self.app.cover_settings = cover.CoverSettings(template_id=cover.default_template_id(), image_path=used)
        self.addCleanup(setattr, self.app, "cover_settings", None)
        editor = mock.MagicMock()
        editor.return_value.exec.return_value = 0
        editor.return_value.gallery_state.return_value = {}
        with mock.patch.object(cover_dialog, "CoverEditorDialog", editor):
            self.app.open_cover_editor()
        self.assertTrue(os.path.isfile(used))
        self.assertFalse(os.path.exists(dropped))

    def test_cover_reaches_the_html_and_the_docx(self):
        self.use_cover()
        self.process(FEN_GAME)
        html_text = self.app.get_current_html_text()
        self.assertIn('<section class="book-cover">', html_text)
        self.assertIn("Ana Souza", html_text)
        from docx import Document

        path = self.export_docx()
        self.assertEqual(len(Document(path).inline_shapes), 1 + 1)  # capa + diagrama da FEN

    def test_cover_choice_changes_the_generated_html_without_losing_edits(self):
        import cover

        self.process(FEN_GAME)
        edited = self.app.txt_html.toPlainText().replace(figurine_html("Kd2"), figurine_html("Kd2") + " (editado)")
        self.app.txt_html.setPlainText(edited)
        text = cover.CoverText("Finais", "Ana Souza", "200 posições", "Editora Xeque")
        self.addCleanup(self.app.book_title_edit.setText, "Livro de Xadrez")
        self.addCleanup(self.app.book_author_edit.setText, "")
        self.addCleanup(setattr, self.app, "cover_settings", None)
        self.addCleanup(setattr, self.app, "book_subtitle", "")
        self.addCleanup(setattr, self.app, "book_publisher", "")
        self.app.apply_cover_choice(text, cover.CoverSettings(template_id=cover.default_template_id()))
        html_text = self.app.get_current_html_text()
        self.assertEqual(html_text.count('class="book-cover"'), 1)
        self.assertIn("(editado)", html_text)
        self.assertEqual((self.app.book_title_edit.text(), self.app.book_author_edit.text()), ("Finais", "Ana Souza"))
        data = self.app.settings_data()
        self.assertEqual((data["book_publisher"], data["cover"]["template_id"]),
                         ("Editora Xeque", cover.default_template_id()))
        self.app.apply_cover_choice(text, None)
        self.assertNotIn("book-cover", self.app.get_current_html_text())
        self.assertIn("(editado)", self.app.get_current_html_text())
        self.assertIsNone(self.app.settings_data()["cover"])

    def test_large_html_is_shown_without_highlighting(self):
        # M25: o realce de sintaxe custa ~0,4 s por MB; acima do limite o editor mostra texto puro.
        editor_document = self.app.txt_html.document()
        with mock.patch.object(pgn_qt_window.widgets, "HIGHLIGHT_MAX_CHARS", 500):
            self.app.set_html_text("<p>" + "x" * 1000 + "</p>")
            self.assertIsNone(self.app.html_highlighter.document())
            self.assertIn("sem realce", self.app.txt_html.toolTip())
            self.app.set_html_text("<p>curto</p>")
        self.assertIs(self.app.html_highlighter.document(), editor_document)
        self.assertEqual(self.app.txt_html.toolTip(), "")

    def test_empty_title_falls_back_to_the_default(self):
        self.app.book_title_edit.setText("   ")
        self.addCleanup(self.app.book_title_edit.setText, "Livro de Xadrez")
        self.assertEqual(self.app.get_book_title(), "Livro de Xadrez")

    def test_export_converts_again_when_the_text_changed(self):
        self.process(FEN_GAME)
        self.app.txt_pgn.setPlainText(FEN_GAME + "\n\n" + FEN_GAME)
        with mock.patch.object(backend, "export_book", wraps=backend.export_book) as export_book:
            self.export_docx()
        export_book.assert_called_once()

    def test_export_of_invalid_game_is_reported_with_warnings(self):
        self.app.txt_pgn.setPlainText(BAD_GAME)
        self.export_docx()
        self.assertEqual(self.shown[-1].tone, "warning")
        self.assertIn("Bh6", self.shown[-1].details)

    def test_failed_task_is_reported_and_releases_the_buttons(self):
        def broken(progress, cancel):
            raise OSError("disco cheio")

        with mock.patch.object(pgn_qt_window.App, "show_error") as show_error:
            self.app._start_job("Gravando...", broken, lambda result: None)
            self.finish()
        message = show_error.call_args[0][0]
        self.assertEqual(message.title, "A tarefa falhou")
        self.assertIn("disco cheio", message.details)
        self.assertTrue(all(b.isEnabled() for b in self.app.action_buttons))

    def test_preview_reuses_the_session_folder(self):
        self.process(FEN_GAME)
        # Vigia o mkdtemp (o TemporaryDirectory passa por ele) em vez de listar a pasta temporaria
        # do sistema, que outros processos ao mesmo tempo tambem enchem (o teste falhava por eles).
        with mock.patch.object(pgn_qt_window.webbrowser, "open") as open_browser, \
                mock.patch.object(tempfile, "mkdtemp", wraps=tempfile.mkdtemp) as mkdtemp:
            self.app.preview()
            self.app.preview()
        mkdtemp.assert_not_called()
        self.assertTrue(os.path.isfile(os.path.join(self.app.session_dir, "preview.html")))
        self.assertEqual(open_browser.call_count, 2)



@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class HtmlHighlighterTests(unittest.TestCase):
    """Realce do editor de HTML: cor do nome da tag e dos atributos."""

    def formats_of(self, text):
        from PySide6.QtGui import QTextDocument
        from PySide6.QtWidgets import QApplication

        QApplication.instance() or QApplication([])
        document = QTextDocument()
        highlighter = pgn_qt_window.HtmlEditorHighlighter(document)
        document.setPlainText(text)
        highlighter.rehighlight()  # fora da tela o Qt adia o realce
        spans = {}
        for name, fmt in highlighter.formats.items():
            color = fmt.foreground().color().name()
            for item in document.firstBlock().layout().formats():
                if item.format.foreground().color().name() == color:
                    spans.setdefault(name, []).append(text[item.start:item.start + item.length])
        return spans

    def test_tag_name_and_attributes_are_coloured(self):
        spans = self.formats_of('<section id="game-1" class="game">')
        # G4: sinais e nome da tag tem o mesmo token (code.tag), entao o trecho vem junto.
        self.assertEqual(spans["tag_name"], ["<section", ">"])
        self.assertEqual(spans["attr_name"], ["id", "class"])
        self.assertEqual(spans["attr_value"], ['"game-1"', '"game"'])

    def test_css_inside_style_is_coloured(self):
        spans = self.formats_of("<style>p.comment { color: #555; }</style>")
        self.assertEqual(spans["css_selector"], ["p.comment "])
        self.assertEqual(spans["css_property"], ["color"])
        self.assertEqual(spans["css_value"], ["#555"])


if __name__ == "__main__":
    unittest.main()
