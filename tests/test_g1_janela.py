# -*- coding: utf-8 -*-
"""G1 da Interface Grafica: ninguem perde trabalho (1.1-1.7, UI-RF-06).

Janela compartilhada da sessao (UI-RNF-09); dialogos e confirmacoes
substituidos: App.ask devolve a resposta escolhida pelo teste.
"""
import os
import tempfile
import threading
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    import pgn_qt_window
    from PySide6.QtGui import QCloseEvent, QTextCursor
except ImportError:  # PySide6 ausente
    pgn_qt_window = None

import conftest
from figurines import strip_figurine_tags
import settings_schema

GAME = '[Event "Um"]\n[White "Ana"]\n[Black "Bia"]\n\n1. e4 e5 2. Nf3 Nc6 *'
OTHER = '[Event "Dois"]\n[White "Caio"]\n[Black "Duda"]\n\n1. d4 d5 *'


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class NaoPerderTrabalhoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = conftest.shared_window()

    def setUp(self):
        patches = [mock.patch.object(pgn_qt_window.QMessageBox, name) for name in ("information", "warning", "critical")]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.shown = []
        show = mock.patch.object(pgn_qt_window.App, "show_result", lambda _self, message: self.shown.append(message))
        show.start()
        self.addCleanup(show.stop)
        self.answers = []
        self.asked = []

        def ask(_self, title, text, accept, reject):
            self.asked.append(title)
            return self.answers.pop(0) if self.answers else False

        ask_patch = mock.patch.object(pgn_qt_window.App, "ask", ask)
        ask_patch.start()
        self.addCleanup(ask_patch.stop)
        conftest.reset_window(self.app)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def finish(self):
        self.assertTrue(self.app.worker.wait(60), "o worker nao terminou")
        self.app.check_queue()

    def generate(self, pgn):
        self.app.txt_pgn.setPlainText(pgn)
        self.app.iniciar_processamento()
        self.finish()

    def type_in(self, editor, text):
        cursor = editor.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        editor.setTextCursor(cursor)
        editor.insertPlainText(text)

    # ------------------------------------------------------------ 1.1

    def test_janela_e_main_window_e_o_fechamento_passa_pela_guarda(self):
        self.assertIsInstance(self.app.window, pgn_qt_window.MainWindow)
        event = QCloseEvent()
        with mock.patch.object(pgn_qt_window.App, "confirm_close", return_value=False):
            self.app.window.closeEvent(event)
        self.assertFalse(event.isAccepted())

    # ------------------------------------------------------------ 1.2

    def test_estado_de_edicao_por_documento(self):
        self.generate(GAME)
        self.assertFalse(self.app.html_edited())
        self.assertFalse(self.app.css_edited())
        self.type_in(self.app.txt_html, "<!-- nota -->")
        self.assertTrue(self.app.html_edited())
        self.type_in(self.app.txt_css, "\n.x { color: red; }")
        self.assertTrue(self.app.css_edited())

    def test_tema_diferente_do_classico_nao_e_css_editado(self):
        self.app.css_preset_combo.setCurrentIndex(self.app.css_preset_combo.findData("modern"))
        self.assertFalse(self.app.css_edited())

    # ------------------------------------------------------------ 1.3

    def test_gerar_com_html_editado_pergunta_e_manter_nao_gera(self):
        self.generate(GAME)
        self.type_in(self.app.txt_html, "<!-- minha edicao -->")
        edited = self.app.txt_html.toPlainText()
        self.answers = [False]  # Manter edicao
        self.app.txt_pgn.setPlainText(OTHER)
        self.app.iniciar_processamento()
        self.finish()
        self.assertEqual(self.asked, ["Substituir o HTML editado?"])
        self.assertEqual(self.app.txt_html.toPlainText(), edited)

    def test_gerar_mantem_a_versao_anterior_ate_terminar(self):
        self.generate(GAME)
        before = self.app.txt_html.toPlainText()
        gate = threading.Event()
        original = self.app.backend.convert_pgn

        def slow(*args, **kwargs):
            gate.wait(10)
            return original(*args, **kwargs)

        with mock.patch.object(self.app.backend, "convert_pgn", slow):
            self.app.txt_pgn.setPlainText(OTHER)
            self.app.iniciar_processamento()
            self.assertEqual(self.app.txt_html.toPlainText(), before)
            self.assertIsNotNone(self.app.conversion_result)
            gate.set()
            self.finish()
        self.assertIn("Caio", self.app.txt_html.toPlainText())

    def test_cancelar_mantem_o_livro_anterior(self):
        self.generate(GAME)
        before = self.app.txt_html.toPlainText()
        gate = threading.Event()
        original = self.app.backend.convert_pgn

        def slow(*args, **kwargs):
            gate.wait(10)
            return original(*args, **kwargs)

        with mock.patch.object(self.app.backend, "convert_pgn", slow):
            self.app.txt_pgn.setPlainText(OTHER)
            self.app.iniciar_processamento()
            self.app.cancelar_processamento()
            gate.set()
            self.finish()
        self.assertEqual(self.app.txt_html.toPlainText(), before)
        self.assertIn("Geração cancelada. O livro anterior foi mantido.", self.app.status_lbl.text())

    # ------------------------------------------------------------ 1.4

    def test_trocar_tema_com_css_editado_pergunta_e_manter_desfaz_a_troca(self):
        self.type_in(self.app.txt_css, "\n.minha { color: red; }")
        css = self.app.txt_css.toPlainText()
        index = self.app.css_preset_combo.currentIndex()
        self.answers = [False]  # Manter meu CSS
        self.app.css_preset_combo.setCurrentIndex(self.app.css_preset_combo.findData("modern"))
        self.assertEqual(self.asked, ["Trocar o tema e descartar o CSS editado?"])
        self.assertEqual(self.app.txt_css.toPlainText(), css)
        self.assertEqual(self.app.css_preset_combo.currentIndex(), index)

    def test_trocar_tema_sem_edicao_nao_pergunta(self):
        self.app.css_preset_combo.setCurrentIndex(self.app.css_preset_combo.findData("modern"))
        self.assertEqual(self.asked, [])
        self.assertIn("Segoe UI", self.app.txt_css.toPlainText())

    # ------------------------------------------------------------ 1.5

    def test_fechar_sem_edicao_nao_pergunta(self):
        self.assertTrue(self.app.confirm_close())
        self.assertEqual(self.asked, [])

    def test_fechar_com_html_editado_pergunta(self):
        self.generate(GAME)
        self.type_in(self.app.txt_html, "<!-- x -->")
        self.answers = [False]
        self.assertFalse(self.app.confirm_close())
        self.assertEqual(self.asked, ["Fechar e descartar as edições?"])

    def test_titulo_com_arquivo_e_edicao(self):
        path = os.path.join(self.folder.name, "partidas.pgn")
        with open(path, "w", encoding="utf-8") as file_obj:
            file_obj.write(GAME)
        with mock.patch.object(pgn_qt_window.QFileDialog, "getOpenFileName", return_value=(path, "")):
            self.app.abrir()
        self.assertEqual(self.app.window.windowTitle(), "partidas.pgn — PGN → Livro de Xadrez")
        self.type_in(self.app.txt_pgn, "\n")
        self.assertEqual(self.app.window.windowTitle(), "partidas.pgn (editado) — PGN → Livro de Xadrez")

    # ------------------------------------------------------------ 1.6

    def test_aplicar_css_nao_apaga_o_desfazer_nem_marca_o_html(self):
        self.generate(GAME)
        self.assertFalse(self.app.html_edited())
        self.app.css_preset_combo.setCurrentIndex(self.app.css_preset_combo.findData("modern"))
        self.assertFalse(self.app.html_edited())
        self.type_in(self.app.txt_html, "<!-- y -->")
        self.app.css_preset_combo.setCurrentIndex(self.app.css_preset_combo.findData("classic"))
        self.assertIn("<!-- y -->", self.app.txt_html.toPlainText())
        self.assertTrue(self.app.txt_html.document().isUndoAvailable())
        self.assertTrue(self.app.html_edited())

    # ------------------------------------------------------------ 1.7

    def test_exportar_pdf_com_html_editado_avisa(self):
        self.generate(GAME)
        self.type_in(self.app.txt_html, "<!-- z -->")
        path = os.path.join(self.folder.name, "livro.pdf")
        with mock.patch.object(pgn_qt_window.QFileDialog, "getSaveFileName", return_value=(path, "")), \
                mock.patch.object(self.app.backend, "write_pdf_file"):
            self.app.salvar_pdf()
            self.finish()
        self.assertTrue(self.shown)
        self.assertIn("as edições do HTML não entram nele", self.app.status_lbl.text())


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class PreferenciasTests(unittest.TestCase):
    """1.8 e 1.9 na janela: tema x comentarios e preferencias v2 (UI-RF-07, UI-RF-11)."""

    @classmethod
    def setUpClass(cls):
        cls.app = conftest.shared_window()

    def setUp(self):
        conftest.reset_window(self.app)

    def select(self, combo, data):
        index = combo.findData(data)
        self.assertGreaterEqual(index, 0, data)
        combo.setCurrentIndex(index)

    def test_tema_e_comentarios_sao_dois_controles(self):
        self.assertEqual(self.app.css_preset_combo.count(), 24)  # 10 temas, o Noturno (5.9), 6 de 2026-12-04 e 7 de editoras
        self.assertEqual(self.app.comments_combo.count(), 3)
        self.select(self.app.css_preset_combo, "magazine")
        self.select(self.app.comments_combo, "flat")
        self.assertEqual(self.app.get_selected_css_preset(), "magazine-flat-comments")
        self.assertEqual(self.app.txt_css.toPlainText(),
                         self.app.backend.load_css_preset("magazine-flat-comments", diagram_style="classic"))
        self.select(self.app.css_preset_combo, "classic")
        self.select(self.app.comments_combo, "plain")
        self.assertEqual(self.app.get_selected_css_preset(), "classic-plain")

    def test_preferencias_v2_ida_e_volta(self):
        app = self.app
        self.select(app.css_preset_combo, "modern")
        self.select(app.comments_combo, "plain")
        self.select(app.diagram_style_combo, "font:chesscuernavaca.ttf")
        self.select(app.exercise_mode_combo, "both")
        self.select(app.viewer_mode_combo, "a4")
        self.select(app.viewer_zoom_combo, 1.5)
        app.auto_viewer_checkbox.setChecked(False)
        app.flush_user_settings()  # gravacao adiada (UI-RF-07): grava agora
        saved = settings_schema.load(app.load_user_settings())
        self.assertEqual(saved["version"], 2)
        expected = {"theme": "modern", "comments": "plain", "diagram_style": "font:chesscuernavaca.ttf", "content": "both",
                    "preview_mode": "a4", "preview_zoom": 1.5, "preview_auto": False}
        self.assertEqual({key: saved[key] for key in expected}, expected)
        self.assertTrue(saved["window_geometry"])

        conftest.reset_window(app)
        app.auto_viewer_checkbox.setChecked(True)
        app.apply_user_settings(saved)
        self.assertEqual(app.get_selected_css_preset(), "modern-plain")
        self.assertEqual(app.get_selected_diagram_style(), "font:chesscuernavaca.ttf")
        self.assertEqual(app.get_selected_exercise_mode(), "both")
        self.assertEqual(app.viewer_mode_combo.currentData(), "a4")
        self.assertEqual(app.viewer_zoom_combo.currentData(), 1.5)
        self.assertFalse(app.auto_viewer_checkbox.isChecked())
        # CSS do tema restaurado:
        self.assertEqual(app.txt_css.toPlainText(),
                         app.backend.load_css_preset("modern-plain", diagram_style="font:chesscuernavaca.ttf"))

    def test_preferencia_com_fonte_que_saiu_abre_na_que_ficou_no_lugar(self):
        # D6: Merida, Leipzig e Adventurer sairam do pacote; a preferencia gravada com elas
        # abre na fonte que ficou no lugar, e nao cai no padrao em silencio.
        app = self.app
        for old, new in (("font:chessmerida.ttf", "font:chesscuernavaca.ttf"),
                         ("font:chessleipzig.ttf", "font:chesstepoztlan.ttf"),
                         ("font:chessadventurer.ttf", "font:chessjiutepec.ttf")):
            with self.subTest(preferencia=old):
                conftest.reset_window(app)
                saved = settings_schema.load({"version": 2, "diagram_style": old})
                app.apply_user_settings(saved)
                self.assertEqual(app.get_selected_diagram_style(), new)

    def test_arquivo_corrompido_ou_v1_abre_sem_erro(self):
        # A gravacao e adiada (UI-RF-07): a pasta pode ainda nao existir neste ponto.
        os.makedirs(os.path.dirname(self.app.settings_path), exist_ok=True)
        with open(self.app.settings_path, "w", encoding="utf-8") as file_obj:
            file_obj.write("{ isto nao e json")
        self.assertEqual(settings_schema.load(self.app.load_user_settings()), settings_schema.defaults())
        with open(self.app.settings_path, "w", encoding="utf-8") as file_obj:
            file_obj.write('{"book_title": "Antigo", "engine_depth": 99}')
        loaded = settings_schema.load(self.app.load_user_settings())
        self.assertEqual((loaded["book_title"], loaded["engine_depth"]), ("Antigo", 12))

    def test_abrir_guarda_nos_recentes(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = os.path.join(folder.name, "a.pgn")
        with open(path, "w", encoding="utf-8") as file_obj:
            file_obj.write(GAME)
        with mock.patch.object(pgn_qt_window.QFileDialog, "getOpenFileName", return_value=(path, "")):
            self.app.abrir()
        self.assertEqual(self.app.recent_files[0], path)


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class EstruturaTests(unittest.TestCase):
    """1.11-1.14, 2.3, 2.5, 3.3 e 3.5 do MVP: menus, barra, painel, previa ao lado, status."""

    @classmethod
    def setUpClass(cls):
        cls.app = conftest.shared_window()

    def setUp(self):
        patches = [mock.patch.object(pgn_qt_window.QMessageBox, name) for name in ("information", "warning", "critical")]
        self.information, self.warning, self.critical = [p.start() for p in patches]
        for p in patches:
            self.addCleanup(p.stop)
        self.shown = []
        for name, fake in (("show_result", lambda _self, message: self.shown.append(message)),
                           ("ask", lambda _self, *args: False)):
            patch = mock.patch.object(pgn_qt_window.App, name, fake)
            patch.start()
            self.addCleanup(patch.stop)
        conftest.reset_window(self.app)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def finish(self):
        self.assertTrue(self.app.worker.wait(60), "o worker nao terminou")
        self.app.check_queue()

    def test_cabe_na_tela(self):
        # Janela mostrada: escondida e nunca mostrada, o Qt mede layouts ainda nao calculados e o
        # teste passava ou falhava conforme a ordem (um teste anterior que mostrasse a janela).
        self.app.window.resize(1400, 800)  # larga: painel aberto e previa ao lado
        self.app.window.show()
        self.addCleanup(self.app.window.hide)
        self.app.on_window_resized(1400)
        self.app.qt_app.processEvents()
        self.assertTrue(self.app.book_panel.isVisible())
        self.assertEqual(self.app.preview_placement, "side")
        self.assertLessEqual(self.app.window.minimumSizeHint().width(), 1024)  # portao do G1
        self.app.on_window_resized(1100)  # painel recolhe abaixo de ~1200
        self.app.qt_app.processEvents()  # o layout da janela se recalcula no laco de eventos
        self.assertLessEqual(self.app.window.minimumSizeHint().width(), 800)  # UI-RF-01

    def test_menus_e_atalhos_da_tabela(self):
        import ui_actions
        titles = [action.text() for action in self.app.window.menuBar().actions()]
        self.assertEqual(titles, [title for _key, title in ui_actions.MENUS])
        for spec in ui_actions.ACTIONS:
            action = self.app.actions[spec.id]
            self.assertEqual(action.text(), spec.text)
            self.assertEqual([key.toString() for key in action.shortcuts()], list(spec.shortcuts), spec.id)
        self.assertEqual(self.app.actions["generate"].toolTip(), "Gerar o livro a partir do PGN (F5)")

    def test_os_onze_botoes_sairam_e_ha_um_primario(self):
        from PySide6.QtWidgets import QPushButton, QToolButton
        widgets = self.app.window.findChildren(QPushButton) + self.app.window.findChildren(QToolButton)
        variants = [w.property("variant") for w in widgets if w.property("variant") == "primary"]
        self.assertEqual(variants, ["primary"])
        self.assertEqual(self.app.toolbar.widgetForAction(self.app.toolbar_generate).property("variant"), "primary")

    def test_gerar_vira_cancelar_e_progresso_so_durante_o_trabalho(self):
        self.assertFalse(self.app.progress_bar.isVisibleTo(self.app.window))
        gate = threading.Event()
        self.app._start_job("Esperando…", lambda progress, cancel: gate.wait(5), lambda result: None)
        self.assertFalse(self.app.toolbar_generate.isVisible())
        self.assertTrue(self.app.toolbar_cancel.isVisible())
        self.assertTrue(self.app.progress_bar.isVisibleTo(self.app.window))
        self.assertFalse(self.app.actions["export_pdf"].isEnabled())
        self.app.on_generate()  # F5 durante o trabalho
        self.assertEqual(self.app.status_lbl.text(), "Já em andamento. Esc cancela.")
        self.app.on_cancel_action()  # nos primeiros 600 ms e ignorado
        self.assertFalse(self.app._cancel_requested)
        gate.set()
        self.finish()
        self.assertTrue(self.app.toolbar_generate.isVisible())
        self.assertFalse(self.app.toolbar_cancel.isVisible())
        self.assertFalse(self.app.progress_bar.isVisibleTo(self.app.window))

    def test_progresso_determinado_pelo_texto_do_worker(self):
        self.app.set_busy(True)
        self.addCleanup(self.app.set_busy, False)
        self.app.worker._events.put(("status", 0, "Processando partida 2/3..."))
        self.app.check_queue()
        self.assertEqual((self.app.progress_bar.value(), self.app.progress_bar.maximum()), (2, 3))

    def test_motor_sem_executavel_avisa_no_campo_e_no_resultado(self):
        self.app.engine_path_edit.setText("")
        self.app.engine_enabled_checkbox.setChecked(True)
        self.addCleanup(self.app.engine_enabled_checkbox.setChecked, False)
        self.assertIn("Escolha o executável do motor", self.app.engine_error_lbl.text())
        self.assertFalse(self.app.engine_error_lbl.isHidden())
        self.assertEqual(self.app.engine_path_edit.accessibleDescription(), self.app.engine_error_lbl.text())
        self.app.txt_pgn.setPlainText(GAME)
        self.app.iniciar_processamento()
        self.finish()
        self.assertIn("Análise com motor pulada: executável não encontrado.", self.app.conversion_result.warnings)

    def test_editores_em_fonte_monoespacada(self):
        from PySide6.QtGui import QFontInfo
        for editor in (self.app.txt_pgn, self.app.txt_html, self.app.txt_css):
            self.assertTrue(QFontInfo(editor.font()).fixedPitch(), editor.accessibleName())

    def test_exportar_sugere_o_nome_do_pgn_aberto(self):
        pgn = os.path.join(self.folder.name, "Torneio de Linares 1993.pgn")
        with open(pgn, "w", encoding="utf-8") as out:
            out.write(GAME)
        self.app.open_pgn_path(pgn)
        self.app.iniciar_processamento()
        self.finish()
        exports = {"html": self.app.salvar_html, "epub": self.app.salvar_epub,
                   "docx": self.app.salvar_docx, "pdf": self.app.salvar_pdf}
        for extension, export in exports.items():
            with self.subTest(extension), \
                    mock.patch.object(pgn_qt_window.QFileDialog, "getSaveFileName", return_value=("", "")) as dialog:
                export()
                suggested = dialog.call_args.args[2]
                self.assertEqual(os.path.basename(suggested), f"Torneio de Linares 1993.{extension}")
                self.assertEqual(os.path.normcase(os.path.dirname(suggested)), os.path.normcase(self.folder.name))
        # Sem arquivo (o exemplo, ou PGN colado): "livro".
        self.app.open_example()
        with mock.patch.object(pgn_qt_window.QFileDialog, "getSaveFileName", return_value=("", "")) as dialog:
            self.app.salvar_pdf()
        self.assertEqual(os.path.basename(dialog.call_args.args[2]), "livro.pdf")

    def test_nome_sugerido_ao_exportar(self):
        from ui.settings import export_file_name

        self.assertEqual(export_file_name(r"C:\x\partidas.pgn", "pdf"), "partidas.pdf")
        self.assertEqual(export_file_name(r"C:\x\a.b.c.txt", "epub"), "a.b.c.epub")
        self.assertEqual(export_file_name(None, "docx"), "livro.docx")
        self.assertEqual(export_file_name(r"C:\x\.pgn", "html"), "livro.html")

    def test_exportar_html_mostra_no_status_com_abrir_pasta(self):
        self.app.txt_pgn.setPlainText(GAME)
        self.app.iniciar_processamento()
        self.finish()
        path = os.path.join(self.folder.name, "livro.html")
        with mock.patch.object(pgn_qt_window.QFileDialog, "getSaveFileName", return_value=(path, "")):
            self.app.salvar_html()
        self.information.assert_not_called()
        self.assertEqual(self.app.status_lbl.text(), "Livro exportado: livro.html")
        self.assertFalse(self.app.open_folder_button.isHidden())
        self.assertEqual(self.app.export_button.defaultAction(), self.app.actions["export_html"])
        with mock.patch.object(pgn_qt_window.QDesktopServices, "openUrl") as open_url:
            self.app.open_last_export_folder()
        self.assertEqual(os.path.normcase(open_url.call_args[0][0].toLocalFile()), os.path.normcase(self.folder.name))

    def test_soltar_arquivos(self):
        other = os.path.join(self.folder.name, "nota.docx")
        self.app.open_dropped([other])
        self.assertEqual(self.app.status_lbl.text(), "Só arquivos .pgn ou .txt.")
        path = os.path.join(self.folder.name, "jogos.pgn")
        with open(path, "w", encoding="utf-8") as file_obj:
            file_obj.write(GAME)
        self.app.open_dropped([other, path])
        self.assertEqual(self.app.txt_pgn.toPlainText(), GAME)
        self.assertEqual(self.app.current_pgn_path, path)

    def test_salvar_pgn(self):
        path = os.path.join(self.folder.name, "meu.pgn")
        self.app.txt_pgn.setPlainText(OTHER)
        with mock.patch.object(pgn_qt_window.QFileDialog, "getSaveFileName", return_value=(path, "")):
            self.app.salvar_pgn()  # sem arquivo: Salvar como
        with open(path, encoding="utf-8") as file_obj:
            self.assertEqual(file_obj.read(), OTHER)
        self.assertFalse(self.app.pgn_edited())
        self.assertEqual(self.app.window.windowTitle(), "meu.pgn — PGN → Livro de Xadrez")

    def test_faixas_de_largura(self):
        self.app.on_window_resized(1300)
        self.assertEqual(self.app.preview_placement, "side")
        self.assertFalse(self.app.book_panel.isHidden())
        self.app.on_window_resized(1100)
        self.assertTrue(self.app.book_panel.isHidden())
        self.assertEqual(self.app.preview_placement, "side")
        self.app.on_window_resized(950)
        self.assertEqual(self.app.preview_placement, "tab")
        self.assertEqual(self.app.left_tabs.tabText(self.app.left_tabs.indexOf(self.app.viewer_tab)), "Prévia")
        self.app.on_window_resized(1000)  # histerese: continua em aba
        self.assertEqual(self.app.preview_placement, "tab")
        self.app.on_window_resized(1300)
        self.assertEqual(self.app.preview_placement, "side")
        self.assertEqual(self.app.left_tabs.indexOf(self.app.viewer_tab), -1)

    def test_ctrl_1_traz_o_painel_recolhido(self):
        self.app.on_window_resized(1100)
        self.app.actions["focus_book"].trigger()
        self.assertFalse(self.app.book_panel.isHidden())
        self.app.on_window_resized(1150)  # escolha manual vence a automatica
        self.assertFalse(self.app.book_panel.isHidden())

    def test_rotulos_do_painel_nomeiam_os_campos(self):
        from PySide6.QtGui import QAccessible
        for widget, name in ((self.app.book_title_edit, "Título"), (self.app.css_preset_combo, "Tema do livro"),
                             (self.app.comments_combo, "Estilo dos comentários"),
                             (self.app.engine_path_edit, "Executável do motor")):
            interface = QAccessible.queryAccessibleInterface(widget)
            self.assertEqual(interface.text(QAccessible.Text.Name).replace("&", ""), name)

    def test_rotulos_dos_diagramas_seguem_o_glossario(self):
        labels = [self.app.diagram_style_combo.itemText(i) for i in range(self.app.diagram_style_combo.count())]
        self.assertEqual(labels[0], "Imagem (padrão)")
        self.assertEqual(labels[1:4], ["Fonte Cuernavaca", "Fonte Jiutepec", "Fonte Tepoztlan"])
        self.assertFalse([label for label in labels if "Chess" in label or "padrao" in label])

    def test_painel_recolhido_tem_botao_visivel_para_voltar(self):
        self.app.on_window_resized(1100)
        self.assertTrue(self.app.toolbar_show_panel.isVisible())
        self.app.toolbar_show_panel.trigger()
        self.assertFalse(self.app.book_panel.isHidden())
        self.app.on_window_resized(1300)
        self.assertFalse(self.app.toolbar_show_panel.isVisible())

    # ------------------------------------------------------------ editar e soltar (cobertura)

    def test_localizar_e_ir_para_a_linha_no_editor_da_aba(self):
        self.app.txt_pgn.setPlainText("linha um\nlinha dois\nlinha tres")
        self.app.left_tabs.setCurrentIndex(0)
        self.assertIs(self.app.current_editor(), self.app.txt_pgn)
        self.app.left_tabs.setCurrentIndex(2)
        self.assertIs(self.app.current_editor(), self.app.txt_css)
        self.app.left_tabs.setCurrentIndex(0)
        # Localizar virou barra embutida com "N de M" (UI-RF-09, G7); o caminho e o mesmo.
        self.app.txt_pgn.moveCursor(QTextCursor.MoveOperation.Start)
        self.app.find_in_editor()
        self.app.find_edit.setText("dois")
        self.app.run_find()
        self.assertEqual(self.app.txt_pgn.textCursor().selectedText(), "dois")
        self.app.find_edit.setText("linha")
        self.app.find_next()  # continua depois da selecao
        self.assertEqual(self.app.txt_pgn.textCursor().blockNumber(), 2)
        self.app.find_next()  # chegou ao fim: volta ao inicio
        self.assertEqual(self.app.txt_pgn.textCursor().blockNumber(), 0)
        self.app.find_edit.setText("xadrez")
        self.app.run_find()
        self.assertEqual(self.app.find_count.text(), "Nenhum resultado")
        self.app.close_find()
        with mock.patch.object(pgn_qt_window.QInputDialog, "getInt", return_value=(2, True)) as get_int:
            self.app.go_to_line()
        self.assertEqual(get_int.call_args[0][2], "Linha (1 a 3):")
        self.assertEqual(self.app.txt_pgn.textCursor().blockNumber(), 1)

    def test_arquivo_solto_no_editor_abre_e_texto_solto_cola(self):
        from PySide6.QtCore import QMimeData, QUrl
        path = os.path.join(self.folder.name, "solto.pgn")
        with open(path, "w", encoding="utf-8") as file_obj:
            file_obj.write(GAME)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(path)])
        self.assertTrue(self.app.txt_pgn.canInsertFromMimeData(mime))
        self.app.txt_pgn.insertFromMimeData(mime)
        self.assertEqual(self.app.current_pgn_path, path)
        text = QMimeData()
        text.setText("1. e4 *")
        self.app.txt_pgn.setPlainText("")
        self.app.txt_pgn.insertFromMimeData(text)
        self.assertEqual(self.app.txt_pgn.toPlainText(), "1. e4 *")

    def test_arquivo_solto_na_janela(self):
        from PySide6.QtCore import QMimeData, QUrl
        path = os.path.join(self.folder.name, "janela.pgn")
        with open(path, "w", encoding="utf-8") as file_obj:
            file_obj.write(OTHER)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(path)])
        event = mock.Mock()
        event.mimeData.return_value = mime
        self.app.window.dragEnterEvent(event)
        event.acceptProposedAction.assert_called_once()
        self.app.window.dropEvent(event)
        self.assertEqual(self.app.txt_pgn.toPlainText(), OTHER)

    def test_menu_de_recentes(self):
        path = os.path.join(self.folder.name, "recente.pgn")
        with open(path, "w", encoding="utf-8") as file_obj:
            file_obj.write(GAME)
        self.app.recent_files = [path, os.path.join(self.folder.name, "sumiu.pgn")]
        self.app.populate_recent_menu()
        actions = self.app.recent_menu.actions()
        self.assertEqual([a.text() for a in actions], ["&1 recente.pgn"])
        actions[0].trigger()
        self.assertEqual(self.app.current_pgn_path, path)
        self.app.recent_files = []
        self.app.populate_recent_menu()
        self.assertFalse(self.app.recent_menu.actions()[0].isEnabled())

    # ------------------------------------------------------------ 2.3 estados da previa

    def test_previa_vazia_gerando_e_desatualizada(self):
        banner = self.app.preview_banner
        self.assertFalse(banner.isHidden())
        self.assertEqual(self.app.preview_banner_label.text(), "O livro aparece aqui depois de Gerar livro (F5).")
        self.app.txt_pgn.setPlainText(GAME)
        gate = threading.Event()
        original = self.app.backend.convert_pgn

        def slow(*args, **kwargs):
            gate.wait(10)
            return original(*args, **kwargs)

        with mock.patch.object(self.app.backend, "convert_pgn", slow):
            self.app.iniciar_processamento()
            self.assertEqual(self.app.preview_banner_label.text(), "Gerando o livro…")
            gate.set()
            self.finish()
        self.assertTrue(banner.isHidden())
        self.app.book_title_edit.setText("Outro título")
        self.app.book_title_edit.editingFinished.emit()
        self.assertFalse(banner.isHidden())
        self.assertEqual(self.app.preview_banner_label.text(), "Prévia desatualizada: título mudou.")
        self.assertFalse(self.app.preview_banner_button.isHidden())
        index = self.app.diagram_style_combo.findData("font:chesscuernavaca.ttf")
        self.app.diagram_style_combo.setCurrentIndex(index)
        self.assertEqual(self.app.preview_banner_label.text(), "Prévia desatualizada: título e diagramas mudaram.")
        self.app.preview_banner_button.click()
        self.finish()
        self.assertTrue(banner.isHidden())

    def test_falha_da_previa_oferece_tentar_de_novo(self):
        self.app.txt_pgn.setPlainText(GAME)
        self.app.iniciar_processamento()
        self.finish()
        self.app.on_html_viewer_load_finished(False)
        self.assertEqual(self.app.preview_banner_label.text(), "Não foi possível mostrar a prévia.")
        self.assertEqual(self.app.preview_banner_button.text(), "Tentar de novo")

    # ------------------------------------------------------------ 2.2 painel do livro

    def test_painel_e_dock_fechavel_e_fixo(self):
        from PySide6.QtWidgets import QDockWidget
        dock = self.app.book_panel
        self.assertIsInstance(dock, QDockWidget)
        self.assertEqual(dock.objectName(), "book_dock")
        features = dock.features()
        self.assertTrue(features & QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.assertFalse(features & QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        self.assertFalse(features & QDockWidget.DockWidgetFeature.DockWidgetMovable)

    def test_secoes_recolhem_com_nome_e_resumo(self):
        button, content = self.app.sections["Conteúdo e análise"]
        self.assertTrue(button.isChecked())
        self.assertEqual(button.accessibleName(), "Conteúdo e análise, aberta")
        button.click()
        self.assertTrue(content.isHidden())
        self.assertEqual(button.accessibleName(), "Conteúdo e análise, recolhida")
        self.assertIn("Partidas comentadas", button.text())
        self.assertIn("motor desligado", button.text())
        button.click()
        self.assertFalse(content.isHidden())
        self.assertEqual(button.text(), "Conteúdo e análise")

    def test_secoes_recolhidas_sao_lembradas(self):
        self.app.sections["Aparência"][0].click()
        self.app.flush_user_settings()  # gravacao adiada (UI-RF-07)
        saved = settings_schema.load(self.app.load_user_settings())
        self.assertEqual(saved["closed_sections"], ["Aparência"])
        conftest.reset_window(self.app)
        self.assertFalse(self.app.sections["Aparência"][1].isHidden())
        self.app.apply_user_settings(saved)
        self.assertTrue(self.app.sections["Aparência"][1].isHidden())

    def test_fechar_o_dock_mostra_o_botao_e_nao_reabre_sozinho(self):
        self.app.book_panel.close()
        self.assertTrue(self.app.toolbar_show_panel.isVisible())
        self.app.on_window_resized(1300)
        self.assertTrue(self.app.book_panel.isHidden())  # o usuario fechou: largura nao reabre
        self.app.toolbar_show_panel.trigger()
        self.assertFalse(self.app.book_panel.isHidden())

    # ------------------------------------------------------------ 2.4 inserir diagrama pelos menus

    def book_lines(self):
        self.app.txt_pgn.setPlainText(GAME)
        self.app.iniciar_processamento()
        self.finish()
        return self.app.txt_html.toPlainText().splitlines()

    def test_menu_de_contexto_da_previa(self):
        from PySide6.QtWidgets import QMenu
        lines = self.book_lines()
        line = next(n for n, text in enumerate(lines, start=1) if "2. Nf3" in strip_figurine_tags(text))
        self.app.on_viewer_context_line(line)  # clique direito numa linha da previa
        menu = QMenu()
        self.app.fill_preview_menu(menu)
        texts = [action.text() for action in menu.actions() if action.text()]
        self.assertEqual(texts[-2:], ["Inserir diagrama depois deste lance", "Mostrar no HTML"])
        self.app.show_in_html(line)
        self.assertIs(self.app.left_tabs.currentWidget().isAncestorOf(self.app.txt_html), True)
        self.assertEqual(self.app.txt_html.textCursor().blockNumber() + 1, line)
        self.app.left_tabs.setCurrentIndex(0)
        self.app.insert_diagram_after_line(line)
        after = self.app.txt_html.toPlainText().splitlines()
        self.assertEqual(after[line - 1], lines[line - 1])  # a linha do lance fica intacta
        self.assertIn('class="diagram"', "\n".join(after[line:line + 4]))
        self.assertEqual(self.app.left_tabs.currentIndex(), 0)  # inserir pela previa nao troca de aba

    def test_previa_sem_linha_desliga_as_acoes(self):
        from PySide6.QtWidgets import QMenu
        self.app._preview_context_line = None
        self.app.pending_scroll_line = None
        menu = QMenu()
        self.app.fill_preview_menu(menu)
        self.assertFalse(any(a.isEnabled() for a in menu.actions() if a.text().startswith(("Inserir", "Mostrar"))))

    def test_menu_de_contexto_do_html_tem_inserir_diagrama(self):
        menu = self.app.txt_html.build_context_menu()
        self.assertIn(self.app.actions["insert_diagram"], menu.actions())

    def test_ponte_da_previa_entrega_o_clique_direito(self):
        page = self.app.html_view.page()
        page.javaScriptConsoleMessage(0, pgn_qt_window.VIEWER_CONTEXT_PREFIX + "7", 1, "x")
        self.assertEqual(self.app._preview_context_line, 7)
        self.assertIn("contextmenu", pgn_qt_window._build_dom_click_bridge_script())

    # ------------------------------------------------------------ 2.5 teclado e anuncios

    def test_f6_percorre_as_regioes_e_lembra_o_ultimo_foco(self):
        self.assertEqual(self.app.actions["next_region"].shortcuts()[0].toString(), "F6")
        self.assertEqual(self.app.actions["prev_region"].shortcuts()[0].toString(), "Shift+F6")
        names = [name for name, _container, _default in self.app.regions()]
        self.assertEqual(names, ["livro", "fonte", "previa"])
        with mock.patch.object(pgn_qt_window.QApplication, "focusWidget", return_value=self.app.book_title_edit):
            self.assertEqual(self.app.region_target(+1), self.app.current_editor())
            self.assertIs(self.app.region_target(-1), self.app.html_view)
        self.app.remember_focus(None, self.app.book_author_edit)
        with mock.patch.object(pgn_qt_window.QApplication, "focusWidget", return_value=self.app.html_view):
            self.assertIs(self.app.region_target(+1), self.app.book_author_edit)
        self.app.book_panel.hide()
        self.assertEqual([n for n, _c, _d in self.app.regions()], ["fonte", "previa"])

    def test_ordem_de_tab_segue_a_leitura(self):
        chain = []
        widget = self.app.window
        for _ in range(400):
            widget = widget.nextInFocusChain()
            if widget is self.app.window:
                break
            chain.append(widget)
        order = [self.app.book_title_edit, self.app.book_author_edit, self.app.engine_depth_spin,
                 self.app.txt_pgn, self.app.game_nav_combo, self.app.viewer_mode_combo]
        positions = [chain.index(widget) for widget in order]
        self.assertEqual(positions, sorted(positions))

    def test_anuncios_ao_leitor_de_tela(self):
        import a11y
        messages = []
        with mock.patch.object(a11y.QAccessible, "isActive", return_value=True),                 mock.patch.object(a11y.QAccessible, "updateAccessibility",
                                  side_effect=lambda event: messages.append((event.message(), event.politeness()))):
            self.app.txt_pgn.setPlainText(GAME)
            self.app.iniciar_processamento()
            self.finish()
            self.app.engine_path_edit.setText("")
            self.app.engine_enabled_checkbox.setChecked(True)
            self.app.engine_enabled_checkbox.setChecked(False)
        texts = [text for text, _p in messages]
        self.assertIn("Gerando o livro…", texts)
        self.assertIn("Livro gerado: 1 partida.", texts)
        polite = a11y.QAccessible.AnnouncementPoliteness
        self.assertIn(("Escolha o executável do motor, por exemplo stockfish.exe.", polite.Assertive), messages)
        with mock.patch.object(a11y.QAccessible, "updateAccessibility") as update:
            a11y.announce(self.app.window, "sem leitor de tela")  # offscreen: isActive() e falso
        update.assert_not_called()

    def test_nenhum_controle_focavel_sem_nome(self):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QAccessible
        from PySide6.QtWidgets import QWidget
        self.app.txt_pgn.setPlainText(GAME)
        self.app.iniciar_processamento()
        self.finish()
        self.app.on_window_resized(1400)
        self.app.on_html_viewer_load_finished(True)
        unnamed = []
        for widget in self.app.window.findChildren(QWidget):
            if widget.focusPolicy() == Qt.FocusPolicy.NoFocus or not widget.isVisibleTo(self.app.window):
                continue
            if self.app.html_view.isAncestorOf(widget):
                # Excecao prevista (R3-06): o widget interno do Chromium usa a interface acessivel do
                # proprio Chromium, cujo nome e o titulo da pagina; offscreen a pagina nao carrega.
                continue
            interface = QAccessible.queryAccessibleInterface(widget)
            if not (interface and interface.text(QAccessible.Text.Name).strip()):
                unnamed.append(f"{type(widget).__name__} em {type(widget.parent()).__name__}")
        self.assertEqual(unnamed, [])

    def test_chip_de_partidas(self):
        self.app.txt_pgn.setPlainText(GAME + "\n\n" + OTHER)
        self.app.iniciar_processamento()
        self.finish()
        self.assertEqual(self.app.games_chip.text(), "Partidas: 2 de 2")


if __name__ == "__main__":
    unittest.main()
