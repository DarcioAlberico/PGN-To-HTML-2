# -*- coding: utf-8 -*-
"""A janela nao perde o trabalho do usuario nem exporta livro diferente do que mostra
(revisao ub-mode de 2026-12-30)."""
import json
import os
import re
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    import pgn_qt_window
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QTextCursor
    from PySide6.QtWidgets import QApplication, QFileDialog
except ImportError:  # PySide6 ausente
    pgn_qt_window = None

import conftest
import cover
import settings_schema
import text_find
import ui_messages
import worker

GAME = '[Event "{n}"]\n[White "A"]\n[Black "B"]\n[Result "*"]\n\n1. e4 {{#diagram}} e5 *\n\n'


class PurosTests(unittest.TestCase):
    def test_find_previous_reaches_adjacent_matches(self):
        matches = text_find.find_matches("aaaa", "aa")
        self.assertEqual(text_find.next_index(matches, 2, backward=True), 0)

    def test_changed_span_is_only_what_differs(self):
        for old, new in (("abXcd", "abYYcd"), ("aaa", "aa"), ("aa", "aaa"), ("", "x"), ("ab", "ab")):
            text = "<<" + old + ">>"
            start, end, middle = text_find.changed_span(text, 2, 2 + len(old), new)
            self.assertEqual(text[:start] + middle + text[end:], "<<" + new + ">>")
        self.assertEqual(text_find.changed_span("<<abXcd>>", 2, 7, "abYYcd"), (4, 5, "YY"))

    def test_position_from_qt_with_emoji(self):
        self.assertEqual([text_find.from_utf16("a😀b", n) for n in (0, 1, 3, 4)], [0, 1, 2, 3])

    def test_damaged_preferences_go_back_to_the_default(self):
        self.assertEqual(settings_schema.load({"wrap_editors": [["a"]]})["wrap_editors"], [])
        settings = cover.CoverSettings.from_dict({"pages": float("nan"), "title_scale": float("inf")})
        self.assertEqual((settings.pages, settings.title_scale), (0.0, 1.0))

    def test_games_without_event_tag_are_counted(self):
        self.assertEqual(ui_messages.count_games('[White "A"]\n\n1. e4 *\n\n[White "B"]\n[Black "C"]\n\n1. d4 *\n'), 2)

    def test_worker_is_free_when_the_result_arrives(self):
        background = worker.BackgroundWorker()
        self.addCleanup(background.shutdown)
        busy = []
        put = background._events.put
        background._events.put = lambda event: (busy.append(background.busy), put(event))
        background.submit(lambda progress, cancel: 1)
        self.assertTrue(background.wait(10))
        self.assertEqual(busy, [False])


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class JanelaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = conftest.shared_window()

    def setUp(self):
        conftest.reset_window(self.app)
        self.addCleanup(conftest.reset_window, self.app)
        self.app.set_html_text("")
        self.app.set_css_text(self.app.build_selected_preset_css())
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.ask = mock.patch.object(self.app, "ask", return_value=False).start()
        self.addCleanup(mock.patch.stopall)
        self.addCleanup(setattr, self.app, "settings_path", self.app.settings_path)

    def write(self, name, text, encoding="utf-8"):
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding=encoding, newline="\n") as file_obj:
            file_obj.write(text)
        return path

    def read(self, path):
        with open(path, encoding="utf-8", newline="") as file_obj:
            return file_obj.read()

    def type_in(self, editor, text, where=QTextCursor.MoveOperation.End):
        cursor = editor.textCursor()
        cursor.movePosition(where)
        editor.setTextCursor(cursor)
        editor.insertPlainText(text)

    def finish_job(self):
        self.assertTrue(self.app.worker.wait(60))
        self.app.check_queue()

    def generate(self, pgn=""):
        self.app.txt_pgn.setPlainText(pgn or GAME.format(n="x"))
        self.app.iniciar_processamento()
        self.finish_job()

    def export_html(self, name="livro.html"):
        path = os.path.join(self.folder, name)
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(path, "")):
            self.app.salvar_html()
        return self.read(path)

    # ------------------------------------------------------------ PGN

    def test_opening_another_pgn_asks_before_dropping_the_edits(self):
        first, second = self.write("a.pgn", GAME.format(n="a")), self.write("b.pgn", GAME.format(n="b"))
        self.app.open_pgn_path(first)
        self.type_in(self.app.txt_pgn, "{editado}")
        with mock.patch.object(QFileDialog, "getOpenFileName", return_value=(second, "")):
            self.app.abrir()
        self.app.recent_files = [second]
        self.app.populate_recent_menu()
        self.app.recent_menu.actions()[0].trigger()
        self.assertEqual(self.ask.call_count, 2)
        self.assertIn("{editado}", self.app.txt_pgn.toPlainText())
        self.ask.return_value = True
        self.app.recent_menu.actions()[0].trigger()
        self.assertIn('"b"', self.app.txt_pgn.toPlainText())

    def test_failed_save_keeps_the_file(self):
        path = self.write("a.pgn", GAME.format(n="a"))
        self.app.open_pgn_path(path)
        self.type_in(self.app.txt_pgn, "{editado}")
        with mock.patch("os.replace", side_effect=OSError(28, "disco cheio")), \
                mock.patch.object(self.app, "show_error") as error:
            self.app.salvar_pgn()
        error.assert_called_once()
        self.assertEqual(self.read(path), GAME.format(n="a"))
        self.assertTrue(self.app.pgn_edited())

    def test_file_changed_by_another_program_is_not_overwritten_silently(self):
        path = self.write("a.pgn", GAME.format(n="a"))
        self.app.open_pgn_path(path)
        self.write("a.pgn", GAME.format(n="mudado por fora"))
        self.type_in(self.app.txt_pgn, "{editado}")
        self.app.salvar_pgn()
        self.ask.assert_called_once()
        self.assertIn("mudado por fora", self.read(path))
        self.ask.return_value = True
        self.app.salvar_pgn()
        self.assertIn("{editado}", self.read(path))
        self.app.salvar_pgn()  # depois de gravar, o arquivo e o da janela: sem nova pergunta
        self.assertEqual(self.ask.call_count, 2)

    def test_hard_space_survives_open_and_save(self):
        text = "1. e4 {10\u00a0000 €} *\n"
        path = self.write("a.pgn", text)
        self.app.open_pgn_path(path)
        self.app.salvar_pgn()
        self.assertEqual(self.read(path), text)

    def test_pgn_cannot_be_swapped_while_the_book_is_generated(self):
        path = self.write("b.pgn", GAME.format(n="b"))
        self.app.txt_pgn.setPlainText(GAME.format(n="a"))
        self.app.txt_pgn.document().setModified(False)
        self.app.iniciar_processamento()
        self.app.open_dropped([path])
        self.assertIn('"a"', self.app.txt_pgn.toPlainText())
        self.finish_job()

    # ------------------------------------------------------------ HTML e CSS editados

    def test_html_typed_during_generation_is_not_erased(self):
        self.generate()
        self.app.iniciar_processamento()
        self.type_in(self.app.txt_html, "<p>digitado</p>")
        self.finish_job()
        self.ask.assert_called_once()
        self.assertIn("digitado", self.app.txt_html.toPlainText())
        self.assertTrue(self.app.html_edited())

    def test_generation_without_typing_does_not_ask(self):
        self.generate()
        self.app.iniciar_processamento()
        self.finish_job()
        self.ask.assert_not_called()

    def test_edited_css_still_counts_as_edited_after_generating(self):
        self.type_in(self.app.txt_css, "\nbody{background:lime}")
        self.generate()
        self.assertTrue(self.app.css_edited())
        self.assertIn("background:lime", self.app.txt_css.toPlainText())

    def test_theme_css_does_not_count_as_edited_after_generating(self):
        self.generate()
        self.assertFalse(self.app.css_edited())

    def test_cover_keeps_the_edited_mark_and_the_undo_of_the_html(self):
        self.generate()
        self.type_in(self.app.txt_html, "<p>digitado</p>")
        text = mock.Mock(title="T", author="A", subtitle="", publisher="")
        self.app.apply_cover_choice(text, cover.CoverSettings())
        self.addCleanup(self.app.apply_cover_choice, mock.Mock(title="", author="", subtitle="", publisher=""), None)
        self.assertIn("book-cover", self.app.txt_html.toPlainText())
        self.assertTrue(self.app.html_edited())
        self.assertTrue(self.app.txt_html.document().isUndoAvailable())

    def test_cover_leaves_the_cursor_where_the_user_was_typing(self):
        self.generate()
        self.type_in(self.app.txt_html, "<p>antesdepois</p>")
        cursor = self.app.txt_html.textCursor()
        cursor.setPosition(cursor.position() - len("depois</p>"))
        self.app.txt_html.setTextCursor(cursor)
        self.app.apply_cover_choice(mock.Mock(title="T", author="A", subtitle="", publisher=""), cover.CoverSettings())
        self.addCleanup(self.app.apply_cover_choice, mock.Mock(title="", author="", subtitle="", publisher=""), None)
        self.assertIn("book-cover", self.app.txt_html.toPlainText())
        self.app.txt_html.insertPlainText("|")
        self.assertIn("antes|depois", self.app.txt_html.toPlainText())

    def test_exercises_only_still_counts_every_game_of_the_file(self):
        self.addCleanup(self.app.exercise_mode_combo.setCurrentIndex, self.app.exercise_mode_combo.currentIndex())
        self.app.exercise_mode_combo.setCurrentIndex(self.app.exercise_mode_combo.findData("exercises"))
        self.generate(GAME.format(n="x") * 2 + GAME.format(n="y").replace("#diagram", "#exercise Como?"))
        self.assertEqual(self.app.games_chip.text(), "Partidas: 3 de 3")

    def test_css_in_an_html_without_style_keeps_the_edited_mark(self):
        self.generate()
        cursor = self.app.txt_html.textCursor()
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.insertText("<p>so isto</p>")
        self.app.apply_css_changes()
        self.assertIn("<style>", self.app.txt_html.toPlainText())
        self.assertTrue(self.app.html_edited())
        self.assertTrue(self.app.txt_html.document().isUndoAvailable())

    def test_style_edited_in_the_html_tab_is_exported(self):
        self.generate()
        html = self.app.txt_html.toPlainText()
        cursor = self.app.txt_html.textCursor()
        cursor.setPosition(html.index("</style>"))
        cursor.insertText("body{background:lime}")
        self.assertIn("background:lime", self.app.txt_css.toPlainText())
        self.assertTrue(self.app.css_edited())
        self.assertIn("background:lime", self.export_html())

    def test_saved_css_is_no_longer_unsaved(self):
        self.type_in(self.app.txt_css, "\nbody{background:lime}")
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(os.path.join(self.folder, "a.css"), "")):
            self.app.save_css_file()
        self.assertNotIn("o CSS", self.app.unsaved_edits())

    def test_opening_css_reads_old_encodings_and_asks_first(self):
        path = self.write("a.css", "/* ação */ body{color:red}", encoding="cp1252")
        self.type_in(self.app.txt_css, "\nbody{background:lime}")
        with mock.patch.object(QFileDialog, "getOpenFileName", return_value=(path, "")):
            self.app.load_css_file()
            self.assertIn("lime", self.app.txt_css.toPlainText())
            self.ask.return_value = True
            self.app.load_css_file()
        self.assertIn("ação", self.app.txt_css.toPlainText())

    # ------------------------------------------------------------ livro exportado

    def test_cleaning_temporary_diagrams_keeps_those_of_the_open_book(self):
        self.generate()
        self.app.limpar_cache_diagramas()
        page = self.export_html()
        sources = re.findall(r'<img[^>]+src="([^"]+)"', page)
        self.assertTrue(sources)
        for source in sources:
            self.assertTrue(os.path.isfile(os.path.join(self.folder, source)), source)

    def test_export_follows_the_style_of_the_generated_book(self):
        combo = self.app.diagram_style_combo
        font = next(index for index in range(combo.count()) if combo.itemData(index).startswith("font:"))
        combo.setCurrentIndex(font)
        self.generate()
        combo.setCurrentIndex(0)
        page = self.export_html()
        self.assertIn('class="chess-merida-diagram', page)
        self.assertRegex(page, r"\.chess-merida-diagram[^{]*\{")

    def test_export_folder_gets_no_shared_stylesheet(self):
        self.write("style.css", "/* do usuario */")
        self.generate()
        self.export_html()
        self.assertEqual(self.read(os.path.join(self.folder, "style.css")), "/* do usuario */")

    def test_status_says_the_html_edits_are_not_in_the_epub(self):
        self.generate()
        self.type_in(self.app.txt_html, "<p>digitado</p>")
        path = os.path.join(self.folder, "a.epub")
        with mock.patch.object(QFileDialog, "getSaveFileName", return_value=(path, "")):
            self.app.salvar_epub()
        self.finish_job()
        self.assertIn("edições do HTML", self.app.status_lbl.text())

    def test_diagram_goes_to_the_right_move_after_emoji(self):
        self.generate("1. e4 {" + "😀" * 40 + "} e5 2. Nf3 Nc6 3. Bb5 a6 *")
        html = self.app.txt_html.toPlainText()
        end = html.index("f3") + 2
        cursor = self.app.txt_html.textCursor()
        cursor.setPosition(len(html[:end].encode("utf-16-le")) // 2)
        self.app.txt_html.setTextCursor(cursor)
        with mock.patch.object(self.app.backend, "infer_fen_from_html_cursor", side_effect=ValueError("x")) as infer:
            self.app.gerar_diagrama_no_html()
        self.assertEqual(infer.call_args.args[2], end)

    # ------------------------------------------------------------ previa e janela

    def test_big_preview_is_loaded_from_a_file(self):
        self.app.txt_html.setPlainText("<html><head></head><body><p>" + "x" * 40000 + "</p></body></html>")
        with mock.patch.object(self.app, "build_viewer_html", return_value=("<p>é</p>" + "x" * 2_500_000, "completo")), \
                mock.patch.object(self.app.html_view, "setHtml") as set_html, \
                mock.patch.object(self.app.html_view, "load") as load:
            self.app.refresh_html_viewer()
        set_html.assert_not_called()
        self.assertTrue(self.read(load.call_args.args[0].toLocalFile()).startswith("<p>é</p>"))

    def test_go_to_game_scrolls_only_once(self):
        self.generate(GAME.format(n="a") + GAME.format(n="b"))
        self.app.game_nav_combo.setCurrentIndex(1)
        with mock.patch.object(self.app, "scroll_viewer_to_anchor") as scroll:
            self.app.pending_scroll_anchor = "game-1"
            self.app.on_html_viewer_load_finished(True)
            self.app.on_html_viewer_load_finished(True)
        scroll.assert_called_once_with("game-1")
        self.app.pending_scroll_anchor = "game-1"
        self.app.on_html_editor_clicked()
        self.assertIsNone(self.app.pending_scroll_anchor)

    def test_marking_two_thousand_games_is_quick(self):
        from ui.games_dialog import GamesDialog

        summaries = self.app.backend.scan_pgn_headers("".join(GAME.format(n=n) for n in range(2000)))
        dialog = GamesDialog(summaries, set(), self.app.window)
        self.addCleanup(dialog.deleteLater)
        start = time.perf_counter()
        dialog.set_visible_checked(True)
        self.assertLess(time.perf_counter() - start, 3)
        self.assertEqual(len(dialog.selected_indexes()), 2000)
        self.assertTrue(dialog.accept_button.isEnabled())
        dialog.table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
        self.assertIn("1.999", dialog.count_label.text().replace("1999", "1.999"))

    def test_selection_survives_an_edit_in_games_without_event(self):
        text = '[White "A"]\n\n1. e4 *\n\n[White "B"]\n\n1. d4 *\n'
        self.app.txt_pgn.setPlainText(text)
        with mock.patch("ui.games.GamesDialog") as dialog:
            dialog.return_value.exec.return_value = pgn_qt_window.QDialog.DialogCode.Accepted \
                if hasattr(pgn_qt_window, "QDialog") else 1
            dialog.return_value.selected_indexes.return_value = [2]
            self.app.selecionar_partidas()
        self.type_in(self.app.txt_pgn, "{fim}")
        self.app.check_game_count()
        self.assertEqual(self.app.selected_game_indexes, [2])

    def test_closing_during_a_job_asks(self):
        self.app.txt_pgn.setPlainText(GAME.format(n="a"))
        self.app.txt_pgn.document().setModified(False)
        self.assertTrue(self.app.confirm_close())
        with mock.patch.object(type(self.app.worker), "busy", new_callable=mock.PropertyMock, return_value=True):
            self.assertFalse(self.app.confirm_close())
        self.ask.assert_called_once()

    def test_unreadable_preferences_do_not_stop_the_window(self):
        for data in ('{"book_title": "ação"}'.encode("cp1252"), '{"a": 1}'.encode("utf-16"), b"{", b"[" * 200000):
            path = os.path.join(self.folder, "settings.json")
            with open(path, "wb") as file_obj:
                file_obj.write(data)
            with self.subTest(data=data[:12]), \
                    mock.patch("ui.settings.get_settings_load_candidates", return_value=[path]):
                self.assertEqual(self.app.load_user_settings(), {})

    def test_preferences_are_written_whole(self):
        with mock.patch("os.replace", side_effect=OSError("disco cheio")):
            self.app.settings_path = self.write("s.json", '{"version": 2}')
            self.app.flush_user_settings()
        self.assertEqual(json.loads(self.read(self.app.settings_path)), {"version": 2})
        QApplication.processEvents()


if __name__ == "__main__":
    unittest.main()
