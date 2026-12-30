# -*- coding: utf-8 -*-
"""6.1: guia de texto da janela (§8). Regras puras (ui_copy) e a varredura dos textos de verdade:
os da janela aberta (rotulos, botoes, menus, dicas, nomes acessiveis, itens de lista) e as
mensagens escritas no codigo da interface."""
import os
import sys
import unittest

import ui_copy

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class RegrasTests(unittest.TestCase):
    def rules(self, text):
        return [rule for rule, _part, _fix in ui_copy.problems(text)]

    def test_texto_certo_passa(self):
        for text in ("Gerar livro", "Abrir PGN…", "Prévia desatualizada: título mudou.", "1 aviso", "2 avisos",
                     "Exportar PDF", "Só exercícios", "Partidas e exercícios", "PGN", "Dados do livro",
                     "O arquivo está em uso. Feche-o e tente de novo.", "Esta capa"):
            self.assertEqual(ui_copy.problems(text), [], text)

    def test_sem_acento(self):
        self.assertEqual(ui_copy.problems("Previa nao atualizada"),
                         [("acento", "Previa", "prévia"), ("acento", "nao", "não")])
        self.assertEqual(self.rules("Conteudo e analise"), ["acento", "acento"])

    def test_glossario(self):
        self.assertEqual(ui_copy.problems("Preview pendente"), [("glossário", "Preview", "Prévia")])
        self.assertEqual(self.rules("Carregar CSS"), ["glossário"])
        self.assertEqual(self.rules("Limpar Cache"), ["glossário"])
        self.assertEqual(self.rules("Falha na tarefa."), ["glossário"])

    def test_plural_exclamacao_reticencias_caixa_alta(self):
        self.assertEqual(self.rules("2 aviso(s)"), ["plural"])
        self.assertEqual(self.rules("1 erro(es)"), ["plural"])
        self.assertEqual(self.rules("OK!"), ["exclamação", "caixa alta"])
        self.assertEqual(self.rules("Atualizando..."), ["reticências"])
        self.assertEqual(self.rules("SALVAR HTML"), ["caixa alta"])
        self.assertEqual(self.rules("PGN HTML"), [])  # siglas nao contam
        # Letra solta nao conta para a caixa alta: o "e" minusculo nao salva o resto.
        self.assertEqual(self.rules("ABRIR e FECHAR"), ["caixa alta"])


class PluralTests(unittest.TestCase):
    def test_milhar_com_ponto(self):
        from ui_messages import number, plural

        self.assertEqual(plural(1, "modelo", "modelos"), "1 modelo")
        self.assertEqual(plural(2170, "modelo", "modelos"), "2.170 modelos")
        self.assertEqual(number(1234567), "1.234.567")
        self.assertEqual(number(999), "999")


if __name__ == "__main__":
    unittest.main()


try:
    import pgn_qt_window
except ImportError:  # PySide6 ausente
    pgn_qt_window = None


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class JanelaTests(unittest.TestCase):
    """A varredura automatica do 6.1: todo texto da janela e das mensagens segue o guia."""

    @classmethod
    def setUpClass(cls):
        import conftest

        cls.app = conftest.shared_window()
        # O titulo que outro teste deixou na janela e texto do usuario, nao da interface.
        cls.app.book_title_edit.setText(pgn_qt_window.DEFAULT_BOOK_TITLE)
        sys.path.insert(0, os.path.join(REPO, "tools"))
        import ui_texts

        cls.ui_texts = ui_texts

    def bad(self, items):
        return [(item["onde"], item["texto"], ui_copy.problems(item["texto"]))
                for item in items if ui_copy.problems(item["texto"])]

    def test_textos_da_janela_seguem_o_guia(self):
        items = self.ui_texts.window_texts(self.app)
        self.assertGreater(len(items), 300)  # a janela inteira e os dois dialogos
        self.assertEqual(self.bad(items), [])

    def test_mensagens_do_codigo_seguem_o_guia(self):
        items = self.ui_texts.code_texts()
        self.assertGreater(len(items), 200)
        self.assertEqual(self.bad(items), [])

    def test_nada_do_qt_em_ingles(self):
        texts = {item["texto"] for item in self.ui_texts.window_texts(self.app)}
        for english in ("Close", "Float", "Scroll Left", "Scroll Right", "Closes the dock widget"):
            self.assertNotIn(english, texts)

    def test_caixas_do_qt_em_portugues(self):
        from PySide6.QtWidgets import QApplication, QMessageBox

        self.assertEqual(QApplication.translate("QPlatformTheme", "Cancel"), "Cancelar")
        box = QMessageBox()
        box.setDetailedText("x")
        labels = {button.text() for button in box.buttons()}
        self.assertTrue(any("detalhes" in label.lower() for label in labels), labels)


@unittest.skipIf(pgn_qt_window is None, "PySide6 indisponivel")
class BotoesDosPaineisTests(unittest.TestCase):
    def test_fechar_e_soltar_em_linguagem_clara(self):
        import conftest
        from PySide6.QtWidgets import QAbstractButton

        app = conftest.shared_window()
        app.set_color_mode("dark", save=False)  # a troca de estilo faz o Qt refazer os botoes
        self.addCleanup(app.set_color_mode, "system", False)
        for dock in (app.book_panel, app.problems_dock):
            close = dock.findChild(QAbstractButton, "qt_dockwidget_closebutton")
            self.assertEqual(close.accessibleName(), "Fechar o painel")
            self.assertNotIn("widget", close.accessibleDescription() + close.toolTip())
            floating = dock.findChild(QAbstractButton, "qt_dockwidget_floatbutton")
            self.assertEqual(floating.accessibleName(), "Soltar o painel")
