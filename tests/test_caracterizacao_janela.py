# -*- coding: utf-8 -*-
"""G0.2: testes de caracterizacao da janela Qt (pgn_qt_window.App).

Fixam o que a janela faz HOJE, para a refatoracao seguinte (mover estas
funcoes para outros modulos) provar que nada mudou. Usam a janela unica da
sessao (UI-RNF-09); o QtWebEngine nao carrega nada: setHtml e page() sao
substituidos, e o lado Python dos callbacks do JavaScript e chamado direto.

Comportamentos estranhos fixados de proposito estao marcados com
"# caracterizacao: comportamento atual ...". O A27 (inserir diagrama logo
apos clicar na previa substitui a linha selecionada) e um expectedFailure.
"""
import copy
import os
import pathlib
import re
import shutil
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import conftest

try:
    import pgn_qt_window
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QTextCursor
    from PySide6.QtWidgets import QDialog, QLineEdit, QPushButton, QTableWidget
except ImportError:  # PySide6 ausente
    pgn_qt_window = None

import chess

CORPUS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corpus")
TIME_RE = r"\d\d:\d\d:\d\d"

SELECTION_PGN = "\n\n".join(
    f'[White "{white}"]\n[Black "{black}"]\n[ECO "{eco}"]\n[Result "{result}"]\n\n1. e4 e5 {result}'
    for white, black, eco, result in (
        ("Ana", "Bia", "C20", "1-0"),
        ("Caio", "Ana", "D02", "0-1"),
        ("Eva", "Fabio", "C45", "1/2-1/2"),
        ("Gil", "Hugo", "A00", "1-0"),
    )
)
# 90 partidas curtas: passa de 900 linhas no editor, entao a previa e "grande" (M25).
LARGE_PGN = "\n\n".join(
    f'[White "W{i}"]\n[Black "B{i}"]\n[Result "1-0"]\n\n1. e4 e5 2. Nf3 Nc6 {{comentario {i}}} 1-0'
    for i in range(1, 91)
)

_BOOKS = {}
_BOOK_DIR = os.path.join(conftest.SCRATCH_DIR, "caracterizacao_janela")


def corpus(name):
    with open(os.path.join(CORPUS_DIR, name), encoding="utf-8") as file_obj:
        return file_obj.read()


def converted_book(window, pgn_text):
    """(html, ConversionResult) de um PGN, convertido uma vez por sessao; o resultado volta copiado."""
    if pgn_text not in _BOOKS:
        output_dir = os.path.join(_BOOK_DIR, str(len(_BOOKS)))
        result = window.backend.convert_pgn(pgn_text, output_dir=output_dir)
        html = window.backend.gerar_html_final(
            result.blocks, diagram_style=result.diagram_style, summaries=result.summaries, timestamp=False
        )
        _BOOKS[pgn_text] = (html, result)
    html, result = _BOOKS[pgn_text]
    return html, copy.deepcopy(result)


def fen_after(san_moves):
    board = chess.Board()
    for san in san_moves.split():
        board.push_san(san)
    return board.fen()


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class WindowCase(unittest.TestCase):
    """Base: janela compartilhada, dialogos e QtWebEngine substituidos, estado restaurado no fim."""

    @classmethod
    def setUpClass(cls):
        cls.window = conftest.shared_window()  # uma janela por sessao, nunca destruida (UI-RNF-09)

    def setUp(self):
        w = self.window
        patches = [
            mock.patch.object(pgn_qt_window.QMessageBox, "information"),
            mock.patch.object(pgn_qt_window.QMessageBox, "warning"),
            mock.patch.object(pgn_qt_window.QMessageBox, "critical"),
        ]
        self.information, self.warning, self.critical = [p.start() for p in patches]
        for p in patches:
            self.addCleanup(p.stop)
        show = mock.patch.object(pgn_qt_window.App, "show_result", lambda _self, message: None)
        show.start()
        self.addCleanup(show.stop)
        # O Chromium nunca carrega nada nestes testes: setHtml e o JavaScript sao capturados.
        self.set_html = mock.patch.object(w.html_view, "setHtml").start()
        self.page = mock.Mock(name="page")
        mock.patch.object(w.html_view, "page", return_value=self.page).start()
        self.addCleanup(mock.patch.stopall)
        conftest.reset_window(w)
        # G2 (2.3): a previa fica ao lado da fonte; estes testes fixam o comportamento
        # com a previa escondida, que agora e o modo de tela estreita (previa em aba).
        w.set_preview_placement("tab")
        w.left_tabs.setCurrentIndex(0)
        self.saved_last_dir = w.last_dir
        self.addCleanup(self.restore_window)  # roda antes de stopall (LIFO)
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def restore_window(self):
        w = self.window
        w.left_tabs.setCurrentIndex(0)
        w.auto_viewer_checkbox.setChecked(True)
        w.viewer_mode_combo.setCurrentIndex(0)
        w.viewer_zoom_combo.setCurrentIndex(1)
        w.diagram_style_combo.setCurrentIndex(0)
        w.css_preset_combo.setCurrentIndex(0)
        w.conversion_result = None
        w.selected_game_indexes = None
        w.set_html_text("")
        w.set_css_text(w.build_selected_preset_css())
        w.txt_html.setExtraSelections([])
        w.html_viewer_timer.stop()
        w.css_apply_timer.stop()
        w.pending_scroll_line = None
        w.pending_scroll_anchor = None
        w.force_full_viewer_load = False
        w.html_viewer_dirty = False
        w.viewer_last_mode = "completo"
        w.html_view.setZoomFactor(1.0)
        w.last_dir = self.saved_last_dir
        conftest.reset_window(w)

    # ------------------------------------------------------------ ajudantes
    def load_book(self, pgn_text, register_result=True):
        html, result = converted_book(self.window, pgn_text)
        self.window.txt_pgn.setPlainText(pgn_text)
        if register_result:
            self.window.conversion_result = result
        self.window.set_html_text(html)
        self.window.html_viewer_timer.stop()
        return result

    def editor_lines(self):
        return self.window.txt_html.toPlainText().splitlines()

    def line_of(self, needle):
        """Numero (1-based) da primeira linha do editor que contem needle."""
        for number, line in enumerate(self.editor_lines(), start=1):
            if needle in line:
                return number
        raise AssertionError(f"{needle!r} nao esta no editor")

    def put_cursor_at_end_of_line(self, line_number):
        block = self.window.txt_html.document().findBlockByNumber(line_number - 1)
        cursor = QTextCursor(block)
        cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        self.window.txt_html.setTextCursor(cursor)

    def activate_viewer_tab(self):
        self.window.left_tabs.setCurrentWidget(self.window.viewer_tab)
        self.window.html_viewer_timer.stop()

    def loaded_html(self):
        """(html, url base) do ultimo setHtml."""
        self.assertTrue(self.set_html.called, "nada foi carregado no viewer")
        html, base_url = self.set_html.call_args[0]
        return html, base_url


# ======================================================================= 1
class PreviewEditorSyncTests(WindowCase):
    """Clique na previa -> linha do HTML; linha do HTML -> rolagem da previa."""

    def test_source_line_markers_tag_every_element_except_document_tags(self):
        html = (
            '<html><head><meta charset="utf-8"><title>T</title><style>p{}</style></head>\n'
            '<body><p class="x">a <span>b</span></p>\n'
            "<hr>\n"
            "<br/><img src='a.svg'>\n"
            "texto </p> <!-- <p> -->\n"
            "</body></html>"
        )
        self.assertEqual(
            self.window._inject_source_line_markers(html),
            '<html><head><meta charset="utf-8"><title>T</title><style>p{}</style></head>\n'
            '<body><p data-source-line="2" class="x">a <span data-source-line="2">b</span></p>\n'
            '<hr data-source-line="3">\n'
            "<br data-source-line=\"4\"/><img data-source-line=\"4\" src='a.svg'>\n"
            # caracterizacao: comportamento atual marca ate tag dentro de comentario HTML.
            'texto </p> <!-- <p data-source-line="5"> -->\n'
            "</body></html>",
        )

    def test_source_line_markers_drop_the_trailing_newline(self):
        # caracterizacao: comportamento atual: splitlines/join perde a quebra final.
        self.assertEqual(self.window._inject_source_line_markers("<p>a</p>\n"), '<p data-source-line="1">a</p>')

    def test_find_line_for_anchor_returns_the_line_with_the_id(self):
        self.load_book(SELECTION_PGN)
        line_2 = self.window.find_html_line_for_anchor("game-2")
        self.assertIn('id="game-2"', self.editor_lines()[line_2 - 1])
        self.assertEqual(line_2, self.line_of('id="game-2"'))
        self.assertNotIn('id="game-2"', "\n".join(self.editor_lines()[:line_2 - 1]))
        self.assertIsNone(self.window.find_html_line_for_anchor("game-99"))
        self.assertIsNone(self.window.find_html_line_for_anchor(""))
        self.assertIsNone(self.window.find_html_line_for_anchor(None))

    def test_find_line_for_anchor_accepts_single_quotes_and_not_href(self):
        self.window.set_html_text("<a href=\"#alvo\">x</a>\n<p>y</p>\n<div id='alvo'>z</div>")
        self.assertEqual(self.window.find_html_line_for_anchor("alvo"), 5)  # linhas em branco do formatador

    def test_viewer_click_selects_the_whole_html_line(self):
        self.load_book(corpus("19_opera_comentada.pgn"))
        target = self.line_of("3. d4 Bg4?!")
        self.window.on_html_viewer_line_click(target)
        cursor = self.window.txt_html.textCursor()
        self.assertEqual(cursor.selectedText(), self.editor_lines()[target - 1])
        self.assertEqual(self.window.get_current_html_line_number(), target)
        self.assertEqual(self.window.pending_scroll_line, target)
        extra = self.window.txt_html.extraSelections()
        self.assertEqual(len(extra), 1)
        self.assertEqual(extra[0].format.background().color().name(), "#fff3a3")
        self.assertRegex(self.window.viewer_status.text(), rf"^Preview atualizado em {TIME_RE} \| linha {target}$")

    def test_highlight_clamps_the_line_to_the_document(self):
        self.window.set_html_text("<p>a</p>\n<p>b</p>\n<p>c</p>")
        total = self.window.txt_html.document().blockCount()
        self.window.highlight_html_line(0)
        self.assertEqual((self.window.get_current_html_line_number(), self.window.pending_scroll_line), (1, 1))
        self.assertEqual(self.window.txt_html.textCursor().selectedText(), "<p>a</p>")
        self.window.highlight_html_line(10_000)
        self.assertEqual(self.window.pending_scroll_line, total)
        self.assertEqual(self.window.txt_html.textCursor().selectedText(), "<p>c</p>")

    def test_scroll_to_source_line_runs_javascript_with_result_callback(self):
        self.window.scroll_viewer_to_source_line(42)
        script, callback = self.page.runJavaScript.call_args[0]
        self.assertIn("const wanted = 42;", script)
        # caracterizacao: comportamento atual: o f-string gera "$42" dentro do template JS,
        # entao o seletor exato nunca casa; quem acha a linha e a busca pela mais proxima.
        self.assertIn('document.querySelector(`[data-source-line="$42"]`)', script)
        self.assertIn("Math.abs(value - wanted)", script)
        self.assertIn("target.setAttribute('data-source-selected', '1');", script)
        self.assertIn("block: 'center'", script)
        self.assertEqual(callback, self.window._on_scroll_viewer_result)
        self.window.scroll_viewer_to_source_line("7")
        self.assertIn("const wanted = 7;", self.page.runJavaScript.call_args[0][0])

    def test_scroll_result_updates_the_pending_line(self):
        w = self.window
        w.pending_scroll_line = 3
        w._on_scroll_viewer_result(None)
        self.assertEqual(w.pending_scroll_line, 3)
        w._on_scroll_viewer_result("abc")
        self.assertEqual(w.pending_scroll_line, 3)
        w._on_scroll_viewer_result([1])
        self.assertEqual(w.pending_scroll_line, 3)
        w._on_scroll_viewer_result(17.0)
        self.assertEqual(w.pending_scroll_line, 17)
        w._on_scroll_viewer_result("21")
        self.assertEqual(w.pending_scroll_line, 21)

    def test_scroll_to_anchor_runs_the_script_with_a_sanitized_anchor(self):
        # Corrigido no G0: o padrao era r"[^A-Za-z0-9_:\-.]" (barra dupla em string crua, faixa
        # invalida), e re.sub levantava re.error para qualquer ancora.
        self.window.scroll_viewer_to_anchor('game-3"><script>')
        script = self.page.runJavaScript.call_args[0][0]
        self.assertIn('document.getElementById("game-3script")', script)
        self.page.runJavaScript.reset_mock()
        for anchor in ("", None, "<>"):
            self.window.scroll_viewer_to_anchor(anchor)
        self.page.runJavaScript.assert_not_called()
    def test_editor_click_marks_the_line_and_waits_when_viewer_is_hidden(self):
        w = self.window
        w.set_html_text("<p>a</p>\n<p>b</p>\n<p>c</p>")
        w.highlight_html_line(3)
        self.set_html.reset_mock()
        w.html_viewer_dirty = False
        self.put_cursor_at_end_of_line(3)
        w.on_html_editor_clicked()
        self.assertEqual(w.txt_html.extraSelections(), [])
        self.assertEqual(w.pending_scroll_line, 3)
        self.assertTrue(w.html_viewer_dirty)
        self.assertEqual(w.viewer_status.text(), "Preview pendente...")
        self.set_html.assert_not_called()

    def test_editor_click_refreshes_the_viewer_when_it_is_visible(self):
        w = self.window
        w.set_html_text("<html><body><p>a</p>\n<p>b</p></body></html>")
        self.activate_viewer_tab()
        self.set_html.reset_mock()
        self.put_cursor_at_end_of_line(3)
        w.on_html_editor_clicked()
        self.assertEqual(w.pending_scroll_line, 3)
        html, _base = self.loaded_html()
        self.assertIn('<p data-source-line="3">b</p>', html)
        self.assertFalse(w.html_viewer_timer.isActive())

    def test_load_finished_installs_bridge_and_scrolls_to_pending_line(self):
        w = self.window
        w.viewer_last_mode = "parcial"
        w.pending_scroll_line = 5
        w.html_viewer_dirty = True
        w.on_html_viewer_load_finished(True)
        scripts = [c[0][0] for c in self.page.runJavaScript.call_args_list]
        self.assertEqual(len(scripts), 2)
        self.assertIn("__codexViewerClickBridgeInstalled", scripts[0])
        self.assertIn("const wanted = 5;", scripts[1])
        self.assertFalse(w.html_viewer_dirty)
        self.assertRegex(
            w.viewer_status.text(),
            rf"^Preview parcial atualizado em {TIME_RE} \| só a seção atual \(documento grande\)$",
        )
        w.viewer_last_mode = "completo"
        w.pending_scroll_line = None
        w.on_html_viewer_load_finished(True)
        self.assertRegex(w.viewer_status.text(), rf"^Preview completo atualizado em {TIME_RE}$")
        w.on_html_viewer_load_finished(False)
        self.assertEqual(w.viewer_status.text(), "Falha ao carregar o HTML no viewer.")

    def test_load_finished_scrolls_to_the_pending_anchor(self):
        w = self.window
        w.pending_scroll_anchor = "game-2"
        w.on_html_viewer_load_finished(True)
        scripts = [c[0][0] for c in self.page.runJavaScript.call_args_list]
        self.assertTrue(any('document.getElementById("game-2")' in script for script in scripts))
        self.assertRegex(w.viewer_status.text(), rf"^Preview completo atualizado em {TIME_RE}$")
    def test_console_message_with_prefix_calls_the_line_callback(self):
        # A ponte JS -> Python: a pagina repassa "CODEx_VIEWER_LINE:<n>" para on_html_viewer_line_click.
        page = self.window.html_view._click_page
        self.assertEqual(page.line_click_callback, self.window.on_html_viewer_line_click)
        calls = []
        with mock.patch.object(page, "line_click_callback", calls.append):
            page.javaScriptConsoleMessage(0, pgn_qt_window.VIEWER_LINE_CLICK_PREFIX + "12", 1, "x")
            page.javaScriptConsoleMessage(0, pgn_qt_window.VIEWER_LINE_CLICK_PREFIX + "xx", 1, "x")
        self.assertEqual(calls, [12])


# ======================================================================= 2
class ViewerHtmlBuildingTests(WindowCase):
    """HTML que vai para o viewer, e as funcoes de texto do editor."""

    def test_format_for_editor_separates_tags_and_collapses_blank_lines(self):
        source = "<html>\n<head>\n<style>\na{}\n<b>\n</style>\n\n\n\n<p>x</p>\ntexto\n<p>y</p>\n  <div>z</div>\n"
        self.assertEqual(
            self.window.format_html_for_editor(source),
            "<html>\n\n<head>\n\n<style>\na{}\n<b>\n</style>\n\n<p>x</p>\ntexto\n<p>y</p>\n\n  <div>z</div>",
        )
        self.assertEqual(self.window.format_html_for_editor("   "), "   ")
        self.assertEqual(self.window.format_html_for_editor(""), "")
        self.assertEqual(self.window.format_html_for_editor("<style>a{}</style>\n<p>"), "<style>a{}</style>\n\n<p>")

    def test_merge_css_replaces_the_first_style_or_goes_in_head(self):
        merge = self.window.merge_css_into_html
        self.assertEqual(
            merge("<head><STYLE media='x'>old</STYLE><style>2</style></head>", "new"),
            "<head><style>new</style><style>2</style></head>",
        )
        # caracterizacao: comportamento atual: o </HEAD> maiusculo volta minusculo.
        self.assertEqual(merge("<html><HEAD></HEAD><body></body></html>", "c"),
                         "<html><HEAD><style>c</style></head><body></body></html>")
        self.assertEqual(merge("<p>x</p>", None), "<style></style><p>x</p>")

    def test_extract_css_returns_the_first_style_block_stripped(self):
        extract = self.window.extract_css_from_html
        self.assertEqual(extract('<STYLE type="text/css">\n a{}\n</STYLE><style>b{}</style>'), "a{}")
        self.assertEqual(extract("<p>sem estilo</p>"), "")

    def test_get_current_html_merges_the_css_editor(self):
        self.window.set_html_text("<html><head><style>a{}</style></head><body><p>x</p></body></html>")
        self.assertEqual(self.window.txt_css.toPlainText(), "a{}")
        self.window.set_css_text("b{}")
        self.assertIn("<style>b{}</style>", self.window.get_current_html_text())

    def test_helper_style_depends_on_viewer_mode(self):
        w = self.window
        html = "<html><head></head><body></body></html>"
        normal = w._inject_viewer_helper_style(html)
        self.assertEqual(
            normal,
            '<html><head><style id="codex-viewer-helper-style">[data-source-selected="1"]'
            "{outline:2px solid #eab308;background:rgba(255,243,163,0.25);}</style></head><body></body></html>",
        )
        self.assertEqual(w._inject_viewer_helper_style(normal), normal)
        self.assertTrue(w._inject_viewer_helper_style("<p>x</p>").startswith('<style id="codex-viewer-helper-style">'))
        w.viewer_mode_combo.setCurrentIndex(w.viewer_mode_combo.findData("a4"))
        self.assertIn("body{background:#fff;max-width:794px;min-height:1123px;", w._inject_viewer_helper_style(html))
        w.viewer_mode_combo.setCurrentIndex(w.viewer_mode_combo.findData("ereader"))
        ereader = w._inject_viewer_helper_style(html)
        self.assertIn("body{max-width:620px;", ereader)
        self.assertIn("p.mainline{text-align:left;}", ereader)

    def test_font_urls_become_data_uris_from_the_package_fonts(self):
        # Corrigido no G0: o viewer procurava as fontes em <raiz do repositorio>/Fonts, que deixou
        # de existir em F8.1 (as fontes foram para o pacote), e repetia o format(...), o que
        # invalida a declaracao src do @font-face.
        w = self.window
        css = 'src: url("Fonts/ChessMerida.ttf") format("truetype"); x: url(Fonts/Nao.otf); y: url(img/a.png)'
        rewritten = w._rewrite_viewer_font_urls(css)
        self.assertRegex(rewritten, r'^src: url\("data:font/ttf;base64,[A-Za-z0-9+/=]{1000,}"\) format\("truetype"\); ')
        self.assertEqual(rewritten.count("format("), 2)
        missing = pathlib.Path(os.path.join(w.backend.chess_diagrams.font_dir(), "Nao.otf")).as_uri()
        self.assertTrue(rewritten.endswith(f'x: url("{missing}") format("opentype"); y: url(img/a.png)'))
    def test_font_url_without_format_gets_one(self):
        rewritten = self.window._rewrite_viewer_font_urls("src: url('Fonts/ChessMerida.ttf')")
        self.assertRegex(rewritten, r"^src: url\('data:font/ttf;base64,[A-Za-z0-9+/=]{1000,}'\) format\(\"truetype\"\)$")
    def test_diagram_urls_become_data_uris_only_for_registered_assets(self):
        w = self.window
        html = '<img src="Diagrams/x.svg"><img src=\'Diagrams/y.png\'>'
        self.assertEqual(w._rewrite_viewer_diagram_urls(html), html)  # sem conversao
        result = self.load_book(corpus("19_opera_comentada.pgn"))
        asset = result.diagram_assets[0]
        svg_name = os.path.basename(asset.svg_path)
        png_name = os.path.basename(asset.png_path)
        source = (f'<img src="Diagrams/{svg_name}"><img src=\'Diagrams/{png_name}\'>'
                  f'<img src="Diagrams/outro.svg"><img src="Fotos/{svg_name}">')
        gone = os.path.join(self.folder.name, "sumiu.svg")  # ativo cujo arquivo nao existe: ignorado
        result.diagram_assets.append(w.backend.DiagramAsset("8/8/8/8/8/8/8/8 w - - 0 1", gone, "", "Diagrams/sumiu.svg"))
        self.assertEqual(w._rewrite_viewer_diagram_urls('<img src="Diagrams/sumiu.svg">'), '<img src="Diagrams/sumiu.svg">')
        rewritten = w._rewrite_viewer_diagram_urls(source)
        self.assertRegex(rewritten, r'^<img src="data:image/svg\+xml;base64,[A-Za-z0-9+/=]+">')
        self.assertRegex(rewritten, r"<img src='data:image/png;base64,[A-Za-z0-9+/=]+'>")
        self.assertTrue(rewritten.endswith(f'<img src="Diagrams/outro.svg"><img src="Fotos/{svg_name}">'))

    def test_diagram_urls_with_backslash_and_subfolder_match_by_file_name(self):
        result = self.load_book(corpus("19_opera_comentada.pgn"))
        svg_name = os.path.basename(result.diagram_assets[0].svg_path)
        rewritten = self.window._rewrite_viewer_diagram_urls(f'<img src="Diagrams/sub/{svg_name}">')
        self.assertTrue(rewritten.startswith('<img src="data:image/svg+xml;base64,'))

    def test_manual_diagram_assets_are_embedded_too(self):
        w = self.window
        self.load_book(corpus("19_opera_comentada.pgn"))
        self.put_cursor_at_end_of_line(self.line_of("3. d4 Bg4?!"))
        w.gerar_diagrama_no_html()
        manual = w.conversion_result.diagram_assets[-1]
        self.assertIn(f'src="{manual.web_path}"', w.txt_html.toPlainText())
        rewritten = w._rewrite_viewer_diagram_urls(f'<img src="{manual.web_path}">')
        self.assertTrue(rewritten.startswith('<img src="data:image/svg+xml;base64,'))

    def test_split_body_by_horizontal_rules(self):
        split = self.window._split_html_body("<html><body a=1>A<hr>B<HR class='x'>C</body></html>")
        self.assertEqual(split, {
            "prefix": "<html><body a=1>",
            "suffix": "</body></html>",
            "parts": ["A", "B", "C"],
            "separators": ["<hr>", "<HR class='x'>"],
            "part_starts": [0, 5, 20],
            "body_start": 16,
        })
        self.assertEqual(self.window._split_html_body("<body></body>")["parts"], [""])
        self.assertIsNone(self.window._split_html_body("<p>sem body</p>"))

    def test_viewer_html_of_a_small_book_is_the_full_marked_document(self):
        self.load_book(corpus("19_opera_comentada.pgn"))
        html_text = self.window.txt_html.toPlainText().strip()
        viewer_html, mode = self.window.build_viewer_html(html_text)
        self.assertEqual(mode, "completo")
        self.assertIn('<style id="codex-viewer-helper-style">', viewer_html)
        line = self.line_of("3. d4 Bg4?!")
        self.assertIn(f'<p data-source-line="{line}" class="mainline">1. e4 e5 2. Nf3 d6 3. d4 Bg4?!', viewer_html)
        self.assertIn('<div data-source-line="', viewer_html)
        self.assertIn('<img data-source-line="', viewer_html)
        self.assertRegex(viewer_html, r'<img data-source-line="\d+" src="data:image/svg\+xml;base64,')
        self.assertNotIn('src="Diagrams/', viewer_html)
        self.assertNotIn("<body data-source-line", viewer_html)
        self.assertTrue(viewer_html.endswith("</section></body></html>"))

    def test_viewer_html_of_a_merida_book_embeds_the_font(self):
        w = self.window
        w.diagram_style_combo.setCurrentIndex(w.diagram_style_combo.findData("font:chessmerida.ttf"))
        self.assertIn('url("Fonts/ChessMerida.ttf")', w.txt_css.toPlainText())
        w.set_html_text("<html><head><style>" + w.txt_css.toPlainText() + "</style></head><body><p>x</p></body></html>")
        viewer_html, mode = w.build_viewer_html(w.txt_html.toPlainText())
        self.assertEqual(mode, "completo")
        self.assertNotIn('url("Fonts/', viewer_html)
        self.assertRegex(viewer_html, r'url\("data:font/ttf;base64,[A-Za-z0-9+/=]{1000,}"\) format\("truetype"\);')


# ======================================================================= 3
class PartialPreviewTests(WindowCase):
    """M25: previa parcial de documentos grandes, status, modo, zoom e navegacao."""

    def test_empty_editor_loads_a_blank_page(self):
        w = self.window
        w.html_viewer_dirty = True
        w.refresh_html_viewer()
        self.set_html.assert_called_once()
        html, base = self.loaded_html()
        self.assertEqual(html, "<!DOCTYPE html><html><body></body></html>")
        self.assertEqual(base, QUrl())
        self.assertFalse(w.html_viewer_dirty)
        self.assertEqual(w.viewer_status.text(), "Preview aguardando HTML...")

    def test_small_document_loads_whole_with_the_session_folder_as_base(self):
        w = self.window
        self.load_book(SELECTION_PGN)
        w.viewer_zoom_combo.setCurrentIndex(w.viewer_zoom_combo.findData(1.5))
        w.html_view.setZoomFactor(1.0)
        self.set_html.reset_mock()
        w.refresh_html_viewer()
        html, base = self.loaded_html()
        self.assertEqual(base, QUrl.fromLocalFile(os.path.join(os.path.abspath(w.session_dir), "")))
        self.assertTrue(base.toString().endswith("/"))
        for game in range(1, 5):
            self.assertIn(f'id="game-{game}"', html)
        self.assertEqual(w.viewer_last_mode, "completo")
        self.assertEqual(w.viewer_status.text(), "Atualizando preview...")
        self.assertEqual(w.html_view.zoomFactor(), 1.5)
        self.assertFalse(w.force_full_viewer_load)

    def test_large_document_loads_only_the_section_around_the_cursor(self):
        w = self.window
        self.load_book(LARGE_PGN)
        self.assertTrue(w.is_large_html_document())
        self.assertLess(len(w.txt_html.toPlainText()), 45000)  # grande pelas linhas (> 900)
        self.put_cursor_at_end_of_line(self.line_of('id="game-45"'))
        self.set_html.reset_mock()
        w.refresh_html_viewer()
        html, _base = self.loaded_html()
        self.assertEqual(w.viewer_last_mode, "parcial")
        shown = [int(n) for n in re.findall(r'<section data-source-line="\d+" id="game-(\d+)"', html)]
        self.assertIn(45, shown)
        self.assertEqual(shown, list(range(shown[0], shown[-1] + 1)))
        self.assertNotIn(1, shown)
        self.assertNotIn(90, shown)
        self.assertNotIn('class="toc"', html)
        self.assertIn('<style id="codex-viewer-helper-style">', html)
        self.assertTrue(html.rstrip().endswith("</body></html>"))
        self.assertIn('<hr data-source-line="', html)

    def test_large_document_cursor_at_the_top_starts_at_the_table_of_contents(self):
        w = self.window
        self.load_book(LARGE_PGN)
        w.txt_html.moveCursor(QTextCursor.MoveOperation.Start)
        viewer_html, mode = w.build_viewer_html(w.txt_html.toPlainText().strip())
        self.assertEqual(mode, "parcial")
        self.assertIn('class="toc"', viewer_html)
        self.assertIn('id="game-1"', viewer_html)
        self.assertNotIn('id="game-90"', viewer_html)

    def test_full_document_button_loads_everything_once(self):
        w = self.window
        self.load_book(LARGE_PGN)
        self.put_cursor_at_end_of_line(self.line_of('id="game-45"'))
        w.html_viewer_timer.start(10_000)
        w.refresh_full_html_viewer()
        self.assertFalse(w.html_viewer_timer.isActive())
        html, _base = self.loaded_html()
        self.assertIn('id="game-1"', html)
        self.assertIn('id="game-90"', html)
        self.assertEqual(w.viewer_last_mode, "completo")
        self.assertEqual(w.viewer_status.text(), "Carregando documento completo...")
        self.assertFalse(w.force_full_viewer_load)
        w.refresh_html_viewer()
        self.assertEqual(w.viewer_last_mode, "parcial")

    def test_large_document_without_body_is_shown_whole(self):
        w = self.window
        w.set_html_text("\n".join(f"<p>{i}</p>" for i in range(1000)))
        self.assertTrue(w.is_large_html_document())
        viewer_html, mode = w.build_viewer_html(w.txt_html.toPlainText())
        self.assertEqual(mode, "completo")
        self.assertIn('<p data-source-line="1">0</p>', viewer_html)

    def test_large_document_by_size_with_a_single_part(self):
        w = self.window
        w.set_html_text("<html><body><p>" + "x" * 50_000 + "</p></body></html>")
        self.assertTrue(w.is_large_html_document())
        viewer_html, mode = w.build_viewer_html(w.txt_html.toPlainText())
        # caracterizacao: comportamento atual: sem <hr> a "parcial" e o documento inteiro.
        self.assertEqual(mode, "parcial")
        self.assertIn("x" * 50_000, viewer_html)

    def test_preview_failure_is_shown_in_the_status(self):
        w = self.window
        w.set_html_text("<p>x</p>")
        w.force_full_viewer_load = True
        with mock.patch.object(w, "build_viewer_html", side_effect=RuntimeError("quebrou")):
            w.refresh_html_viewer()
        self.assertEqual(w.viewer_status.text(), "Falha no preview: quebrou")
        self.assertFalse(w.force_full_viewer_load)
        self.set_html.assert_not_called()

    def test_auto_refresh_needs_auto_on_viewer_visible_and_small_document(self):
        w = self.window
        w.set_html_text("<p>x</p>")
        self.assertFalse(w.is_viewer_tab_active())
        self.assertFalse(w.should_auto_refresh_viewer())
        self.activate_viewer_tab()
        self.assertTrue(w.is_viewer_tab_active())
        self.assertTrue(w.should_auto_refresh_viewer())
        w.auto_viewer_checkbox.setChecked(False)
        self.assertFalse(w.should_auto_refresh_viewer())
        w.auto_viewer_checkbox.setChecked(True)
        self.load_book(LARGE_PGN)
        self.assertFalse(w.should_auto_refresh_viewer())

    def test_schedule_starts_the_timer_only_when_auto_refresh_applies(self):
        w = self.window
        w.set_html_text("<p>x</p>")
        w.html_viewer_timer.stop()
        w.schedule_html_viewer_update(123)
        self.assertFalse(w.html_viewer_timer.isActive())  # aba do viewer fechada
        self.activate_viewer_tab()
        w.schedule_html_viewer_update(123)
        self.assertTrue(w.html_viewer_timer.isActive())
        self.assertEqual(w.html_viewer_timer.interval(), 123)
        w.schedule_html_viewer_update()
        self.assertEqual(w.html_viewer_timer.interval(), 900)

    def test_set_html_text_schedules_the_viewer_when_visible(self):
        w = self.window
        self.activate_viewer_tab()
        w.set_html_text("<p>x</p>")
        self.assertTrue(w.html_viewer_timer.isActive())
        self.assertEqual(w.html_viewer_timer.interval(), 350)
        self.assertEqual(w.viewer_status.text(), "Preview pendente...")

    def test_pending_status_texts(self):
        w = self.window
        w.set_html_text("<p>x</p>")
        w.update_viewer_pending_status()
        self.assertEqual(w.viewer_status.text(), "Preview pendente...")
        w.auto_viewer_checkbox.setChecked(False)
        self.assertEqual(w.viewer_status.text(), "Preview pendente. Automático desligado; use 'Atualizar'.")
        self.load_book(LARGE_PGN)
        w.update_viewer_pending_status()
        self.assertEqual(
            w.viewer_status.text(),
            "Preview pendente. Documento grande: 'Atualizar' carrega a seção atual; 'Carregar o documento inteiro', tudo.",
        )

    def test_auto_toggle_stops_or_reschedules_the_viewer(self):
        w = self.window
        w.set_html_text("<p>x</p>")
        self.activate_viewer_tab()
        w.html_viewer_timer.start(10_000)
        w.auto_viewer_checkbox.setChecked(False)
        self.assertFalse(w.html_viewer_timer.isActive())
        self.assertEqual(w.viewer_status.text(), "Preview pendente. Automático desligado; use 'Atualizar'.")
        w.html_viewer_dirty = True
        w.auto_viewer_checkbox.setChecked(True)
        self.assertTrue(w.html_viewer_timer.isActive())
        self.assertEqual(w.html_viewer_timer.interval(), 250)
        w.html_viewer_dirty = False
        w.on_auto_viewer_toggle(True)
        self.assertFalse(w.html_viewer_timer.isActive())

    def test_mode_change_marks_dirty_and_reloads_only_when_visible(self):
        w = self.window
        w.set_html_text("<html><head></head><body><p>x</p></body></html>")
        w.html_viewer_dirty = False
        w.viewer_mode_combo.setCurrentIndex(w.viewer_mode_combo.findData("a4"))
        self.assertTrue(w.html_viewer_dirty)
        self.assertEqual(w.viewer_status.text(), "Preview pendente...")
        self.set_html.assert_not_called()
        self.activate_viewer_tab()
        w.viewer_mode_combo.setCurrentIndex(w.viewer_mode_combo.findData("ereader"))
        html, _base = self.loaded_html()
        self.assertIn("body{max-width:620px;", html)

    def test_zoom_change_sets_the_view_factor(self):
        w = self.window
        w.viewer_zoom_combo.setCurrentIndex(w.viewer_zoom_combo.findData(2.0))
        self.assertEqual(w.html_view.zoomFactor(), 2.0)
        with mock.patch.object(w.viewer_zoom_combo, "currentData", return_value="abc"):
            w.on_viewer_zoom_changed(0)
        self.assertEqual(w.html_view.zoomFactor(), 1.0)
        with mock.patch.object(w.viewer_zoom_combo, "currentData", return_value=None):
            w.html_view.setZoomFactor(1.5)
            w.on_viewer_zoom_changed(0)
        self.assertEqual(w.html_view.zoomFactor(), 1.0)

    def test_game_navigation_lists_the_games_and_keeps_the_choice(self):
        w = self.window
        result = self.load_book(SELECTION_PGN)
        w.populate_game_navigation(result.summaries)
        labels = [(w.game_nav_combo.itemText(i), w.game_nav_combo.itemData(i)) for i in range(w.game_nav_combo.count())]
        self.assertEqual(labels, [
            ("Todas", ""),
            ("1. Ana – Bia [C20]", "game-1"),
            ("2. Caio – Ana [D02]", "game-2"),
            ("3. Eva – Fabio [C45]", "game-3"),
            ("4. Gil – Hugo [A00]", "game-4"),
        ])
        w.game_nav_combo.setCurrentIndex(3)
        w.populate_game_navigation(result.summaries[1:])
        self.assertEqual(w.game_nav_combo.currentData(), "game-3")
        w.populate_game_navigation(result.summaries[:1])
        self.assertEqual(w.game_nav_combo.currentData(), "")
        w.populate_game_navigation(None)
        self.assertEqual(w.game_nav_combo.count(), 1)
        self.assertFalse(w.suspend_game_nav_change)

    def test_choosing_a_game_moves_the_editor_cursor_and_scrolls_the_viewer(self):
        w = self.window
        result = self.load_book(SELECTION_PGN)
        w.populate_game_navigation(result.summaries)
        w.game_nav_combo.setCurrentIndex(w.game_nav_combo.findData("game-3"))
        self.assertEqual(w.pending_scroll_anchor, "game-3")
        self.assertEqual(w.get_current_html_line_number(), self.line_of('id="game-3"'))
        self.assertEqual(w.txt_html.textCursor().positionInBlock(), 0)
        self.set_html.assert_not_called()  # viewer fechado
        self.activate_viewer_tab()
        w.game_nav_combo.setCurrentIndex(w.game_nav_combo.findData("game-2"))
        self.assertEqual(w.pending_scroll_anchor, "game-2")
        self.loaded_html()
        w.game_nav_combo.setCurrentIndex(0)
        self.assertIsNone(w.pending_scroll_anchor)

    def test_choosing_a_game_missing_from_the_editor_keeps_the_cursor(self):
        w = self.window
        result = self.load_book(SELECTION_PGN)
        w.populate_game_navigation(result.summaries)
        w.set_html_text("<p>outro</p>")  # set_html_text nao repopula a navegacao
        w.txt_html.moveCursor(QTextCursor.MoveOperation.End)
        w.game_nav_combo.setCurrentIndex(2)
        self.assertEqual(w.pending_scroll_anchor, "game-2")
        self.assertEqual(w.txt_html.textCursor().position(), len("<p>outro</p>"))

    def test_navigation_is_ignored_while_suspended(self):
        w = self.window
        result = self.load_book(SELECTION_PGN)
        w.populate_game_navigation(result.summaries)
        w.suspend_game_nav_change = True
        self.addCleanup(setattr, w, "suspend_game_nav_change", False)
        w.game_nav_combo.setCurrentIndex(2)
        self.assertIsNone(w.pending_scroll_anchor)

    def test_clearing_the_editor_resets_navigation_and_viewer(self):
        w = self.window
        result = self.load_book(SELECTION_PGN)
        w.populate_game_navigation(result.summaries)
        self.set_html.reset_mock()
        w.set_html_text("")
        self.assertEqual(w.game_nav_combo.count(), 1)
        self.assertEqual(self.loaded_html()[0], "<!DOCTYPE html><html><body></body></html>")
        self.assertEqual(w.viewer_status.text(), "Preview aguardando HTML...")


# ======================================================================= 4
class ThemeAndCssTests(WindowCase):
    """Tema e estilo de diagrama -> CSS; CSS editado -> HTML."""

    def select_preset(self, preset):
        combo = self.window.css_preset_combo
        combo.setCurrentIndex(combo.findData(preset))

    def test_preset_change_rewrites_the_css_and_merges_it_into_the_html(self):
        w = self.window
        source = "<html><head><style>velho{}</style></head><body><p>x</p></body></html>"
        w.set_html_text(source)
        self.select_preset("modern")
        css = w.backend.load_css_preset("modern", diagram_style="classic")
        self.assertEqual(w.txt_css.toPlainText(), css)
        self.assertFalse(w.css_edited())  # G1: tema escolhido nao e CSS editado
        # G1 (1.6): so o bloco <style> e trocado, sem passar o documento inteiro pelo
        # formatador (que apagava o desfazer).
        self.assertEqual(w.txt_html.toPlainText(), w.merge_css_into_html(source, css))
        self.assertIn("/* Tema */", w.txt_html.toPlainText())
        self.assertNotIn("velho{}", w.txt_html.toPlainText())
        self.select_preset("classic")
        self.assertFalse(w.css_edited())

    def test_diagram_style_change_updates_css_unless_user_edited_it(self):
        w = self.window
        combo = w.diagram_style_combo
        combo.setCurrentIndex(combo.findData("font:chessmerida.ttf"))
        self.assertEqual(w.txt_css.toPlainText(),
                         w.backend.load_css_preset("classic", diagram_style="font:chessmerida.ttf"))
        self.assertIn("@font-face", w.txt_css.toPlainText())
        w.txt_css.setPlainText("meu{}")  # edicao do usuario
        combo.setCurrentIndex(combo.findData("classic"))
        self.assertEqual(w.txt_css.toPlainText(), "meu{}")
        w.set_css_text(w.build_selected_preset_css())
        self.select_preset("modern")
        combo.setCurrentIndex(combo.findData("font:chessleipzig.ttf"))
        # G1 (UI-RF-06): tema nao classico deixou de contar como CSS editado; trocar o
        # estilo de diagrama atualiza o CSS (antes ficava preso no anterior).
        self.assertIn("ChessLeipzig", w.txt_css.toPlainText())

    def test_effective_diagram_style_prefers_the_conversion(self):
        w = self.window
        combo = w.diagram_style_combo
        combo.setCurrentIndex(combo.findData("font:chessadventurer.ttf"))
        self.assertEqual(w.get_effective_diagram_style(), "font:chessadventurer.ttf")
        w.conversion_result = w.backend.ConversionResult(diagram_style="classic")
        self.assertEqual(w.get_effective_diagram_style(), "classic")

    def test_apply_css_keeps_cursor_and_marks_the_viewer_pending(self):
        w = self.window
        w.set_html_text("<html><head><style>a{}</style></head><body><p>x</p></body></html>")
        w.txt_html.moveCursor(QTextCursor.MoveOperation.End)
        end = w.txt_html.textCursor().position()
        w.set_css_text("b{}")
        w.html_viewer_dirty = False
        w.apply_css_changes()
        self.assertEqual(w.txt_html.toPlainText(), "<html><head><style>b{}</style></head><body><p>x</p></body></html>")
        self.assertEqual(w.txt_html.textCursor().position(), end)
        self.assertTrue(w.html_viewer_dirty)
        self.assertEqual(w.viewer_status.text(), "Preview pendente...")

    def test_apply_css_with_empty_editor_does_nothing(self):
        w = self.window
        w.viewer_status.setText("antes")
        w.apply_css_changes()
        self.assertEqual(w.txt_html.toPlainText(), "")
        self.assertEqual(w.viewer_status.text(), "antes")
        self.assertFalse(w.html_viewer_dirty)

    def test_apply_css_with_unchanged_text_only_marks_pending(self):
        w = self.window
        w.set_html_text("<style>a{}</style><p>x</p>")
        before = w.txt_html.toPlainText()
        with mock.patch.object(w.txt_html, "setPlainText") as set_text:
            w.apply_css_changes()
        set_text.assert_not_called()
        self.assertEqual(w.txt_html.toPlainText(), before)
        self.assertTrue(w.html_viewer_dirty)

    def test_typing_css_marks_it_modified_and_debounces(self):
        w = self.window
        w.txt_css.setPlainText("c{}")
        self.assertTrue(w.css_edited())
        self.assertTrue(w.css_apply_timer.isActive())
        self.assertEqual(w.css_apply_timer.interval(), 300)
        w.css_apply_timer.stop()
        w.set_css_text("d{}")  # texto vindo do programa nao conta como edicao
        self.assertFalse(w.css_edited())
        self.assertFalse(w.css_apply_timer.isActive())

    def test_load_css_file_replaces_css_and_applies_it(self):
        w = self.window
        w.set_html_text("<html><head><style>a{}</style></head><body></body></html>")
        path = os.path.join(self.folder.name, "tema.css")
        with open(path, "w", encoding="utf-8") as file_obj:
            file_obj.write("p { color: red; }")
        with mock.patch.object(pgn_qt_window.QFileDialog, "getOpenFileName", return_value=(path, "")) as dialog:
            w.load_css_file()
        self.assertEqual(dialog.call_args[0][1:], ("Carregar CSS", self.saved_last_dir, "CSS (*.css);;Todos (*.*)"))
        self.assertEqual(w.txt_css.toPlainText(), "p { color: red; }")
        self.assertTrue(w.css_edited())
        self.assertIn("<style>p { color: red; }</style>", w.txt_html.toPlainText())
        self.assertEqual(w.status_lbl.text(), "CSS carregado: tema.css")
        self.assertEqual(os.path.normcase(w.last_dir), os.path.normcase(self.folder.name))

    def test_load_css_file_cancel_and_error(self):
        w = self.window
        w.set_css_text("x{}")
        with mock.patch.object(pgn_qt_window.QFileDialog, "getOpenFileName", return_value=("", "")):
            w.load_css_file()
        self.assertEqual(w.txt_css.toPlainText(), "x{}")
        missing = os.path.join(self.folder.name, "nao.css")
        with mock.patch.object(pgn_qt_window.QFileDialog, "getOpenFileName", return_value=(missing, "")), \
                mock.patch.object(pgn_qt_window.App, "show_error") as show_error:
            w.load_css_file()
        # G3 (3.4): erro no padrao o-que/por-que/o-que-fazer, detalhes recolhidos.
        message = show_error.call_args[0][0]
        self.assertEqual(message.title, "Não foi possível abrir o CSS")
        self.assertIn("nao.css", message.text)
        self.assertIn("FileNotFoundError", message.details)
        self.assertEqual(w.txt_css.toPlainText(), "x{}")

    def test_save_css_file_writes_the_current_css(self):
        w = self.window
        w.set_css_text("q{}")
        path = os.path.join(self.folder.name, "saida.css")
        with mock.patch.object(pgn_qt_window.QFileDialog, "getSaveFileName", return_value=(path, "")) as dialog:
            w.save_css_file()
        self.assertEqual(dialog.call_args[0][1:],
                         ("Salvar CSS", os.path.join(self.saved_last_dir, "style.css"), "CSS (*.css)"))
        with open(path, encoding="utf-8") as file_obj:
            self.assertEqual(file_obj.read(), "q{}")
        self.assertEqual(w.status_lbl.text(), "CSS salvo: saida.css")

    def test_save_css_file_uses_the_preset_when_editor_is_blank(self):
        w = self.window
        w.set_css_text("   ")
        path = os.path.join(self.folder.name, "preset.css")
        with mock.patch.object(pgn_qt_window.QFileDialog, "getSaveFileName", return_value=(path, "")):
            w.save_css_file()
        with open(path, encoding="utf-8") as file_obj:
            self.assertEqual(file_obj.read(), w.build_selected_preset_css())

    def test_save_css_file_cancel_empty_and_error(self):
        w = self.window
        with mock.patch.object(pgn_qt_window.QFileDialog, "getSaveFileName", return_value=("", "")):
            w.save_css_file()
        self.assertFalse(os.listdir(self.folder.name))
        w.set_css_text("")
        with mock.patch.object(w, "build_selected_preset_css", return_value=""), \
                mock.patch.object(pgn_qt_window.QFileDialog, "getSaveFileName") as dialog:
            w.save_css_file()
        dialog.assert_not_called()
        self.warning.assert_called_once()
        self.assertEqual(self.warning.call_args[0][1:], ("Sem CSS", "Não há CSS para salvar."))
        bad = os.path.join(self.folder.name, "nao_existe", "x.css")
        w.set_css_text("z{}")
        with mock.patch.object(pgn_qt_window.QFileDialog, "getSaveFileName", return_value=(bad, "")), \
                mock.patch.object(pgn_qt_window.App, "show_error") as show_error:
            w.save_css_file()
        self.assertEqual(show_error.call_args[0][0].title, "Não foi possível salvar o CSS")


# ======================================================================= 5
class DiagramAtCursorTests(WindowCase):
    """Gerar Diagrama: posicao do cursor no HTML -> bloco de diagrama + ativo registrado."""

    def setUp(self):
        super().setUp()
        self.pgn = corpus("19_opera_comentada.pgn")

    def test_manual_diagram_dir_lives_in_the_session_temp_folder(self):
        w = self.window
        path = w.get_manual_diagram_dir()
        self.assertEqual(path, os.path.join(w.manual_diagram_root, "Diagrams"))
        self.assertTrue(os.path.isdir(path))
        self.assertEqual(w.get_manual_diagram_dir(), path)

    def test_diagram_is_inserted_at_the_cursor_and_registered(self):
        w = self.window
        result = self.load_book(self.pgn)
        assets_before = len(result.diagram_assets)
        line = self.line_of("3. d4 Bg4?!")
        line_text = self.editor_lines()[line - 1]
        self.put_cursor_at_end_of_line(line)
        offset = w.txt_html.textCursor().position()
        before = w.txt_html.toPlainText()
        w.gerar_diagrama_no_html()
        fen = fen_after("e4 e5 Nf3 d6 d4 Bg4")
        after = w.txt_html.toPlainText()
        self.assertEqual(after[:offset], before[:offset])
        self.assertEqual(after[-(len(before) - offset):], before[offset:])
        snippet = after[offset:len(after) - (len(before) - offset)]
        self.assertTrue(snippet.startswith('\n\n<div class="diagram"><img src="Diagrams/diagram_'))
        # G5 (5.6): sem o FEN no alt; o FEN vai em data-fen.
        self.assertIn(f'alt="Diagrama da posição. Brancas jogam." data-fen="{fen}"></div>', snippet)
        self.assertIn('class="lichess-btn"', snippet)
        self.assertIn(fen.replace(" ", "_"), snippet)
        self.assertTrue(snippet.endswith("\n"))
        self.assertIn(line_text, after)
        self.assertEqual(len(w.conversion_result.diagram_assets), assets_before + 1)
        asset = w.conversion_result.diagram_assets[-1]
        self.assertEqual(asset.fen, fen)
        self.assertTrue(asset.svg_path.startswith(w.get_manual_diagram_dir()))
        self.assertTrue(os.path.isfile(asset.svg_path) and os.path.isfile(asset.png_path))
        self.assertEqual(asset.web_path, "Diagrams/" + os.path.basename(asset.svg_path))
        self.assertEqual(w.txt_html.textCursor().position(), offset + len(snippet))
        self.assertTrue(w.html_viewer_dirty)
        self.assertEqual(w.status_lbl.text(), "Diagrama inserido no HTML.")
        self.warning.assert_not_called()

    def test_diagram_without_conversion_result_is_inserted_but_not_registered(self):
        w = self.window
        self.load_book(self.pgn, register_result=False)
        self.put_cursor_at_end_of_line(self.line_of("3. d4 Bg4?!"))
        w.gerar_diagrama_no_html()
        self.assertIsNone(w.conversion_result)
        self.assertEqual(w.status_lbl.text(), "Diagrama inserido no HTML.")
        self.assertEqual(w.txt_html.toPlainText().count('<div class="diagram">'), 2)

    def test_diagram_uses_the_font_style_of_the_conversion(self):
        w = self.window
        self.load_book(self.pgn)
        w.conversion_result.diagram_style = "font:chessmerida.ttf"
        assets = len(w.conversion_result.diagram_assets)
        self.put_cursor_at_end_of_line(self.line_of("3. d4 Bg4?!"))
        w.gerar_diagrama_no_html()
        self.assertIn('<div class="diagram diagram--merida"><pre class="chess-merida-diagram"', w.txt_html.toPlainText())
        self.assertEqual(len(w.conversion_result.diagram_assets), assets)  # fonte: sem arquivo de imagem

    def test_diagram_needs_pgn_and_html(self):
        w = self.window
        w.gerar_diagrama_no_html()
        self.warning.assert_called_once()
        self.assertEqual(self.warning.call_args[0][1:], ("Gerar Diagrama", "Gere o livro antes de inserir um diagrama."))

    def test_diagram_outside_a_game_reports_the_error_and_changes_nothing(self):
        w = self.window
        self.load_book(self.pgn)
        w.txt_html.moveCursor(QTextCursor.MoveOperation.Start)
        before = w.txt_html.toPlainText()
        w.status_lbl.setText("antes")
        w.gerar_diagrama_no_html()
        self.assertEqual(self.warning.call_args[0][1:],
                         ("Gerar Diagrama", "Posicione o cursor dentro de uma partida no HTML."))
        self.assertEqual(w.txt_html.toPlainText(), before)
        self.assertEqual(w.status_lbl.text(), "antes")

    # A27 (corrigido no G1, 1.6): antes, inserir um diagrama logo depois de clicar na previa
    # SUBSTITUIA a linha selecionada. Agora o cursor vai para o fim da selecao.
    def test_diagram_after_preview_click_keeps_the_selected_line(self):
        w = self.window
        self.load_book(self.pgn)
        line = self.line_of("3. d4 Bg4?!")
        line_text = self.editor_lines()[line - 1]
        w.on_html_viewer_line_click(line)  # clique na previa
        self.assertEqual(w.txt_html.textCursor().selectedText(), line_text)
        w.gerar_diagrama_no_html()
        after = w.txt_html.toPlainText()
        self.assertIn(line_text + "\n\n<div class=\"diagram\">", after)


# ======================================================================= 6
class ValidationAndCacheTests(WindowCase):
    """Validar PGN e Limpar Cache."""

    def validate(self, pgn_text):
        self.window.txt_pgn.setPlainText(pgn_text)
        self.window.validar_pgn()

    # G3 (3.2, UI-RF-05): a validacao deixou de abrir caixa; a lista vai para o painel Problemas.
    def problem_rows(self):
        table = self.window.problems_table
        return [tuple(table.item(row, column).text() for column in range(3)) for row in range(table.rowCount())]

    def test_valid_pgn_is_reported_in_the_status(self):
        self.validate('[White "A"]\n[Black "B"]\n[Result "1-0"]\n\n1. e4 e5 1-0')
        self.warning.assert_not_called()
        self.information.assert_not_called()
        self.assertEqual(self.problem_rows(), [])
        self.assertEqual(self.window.status_lbl.text(), "Validação: nenhum problema encontrado.")

    def test_illegal_move_is_reported_as_error(self):
        self.validate('[White "A"]\n[Black "B"]\n[Result "*"]\n\n1. e4 e5 2. Bh6 *')
        self.information.assert_not_called()
        self.warning.assert_not_called()
        self.assertEqual(self.problem_rows(), [(
            "Erro", "Partida 1, linha 5",
            "illegal san: 'Bh6' in rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2",
        )])
        self.assertEqual(self.window.status_lbl.text(), "Validação: 1 erro, 0 avisos.")

    def test_missing_tags_are_reported_as_warnings(self):
        self.validate("1. e4 e5 *")
        self.assertEqual(self.problem_rows(), [
            ("Aviso", "Partida 1, linha 1", "Tag obrigatoria ou recomendada ausente: White."),
            ("Aviso", "Partida 1, linha 1", "Tag obrigatoria ou recomendada ausente: Black."),
        ])
        self.assertEqual(self.window.status_lbl.text(), "Validação: 0 erros, 2 avisos.")

    def test_empty_text_asks_for_a_pgn(self):
        for text in ("", "  \n "):
            self.warning.reset_mock()
            self.window.status_lbl.setText("antes")
            self.validate(text)
            self.assertEqual(self.warning.call_args[0][1:], ("Sem PGN", "Abra ou cole um PGN primeiro."))
            self.assertEqual(self.window.status_lbl.text(), "antes")

    def test_clear_cache_removes_only_cached_diagrams_of_the_session(self):
        w = self.window
        session = os.path.join(self.folder.name, "sessao")
        diagrams = os.path.join(session, "Diagrams")
        os.makedirs(diagrams)
        for name in ("diagram_0123456789ab.svg", "diagram_0123456789ab.png", "manual_diagram_1.svg", "notas.txt"):
            open(os.path.join(diagrams, name), "w").close()
        with mock.patch.object(w, "session_dir", session):
            w.limpar_cache_diagramas()
        self.assertEqual(sorted(os.listdir(diagrams)), ["manual_diagram_1.svg", "notas.txt"])
        self.assertEqual(self.information.call_args[0][1:],
                         ("Cache de Diagramas", f"2 arquivo(s) de cache removido(s) em:\n{diagrams}"))
        self.assertEqual(w.status_lbl.text(), "Cache de diagramas limpo: 2 arquivo(s).")
        shutil.rmtree(diagrams)
        with mock.patch.object(w, "session_dir", session):
            w.limpar_cache_diagramas()
        self.assertEqual(w.status_lbl.text(), "Cache de diagramas limpo: 0 arquivo(s).")


# ======================================================================= 7
class GameSelectionDialogTests(WindowCase):
    """Selecionar Partidas: filtros, marcacao, aceitar/cancelar."""

    def run_dialog(self, interact, accept=True, pgn_text=SELECTION_PGN):
        """Roda selecionar_partidas com QDialog.exec substituido por interact(ui)."""
        self.window.txt_pgn.setPlainText(pgn_text)
        seen = {}

        def fake_exec(dialog):
            player, eco, result = dialog.findChildren(QLineEdit)
            ui = {
                "dialog": dialog,
                "player": player,
                "eco": eco,
                "result": result,
                "table": dialog.findChild(QTableWidget),
                "buttons": {b.text(): b for b in dialog.findChildren(QPushButton)},
            }
            seen["initial"] = self.rows(ui["table"])
            seen["title"] = dialog.windowTitle()
            seen["placeholders"] = [player.placeholderText(), eco.placeholderText(), result.placeholderText()]
            interact(ui)
            dialog.deleteLater()
            return QDialog.DialogCode.Accepted if accept else QDialog.DialogCode.Rejected

        with mock.patch.object(pgn_qt_window.QDialog, "exec", fake_exec):
            self.window.selecionar_partidas()
        return seen

    @staticmethod
    def rows(table):
        """[(indice, marcada, brancas, pretas, eco, resultado, evento)] da tabela."""
        from PySide6.QtCore import Qt

        return [
            (int(table.item(r, 1).text()), table.item(r, 0).checkState() == Qt.CheckState.Checked)
            + tuple(table.item(r, c).text() for c in range(2, 7))
            for r in range(table.rowCount())
        ]

    @staticmethod
    def set_checked(table, game_index, checked):
        from PySide6.QtCore import Qt

        for r in range(table.rowCount()):
            if int(table.item(r, 1).text()) == game_index:
                table.item(r, 0).setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
                return
        raise AssertionError(f"partida {game_index} nao esta visivel")

    def test_dialog_lists_every_game_checked(self):
        seen = self.run_dialog(lambda ui: None, accept=False)
        self.assertEqual(seen["title"], "Selecionar Partidas")
        self.assertEqual(seen["placeholders"], ["Jogador", "ECO", "Resultado"])
        self.assertEqual(seen["initial"], [
            (1, True, "Ana", "Bia", "C20", "1-0", ""),
            (2, True, "Caio", "Ana", "D02", "0-1", ""),
            (3, True, "Eva", "Fabio", "C45", "1/2-1/2", ""),
            (4, True, "Gil", "Hugo", "A00", "1-0", ""),
        ])

    def test_player_filter_then_uncheck_keeps_hidden_games_selected(self):
        tables = {}

        def interact(ui):
            ui["player"].setText("ANA")
            tables["filtered"] = [row[0] for row in self.rows(ui["table"])]
            self.set_checked(ui["table"], 2, False)
            ui["player"].setText("")  # apply_filters sincroniza antes de repovoar
            tables["after"] = [(row[0], row[1]) for row in self.rows(ui["table"])]

        self.run_dialog(interact)
        self.assertEqual(tables["filtered"], [1, 2])
        self.assertEqual(tables["after"], [(1, True), (2, False), (3, True), (4, True)])
        self.assertEqual(self.window.selected_game_indexes, [1, 3, 4])
        self.assertEqual(self.window.status_lbl.text(), "Seleção: 3 de 4 partidas.")

    def test_eco_filter_and_clear_visible(self):
        visible = {}

        def interact(ui):
            ui["eco"].setText("c")
            visible["eco"] = [row[0] for row in self.rows(ui["table"])]
            ui["buttons"]["Desmarcar visíveis"].click()

        self.run_dialog(interact)
        self.assertEqual(visible["eco"], [1, 3])
        self.assertEqual(self.window.selected_game_indexes, [2, 4])
        self.assertEqual(self.window.status_lbl.text(), "Seleção: 2 de 4 partidas.")

    def test_result_filter_is_exact_and_check_visible_adds_back(self):
        visible = {}

        def interact(ui):
            ui["buttons"]["Desmarcar todas"].click()
            ui["result"].setText("1-0")
            visible["1-0"] = [row[0] for row in self.rows(ui["table"])]
            ui["buttons"]["Marcar visíveis"].click()
            ui["result"].setText("1/2")
            visible["1/2"] = [row[0] for row in self.rows(ui["table"])]

        self.run_dialog(interact)
        self.assertEqual(visible, {"1-0": [1, 4], "1/2": []})
        self.assertEqual(self.window.selected_game_indexes, [1, 4])

    def test_combined_filters_narrow_the_list(self):
        visible = {}

        def interact(ui):
            ui["player"].setText("ana")
            ui["eco"].setText("C2")
            ui["result"].setText("1-0")
            visible["rows"] = [row[0] for row in self.rows(ui["table"])]

        self.run_dialog(interact, accept=False)
        self.assertEqual(visible["rows"], [1])

    def test_selecting_all_games_means_full_conversion(self):
        self.window.selected_game_indexes = [2]

        def interact(ui):
            ui["buttons"]["Desmarcar todas"].click()
            ui["buttons"]["Marcar todas"].click()

        seen = self.run_dialog(interact)
        self.assertEqual([row[1] for row in seen["initial"]], [False, True, False, False])
        self.assertIsNone(self.window.selected_game_indexes)
        self.assertEqual(self.window.status_lbl.text(), "Seleção: todas as 4 partidas.")

    def test_selecting_no_game_gives_an_empty_list(self):
        self.run_dialog(lambda ui: ui["buttons"]["Desmarcar todas"].click())
        # caracterizacao: comportamento atual: nenhuma marcada vira [] (nao None); a conversao
        # depois avisa "Nenhuma partida foi selecionada para conversão.".
        self.assertEqual(self.window.selected_game_indexes, [])
        self.assertEqual(self.window.status_lbl.text(), "Seleção: 0 de 4 partidas.")

    def test_cancel_keeps_the_previous_selection(self):
        self.window.selected_game_indexes = [1, 3]
        self.window.status_lbl.setText("antes")
        self.run_dialog(lambda ui: ui["buttons"]["Desmarcar todas"].click(), accept=False)
        self.assertEqual(self.window.selected_game_indexes, [1, 3])
        self.assertEqual(self.window.status_lbl.text(), "antes")

    def test_dialog_needs_a_pgn_with_games(self):
        with mock.patch.object(pgn_qt_window.QDialog, "exec") as exec_:
            self.window.txt_pgn.setPlainText("")
            self.window.selecionar_partidas()
            self.window.txt_pgn.setPlainText("nada aqui")
            self.window.selecionar_partidas()
        exec_.assert_not_called()
        self.assertEqual([c[0][1:] for c in self.warning.call_args_list], [
            ("Sem PGN", "Abra ou cole um PGN primeiro."),
            ("Selecionar Partidas", "Nenhuma partida PGN foi encontrada."),
        ])


if __name__ == "__main__":
    unittest.main()
