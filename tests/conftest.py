# -*- coding: utf-8 -*-
"""Configuracao comum dos testes.

Coloca PGN_To_HTML_2 no sys.path, seja qual for o diretorio corrente, e silencia
o log do python-chess: ele registra cada lance ilegal, e os testes que usam PGN
invalido de proposito poluiam a saida.
"""
import logging
import os
import sys
import tempfile

# Ambiente dos testes de janela (UI-RNF-09). Antes de qualquer import do Qt:
# offscreen, Chromium sem GPU (sem isso a previa sai em branco), fontes do
# Windows, e APPDATA temporario para nenhum teste ler ou gravar as
# preferencias reais do usuario.
REAL_APPDATA = os.environ.get("APPDATA", "")
TEST_APPDATA = tempfile.mkdtemp(prefix="pgn_testes_appdata_")
os.environ["APPDATA"] = TEST_APPDATA
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--disable-gpu"
_WINDOWS_FONTS = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Fonts")
if os.path.isdir(_WINDOWS_FONTS):
    os.environ.setdefault("QT_QPA_FONTDIR", _WINDOWS_FONTS)

PROJECT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "PGN_To_HTML_2"))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

logging.getLogger("chess.pgn").setLevel(logging.CRITICAL)


# Pasta de saida dos testes que so olham o resultado da conversao em memoria.
# convert_pgn exige a pasta (grava diagramas); antes, o padrao "." deixava
# Diagrams/ na raiz do repositorio.
import atexit  # noqa: E402

import pytest  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402

SCRATCH_DIR = tempfile.mkdtemp(prefix="pgn_testes_")
atexit.register(shutil.rmtree, SCRATCH_DIR, True)
atexit.register(shutil.rmtree, TEST_APPDATA, True)


def child_env():
    """Ambiente para processos filhos de teste: o mesmo APPDATA temporario e o Qt offscreen."""
    return dict(os.environ)


# ---------------------------------------------------------------- janela unica
# Destruir uma janela com QWebEngineView no processo de teste da segfault na
# saida; criar varias e mante-las vivas, nao. Uma janela por sessao, nunca
# destruida; cada teste comeca com reset_window. Testes que precisam fechar
# uma janela rodam num processo filho (tests/janela_fechar.py).
_SHARED = {}
APP_FONT = ("Segoe UI", 9)  # fonte fixa da interface antes de criar a janela (capturas comparaveis)


def shared_window():
    if "window" not in _SHARED:
        from PySide6.QtGui import QFont
        from PySide6.QtWidgets import QApplication

        import PGN_para_Livro_PERFEITO8 as backend
        import pgn_qt_window

        qt_app = QApplication.instance() or QApplication([sys.argv[0]])
        qt_app.setFont(QFont(*APP_FONT))
        _SHARED["window"] = pgn_qt_window.App(backend)
    return _SHARED["window"]


def reset_window(window):
    """Estado limpo entre testes: sem resultado, editores vazios, opcoes padrao."""
    import pgn_qt_window

    window.worker.wait(60)
    window.check_queue()
    # Aparencia (G4): modo de cor do sistema (claro, offscreen) e texto a 100%.
    if window.user_settings.get("color_mode") != "system" or window.qt_app.styleSheet() == "":
        window.set_color_mode("system", save=False)
    if window.user_settings.get("ui_text_scale") != 100:
        window.set_text_scale(100, save=False)
    window.conversion_result = None
    window._result_key = None
    window.selected_game_indexes = None
    window.txt_pgn.setPlainText("")
    window.book_title_edit.setText(pgn_qt_window.DEFAULT_BOOK_TITLE)
    window.book_author_edit.setText("")
    window.info_auto = {"title": True, "author": True}
    window.info_source = None
    window.apply_wrap_editors([])  # quebra de linhas por editor (UI-RF-09)
    if hasattr(window, "settings_timer"):
        window.settings_timer.stop()  # gravacao adiada de um teste anterior nao escreve neste
    window.css_apply_timer.stop()  # CSS digitado num teste anterior nao entra no HTML deste
    window.find_bar.hide()  # titulo e autor sugeridos ao abrir um PGN
    window.book_footer_edit.setText("")
    window.inline_limit_spin.setValue(pgn_qt_window.INLINE_COMMENT_MAX)
    # Estado de edicao (G1, UI-RF-06): nada editado, tema classico, sem arquivo.
    window._cancel_requested = False
    window.set_preview_placement("side")
    window.book_panel.show()
    window._panel_user_closed = False
    for button, _content in window.sections.values():
        button.setChecked(True)
    window.toolbar_show_panel.setVisible(False)
    window._panel_forced = False
    window.last_export_path = None
    window.open_folder_button.hide()
    window.current_pgn_path = None
    window._css_exported = None
    window.txt_pgn.document().setModified(False)
    for combo, index in ((window.css_preset_combo, 0), (window.diagram_style_combo, 0), (window.diagram_side_combo, 0),
                         (window.exercise_mode_combo, 0), (window.book_index_combo, 0), (window.page_size_combo, 0), (window.viewer_mode_combo, 0),
                         (window.viewer_zoom_combo, 1)):
        combo.blockSignals(True)
        combo.setCurrentIndex(index)
        combo.blockSignals(False)
    window.auto_viewer_checkbox.setChecked(True)
    window.dark_adapt_checkbox.blockSignals(True)  # 5.9: a opcao nao vaza de um teste para o outro
    window.dark_adapt_checkbox.setChecked(False)
    window.dark_adapt_checkbox.blockSignals(False)
    window.html_view.setZoomFactor(1.0)
    window._css_preset_index = 0
    window.comments_combo.blockSignals(True)
    window.comments_combo.setCurrentIndex(0)
    window.comments_combo.blockSignals(False)
    window._comments_index = 0
    window.set_css_text(window.build_selected_preset_css())
    window.suspend_html_modified = True
    window.txt_html.setPlainText("")
    window.txt_html.document().setModified(False)
    window.suspend_html_modified = False
    window.update_export_labels()  # setPlainText zera o "editado" sem o sinal (7.5)
    window._generating = False
    window._preview_failed = False
    window._generated_inputs = None
    window._preview_context_line = None
    window._region_focus = {}
    window.set_problems([])
    window.problems_dock.hide()
    window.update_title()
    window.update_preview_banner()


# ---------------------------------------------------------------- fim da sessao
# A janela compartilhada nunca e destruida (UI-RNF-09). Na saida do interpretador,
# o Python desmonta os objetos do Qt numa ordem que depende de detalhes do codigo
# (no G2, acrescentar duas acoes ao menu bastou para a saida cair com violacao de
# acesso, depois de todos os testes passarem). Com a janela criada, a sessao
# termina sem essa desmontagem: grava a cobertura (crapper, mutator) e sai com o
# codigo do pytest.
_EXIT_STATUS = {}


def pytest_sessionfinish(session, exitstatus):
    _EXIT_STATUS["code"] = int(exitstatus)


@pytest.hookimpl(tryfirst=True)  # antes da limpeza dos outros plugins, que coleta objetos do Qt
def pytest_unconfigure(config):
    if "window" not in _SHARED or "code" not in _EXIT_STATUS:
        return
    try:
        import coverage

        current = coverage.Coverage.current()
        if current is not None:
            current.stop()
            current.save()
    except ImportError:
        pass
    sys.stdout.flush()
    sys.stderr.flush()
    code = _EXIT_STATUS["code"]
    if sys.platform == "win32":
        # os._exit chama ExitProcess, que roda o encerramento das DLLs do Qt e do Chromium;
        # 1 em 3 a 5 execucoes caia ali (faulthandler apontou a linha do os._exit).
        # TerminateProcess sai sem esse codigo; saida e cobertura ja foram gravadas.
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        # Tipos declarados: sem eles o pseudo-handle -1 vai como int de 32 bits e chega
        # invalido num Windows de 64 bits; o TerminateProcess falhava e caia no os._exit.
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
        kernel32.TerminateProcess(kernel32.GetCurrentProcess(), code)
    os._exit(code)


@pytest.fixture(autouse=True)
def _sem_caixas_modais():
    """Rede de seguranca: nenhuma caixa modal (QMessageBox().exec()) trava a suite.
    Os testes que olham o que seria mostrado substituem App.show_error ou App.ask."""
    if "PySide6.QtWidgets" not in sys.modules:
        yield
        return
    from unittest import mock

    from PySide6.QtWidgets import QMessageBox

    with mock.patch.object(QMessageBox, "exec", return_value=0):
        yield
