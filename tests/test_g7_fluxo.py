# -*- coding: utf-8 -*-
"""G7 7.2-7.8: requisitos da spec que ficaram sem unidade (lista no 02-roadmap.md)."""
import json
import os
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    import pgn_qt_window
    from PySide6.QtWidgets import QApplication
except ImportError:  # PySide6 ausente
    pgn_qt_window = None

import conftest
import ui_actions
import ui_messages

GAME = '[Event "{n}"]\n[White "A"]\n[Black "B"]\n[Result "*"]\n\n1. e4 e5 *\n\n'


class PurosTests(unittest.TestCase):
    def test_tempo_decorrido(self):
        self.assertEqual(ui_messages.with_elapsed("Gerando o livro…", 0.4), "Gerando o livro…")
        self.assertEqual(ui_messages.with_elapsed("Gerando o livro…", 3.7), "Gerando o livro… · 3 s")
        self.assertEqual(ui_messages.with_elapsed("Processando partida 2/9...", 75), "Processando partida 2/9... · 1 min 15 s")

    def test_contar_partidas(self):
        self.assertEqual(ui_messages.count_games(""), 0)
        self.assertEqual(ui_messages.count_games("1. e4 *"), 1)
        self.assertEqual(ui_messages.count_games(GAME.format(n=1) * 3), 3)

    def test_acoes_de_dividir_no_menu_ver(self):
        for action_id in ("split_source", "split_preview", "split_even"):
            self.assertEqual(ui_actions.by_id(action_id).menu, "view")

    def test_rotulo_sem_as_edicoes(self):
        self.assertEqual(ui_messages.export_label("Exportar &PDF…", edited=False), "Exportar &PDF…")
        self.assertEqual(ui_messages.export_label("Exportar &PDF…", edited=True), "Exportar &PDF… (sem as edições do HTML)")


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class JanelaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = conftest.shared_window()

    def setUp(self):
        conftest.reset_window(self.app)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def write(self, name, text):
        path = os.path.join(self.folder.name, name)
        with open(path, "w", encoding="utf-8") as file_obj:
            file_obj.write(text)
        return path

    # 7.2 alternativa ao arrasto do divisor (UI-RF-03, 2.5.7)
    def test_ampliar_e_dividir_sem_arrastar(self):
        self.app.window.resize(1400, 800)
        self.app.window.show()
        self.addCleanup(self.app.window.hide)
        self.app.on_window_resized(1400)
        QApplication.processEvents()
        splitter = self.app.splitter
        self.app.actions["split_even"].trigger()
        even_source, even_preview = splitter.sizes()
        self.assertLessEqual(abs(even_source - even_preview), 2)
        # Ampliar respeita a largura minima do outro lado: so se compara com a divisao igual.
        self.app.actions["split_source"].trigger()
        source, preview = splitter.sizes()
        self.assertGreater(source, even_source + 50)
        self.app.actions["split_preview"].trigger()
        source, preview = splitter.sizes()
        self.assertGreater(preview, even_preview + 50)

    def test_dividir_com_a_previa_em_aba_avisa(self):
        self.app.set_preview_placement("tab")
        self.addCleanup(self.app.set_preview_placement, "side")
        self.app.actions["split_even"].trigger()
        self.assertEqual(self.app.status_lbl.text(), "A prévia está numa aba da Fonte (janela estreita): não há divisor.")

    # 7.3 varios arquivos soltos; selecao desfeita quando o numero de partidas muda (UI-RF-10)
    def test_varios_arquivos_soltos_sao_juntados(self):
        first = self.write("a.pgn", GAME.format(n="A"))
        second = self.write("b.pgn", GAME.format(n="B"))
        self.app.open_dropped([first, second])
        text = self.app.txt_pgn.toPlainText()
        self.assertLess(text.index('[Event "A"]'), text.index('[Event "B"]'))
        self.assertIsNone(self.app.current_pgn_path)  # a juncao nao e nenhum dos arquivos
        self.assertTrue(self.app.pgn_edited())  # Salvar PGN pede onde gravar
        self.assertEqual(self.app.status_lbl.text(), "2 arquivos juntados: a.pgn, b.pgn.")

    def test_selecao_desfeita_quando_o_numero_de_partidas_muda(self):
        self.app.txt_pgn.setPlainText(GAME.format(n=1) + GAME.format(n=2) + GAME.format(n=3))
        self.app.set_game_selection([1, 2], total=3)
        self.app.txt_pgn.appendPlainText(GAME.format(n=4))
        self.app.check_game_count()
        self.assertIsNone(self.app.selected_game_indexes)
        self.assertEqual(self.app.status_lbl.text(),
                         "A escolha de partidas foi desfeita: o PGN passou de 3 para 4 partidas.")

    def test_editar_sem_mudar_o_numero_mantem_a_selecao(self):
        self.app.txt_pgn.setPlainText(GAME.format(n=1) + GAME.format(n=2))
        self.app.set_game_selection([2], total=2)
        self.app.txt_pgn.appendPlainText("{um comentario}")
        self.app.check_game_count()
        self.assertEqual(self.app.selected_game_indexes, [2])

    # 7.4 dica "Vale na proxima geracao" (UI-RF-11)
    def test_opcoes_da_proxima_geracao_tem_a_dica(self):
        for widget in (self.app.book_title_edit, self.app.book_author_edit, self.app.book_footer_edit,
                       self.app.inline_limit_spin, self.app.diagram_style_combo, self.app.exercise_mode_combo,
                       self.app.engine_enabled_checkbox, self.app.engine_path_edit, self.app.engine_depth_spin):
            self.assertTrue(widget.toolTip().endswith("Vale na próxima geração."), widget.objectName() or widget.toolTip())
        self.assertNotIn("próxima geração", self.app.css_preset_combo.toolTip())  # o tema muda na hora

    # 7.5 itens de exportacao com HTML editado (UI-RF-06)
    def test_exportar_diz_sem_as_edicoes_do_html(self):
        self.app.txt_html.setPlainText("<p>x</p>")
        self.app.txt_html.document().setModified(True)
        for action_id in ("export_epub", "export_docx", "export_pdf"):
            self.assertTrue(self.app.actions[action_id].text().endswith("(sem as edições do HTML)"), action_id)
        self.assertEqual(self.app.actions["export_html"].text(), "Exportar &HTML…")
        self.assertEqual(self.app.actions["export_pdf"].iconText(), "Exportar PDF")  # a barra continua curta
        self.app.txt_html.document().setModified(False)
        self.assertEqual(self.app.actions["export_pdf"].text(), "Exportar &PDF…")

    # 7.6 tempo decorrido no status (UI-RF-04)
    def test_status_mostra_o_tempo_decorrido(self):
        from ui import jobs

        self.app._progress_text = "Gerando o livro…"
        with mock.patch.object(jobs.time, "monotonic", return_value=self.app._busy_since + 5.2):
            self.app.refresh_elapsed()
        self.assertEqual(self.app.status_lbl.text(), "Gerando o livro… · 5 s")

    # 7.7 marca na margem do editor PGN (UI-RF-05)
    def test_problema_marcado_na_margem(self):
        bad = '[Event "x"]\n[White "A"]\n[Black "B"]\n\n1. e4 e5\n2. Bh6 *\n'
        self.app.txt_pgn.setPlainText(bad)
        self.app.validar_pgn()
        marks = self.app.txt_pgn.line_marks
        self.assertEqual(set(marks), {5})  # linha 6 (0 = primeira)
        severity, text = marks[5]
        self.assertEqual(severity, "error")
        self.assertIn("Bh6", text)
        from PySide6.QtGui import QTextCursor

        y = self.app.txt_pgn.cursorRect(QTextCursor(self.app.txt_pgn.document().findBlockByNumber(5))).center().y()
        self.assertEqual(self.app.txt_pgn.mark_at(y), marks[5])  # a dica da margem acha o problema
        other = self.app.txt_pgn.cursorRect(QTextCursor(self.app.txt_pgn.document().firstBlock())).center().y()
        self.assertIsNone(self.app.txt_pgn.mark_at(other))
        self.app.txt_pgn.insertPlainText(" ")  # editar deixa a lista desatualizada: some a marca
        self.assertEqual(self.app.txt_pgn.line_marks, {})

    # 7.8 gravacao adiada 500 ms e sempre no fechamento (UI-RF-07)
    def test_gravacao_adiada(self):
        with open(self.app.settings_path, "w", encoding="utf-8") as file_obj:
            json.dump({"book_footer": "antigo"}, file_obj)
        self.app.book_footer_edit.setText("novo")
        self.app.save_user_settings()
        with open(self.app.settings_path, encoding="utf-8") as file_obj:
            self.assertEqual(json.load(file_obj)["book_footer"], "antigo")  # ainda nao
        self.assertTrue(self.app.settings_timer.isActive())
        self.assertEqual(self.app.settings_timer.interval(), 500)
        end = time.monotonic() + 3
        while self.app.settings_timer.isActive() and time.monotonic() < end:
            QApplication.processEvents()
        with open(self.app.settings_path, encoding="utf-8") as file_obj:
            self.assertEqual(json.load(file_obj)["book_footer"], "novo")

    def test_fechar_grava_na_hora(self):
        self.app.book_footer_edit.setText("ao fechar")
        self.app.save_user_settings()
        self.app.flush_user_settings()
        self.assertFalse(self.app.settings_timer.isActive())
        with open(self.app.settings_path, encoding="utf-8") as file_obj:
            self.assertEqual(json.load(file_obj)["book_footer"], "ao fechar")


if __name__ == "__main__":
    unittest.main()
