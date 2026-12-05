# -*- coding: utf-8 -*-
"""UI-RF-09 na janela: numeros de linha, linha atual destacada, Localizar numa barra embutida
com "3 de 12", Quebrar linhas por editor (lembrado) e realce do PGN."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    import pgn_qt_window
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QTextCursor
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
except ImportError:  # PySide6 ausente
    pgn_qt_window = None

import conftest

PGN = '[Event "Um"]\n[White "A"]\n[Black "B"]\n\n1. e4 e5 {bom} 2. Nf3 $1 Nc6 3. Bb5 a6 *\n'


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class ComentariosPgnTests(unittest.TestCase):
    """comment_ranges: os trechos de comentario que o realce do PGN pinta, linha a linha."""

    def ranges(self, text, continues=False):
        from ui.code_editor import comment_ranges

        return comment_ranges(text, continues)

    def test_chaves_na_mesma_linha(self):
        self.assertEqual(self.ranges("1. e4 {bom} e5 {otimo}"), ([(6, 11), (15, 22)], False))

    def test_ponto_e_virgula_comenta_o_resto(self):
        self.assertEqual(self.ranges("1. e4 ; resto {nao conta}"), ([(6, 25)], False))
        self.assertEqual(self.ranges("{a} ; b"), ([(0, 3), (4, 7)], False))

    def test_ponto_e_virgula_dentro_de_chaves_nao_conta(self):
        self.assertEqual(self.ranges("{a;b} c"), ([(0, 5)], False))
        # ; colado no }: a busca seguinte comeca depois do }, nao dentro do comentario.
        self.assertEqual(self.ranges("{a;} b"), ([(0, 4)], False))
        self.assertEqual(self.ranges("x;} b", continues=True), ([(0, 3)], False))

    def test_chave_aberta_passa_para_a_proxima_linha(self):
        self.assertEqual(self.ranges("1. e4 {comeca"), ([(6, 13)], True))
        self.assertEqual(self.ranges("ainda dentro", continues=True), ([(0, 12)], True))
        self.assertEqual(self.ranges("fim} 2. Nf3 {x}", continues=True), ([(0, 4), (12, 15)], False))

    def test_linha_sem_comentario(self):
        self.assertEqual(self.ranges("1. e4 e5"), ([], False))
        self.assertEqual(self.ranges(""), ([], False))
        self.assertEqual(self.ranges("", continues=True), ([(0, 0)], True))


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class EditoresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = conftest.shared_window()

    def setUp(self):
        conftest.reset_window(self.app)
        self.app.window.resize(1400, 800)
        self.app.window.show()
        self.addCleanup(self.app.window.hide)
        QApplication.processEvents()

    # ------------------------------------------------------------ numeros e linha atual
    def test_numeros_de_linha_em_todos_os_editores(self):
        for editor in (self.app.txt_pgn, self.app.txt_html, self.app.txt_css):
            editor.setPlainText("a\n" * 8)
            narrow = editor.line_number_width()
            editor.setPlainText("a\n" * 12000)
            self.assertGreater(editor.line_number_width(), narrow)
            self.assertEqual(editor.viewportMargins().left(), editor.line_number_width())
            self.assertEqual(editor.line_number_area.accessibleName(), "Números de linha")

    def test_linha_atual_destacada(self):
        editor = self.app.txt_pgn
        self.app.left_tabs.setCurrentIndex(0)
        editor.setPlainText("um\ndois\ntres\nquatro\n")
        editor.setTextCursor(QTextCursor(editor.document().findBlockByNumber(2)))
        QApplication.processEvents()
        image = editor.viewport().grab().toImage()
        y = editor.cursorRect().center().y()
        self.assertEqual(QColor(image.pixel(image.width() - 3, y)).name().upper(),
                         self.app.ui_scheme["editor.line.current"])
        other = editor.cursorRect(QTextCursor(editor.document().findBlockByNumber(0))).center().y()
        self.assertEqual(QColor(image.pixel(image.width() - 3, other)).name().upper(),
                         self.app.ui_scheme["bg.surface"])

    # ------------------------------------------------------------ localizar
    def type_query(self, text):
        from unittest import mock

        # Offscreen a janela nao fica ativa e ninguem recebe o foco: confere-se o pedido de foco.
        with mock.patch.object(self.app.find_edit, "setFocus") as focus:
            self.app.actions["find"].trigger()
        QApplication.processEvents()
        self.assertFalse(self.app.find_bar.isHidden())
        focus.assert_called_once_with()
        self.app.find_edit.selectAll()
        QTest.keyClicks(self.app.find_edit, text)

    def test_localizar_mostra_n_de_total_e_anda(self):
        self.app.txt_pgn.setPlainText(PGN)
        self.app.left_tabs.setCurrentIndex(0)
        self.app.txt_pgn.moveCursor(QTextCursor.MoveOperation.Start)
        self.type_query("N")  # sem diferenciar maiusculas: Nf3, Nc6 e o "n" de Event
        total = len(self.app.find_matches)
        self.assertGreater(total, 1)
        self.assertEqual(self.app.find_count.text(), f"1 de {total}")
        self.assertEqual(self.app.txt_pgn.textCursor().selectedText().lower(), "n")
        QTest.keyClick(self.app.find_edit, Qt.Key.Key_Return)
        self.assertEqual(self.app.find_count.text(), f"2 de {total}")
        QTest.keyClick(self.app.find_edit, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(self.app.find_count.text(), f"1 de {total}")

    def test_sem_resultado(self):
        self.app.txt_pgn.setPlainText(PGN)
        self.type_query("xyzzy")
        self.assertEqual(self.app.find_count.text(), "Nenhum resultado")
        self.assertEqual(self.app.find_edit.property("invalid"), "true")

    def test_esc_fecha_e_devolve_o_foco_ao_editor(self):
        self.app.txt_pgn.setPlainText(PGN)
        self.app.left_tabs.setCurrentIndex(0)
        self.type_query("e4")
        from unittest import mock

        with mock.patch.object(self.app.txt_pgn, "setFocus") as focus:
            QTest.keyClick(self.app.find_edit, Qt.Key.Key_Escape)
        self.assertTrue(self.app.find_bar.isHidden())
        focus.assert_called_once_with()

    def test_localiza_no_editor_da_aba_atual(self):
        self.app.txt_html.setPlainText("<p>alfa</p>\n<p>alfa</p>\n")
        self.app.left_tabs.setCurrentIndex(1)
        self.type_query("alfa")
        self.assertEqual(self.app.find_count.text(), "1 de 2")
        self.assertEqual(self.app.txt_html.textCursor().selectedText(), "alfa")

    def test_barra_tem_nomes(self):
        self.assertEqual(self.app.find_edit.accessibleName(), "Localizar no editor")
        self.assertEqual([b.accessibleName() for b in self.app.find_buttons],
                         ["Resultado anterior", "Próximo resultado", "Fechar a busca"])
        for button in self.app.find_buttons[:2]:  # setas: icone, sem texto que esprema o campo
            self.assertFalse(button.icon().isNull())
            self.assertEqual(button.text(), "")

    # ------------------------------------------------------------ quebrar linhas por editor
    def test_quebrar_linhas_vale_so_para_o_editor_da_aba(self):
        wrap = self.app.actions["toggle_wrap"]
        self.app.left_tabs.setCurrentIndex(1)  # HTML
        wrap.trigger()
        self.assertEqual(self.app.txt_html.lineWrapMode(), self.app.txt_html.LineWrapMode.WidgetWidth)
        self.assertEqual(self.app.txt_pgn.lineWrapMode(), self.app.txt_pgn.LineWrapMode.NoWrap)
        self.assertEqual(self.app.settings_data()["wrap_editors"], ["html"])
        self.app.left_tabs.setCurrentIndex(0)  # PGN: a acao mostra o estado deste editor
        self.assertFalse(wrap.isChecked())
        self.app.left_tabs.setCurrentIndex(1)
        self.assertTrue(wrap.isChecked())
        wrap.trigger()
        self.assertEqual(self.app.settings_data()["wrap_editors"], [])

    def test_quebra_salva_volta_ao_abrir(self):
        import settings_schema

        self.assertEqual(settings_schema.load({"wrap_editors": ["css", "x"]})["wrap_editors"], [])
        self.assertEqual(settings_schema.load({"wrap_editors": ["css", "pgn"]})["wrap_editors"], ["css", "pgn"])
        self.app.apply_wrap_editors(["css"])
        self.addCleanup(self.app.apply_wrap_editors, [])
        self.assertEqual(self.app.txt_css.lineWrapMode(), self.app.txt_css.LineWrapMode.WidgetWidth)
        self.assertEqual(self.app.txt_pgn.lineWrapMode(), self.app.txt_pgn.LineWrapMode.NoWrap)

    def test_barra_de_ferramentas_fora_do_tab(self):
        # UI-RF-03: a barra nao entra no Tab (tudo nela esta nos menus). O Exportar e o chip
        # Partidas sao widgets a parte e recebiam o foco inicial (o anel aparecia no Exportar).
        from PySide6.QtWidgets import QToolButton

        for button in self.app.toolbar.findChildren(QToolButton):
            self.assertEqual(button.focusPolicy(), Qt.FocusPolicy.NoFocus, button.text() or button.objectName())

    # ------------------------------------------------------------ realce do PGN
    def test_realce_do_pgn(self):
        self.app.txt_pgn.setPlainText(PGN)
        highlighter = self.app.pgn_highlighter
        highlighter.rehighlight()
        colors = self.app.ui_scheme

        def color_of(line, text):
            block = self.app.txt_pgn.document().findBlockByNumber(line)
            start = block.text().index(text)
            for fmt in block.layout().formats():
                if fmt.start <= start < fmt.start + fmt.length:
                    return fmt.format.foreground().color().name().upper()
            return None

        self.assertEqual(color_of(0, "Event"), colors["pgn.tag"])
        self.assertEqual(color_of(4, "{bom}"), colors["pgn.comment"])
        self.assertEqual(color_of(4, "$1"), colors["pgn.nag"])
        self.assertEqual(color_of(4, "2."), colors["pgn.moveno"])
        self.assertIsNone(color_of(4, "Nf3"))  # o lance fica na cor do texto


if __name__ == "__main__":
    unittest.main()


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class PgnGrandeTests(unittest.TestCase):
    def test_abrir_pgn_grande_realca_em_lotes(self):
        import tempfile

        app = conftest.shared_window()
        conftest.reset_window(app)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = os.path.join(folder.name, "grande.pgn")
        with open(path, "w", encoding="utf-8") as file_obj:
            file_obj.write(PGN.replace("Um", "{n}") * 300)
        app.open_pgn_path(path)
        self.assertTrue(app.pgn_highlighter.progressive)
        end = __import__("time").monotonic() + 10
        while app.pgn_highlighter.progressive and __import__("time").monotonic() < end:
            QApplication.processEvents()
        self.assertFalse(app.pgn_highlighter.progressive)
        last_tag = app.txt_pgn.document().findBlockByNumber(app.txt_pgn.document().blockCount() - 6)
        self.assertTrue(last_tag.text().startswith("[Event"))
        self.assertTrue(last_tag.layout().formats())
