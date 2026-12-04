# -*- coding: utf-8 -*-
"""Tabela unica de acoes da janela (Interface Grafica 1.10, UI-RF-03, R3-12).

Puro: a janela cria os QAction a partir dela; F1 mostra a mesma tabela.
"""
import unittest
from collections import Counter

import ui_actions


class ActionTableTests(unittest.TestCase):
    def test_ids_unicos(self):
        ids = [action.id for action in ui_actions.ACTIONS]
        self.assertEqual(len(ids), len(set(ids)))

    def test_menus_conhecidos_e_na_ordem(self):
        self.assertEqual([menu for menu, _ in ui_actions.MENUS],
                         ["file", "edit", "view", "book", "tools", "help"])
        menus = {menu for menu, _ in ui_actions.MENUS}
        for action in ui_actions.ACTIONS:
            self.assertIn(action.menu, menus, action.id)

    def test_sem_atalho_repetido_no_mesmo_contexto(self):
        # Duas QAction com o mesmo atalho no mesmo contexto: o Qt nao dispara nenhuma.
        self.assertEqual(ui_actions.shortcut_conflicts(ui_actions.ACTIONS), [])

    def test_conflito_e_detectado(self):
        a = ui_actions.Action("a", "&A", "file", shortcuts=("Ctrl+K",))
        b = ui_actions.Action("b", "&B", "file", shortcuts=("ctrl+k",))
        c = ui_actions.Action("c", "&C", "file", shortcuts=("Ctrl+K",), context="html")
        self.assertEqual(ui_actions.shortcut_conflicts([a, b, c]), [("window", "CTRL+K", ("a", "b"))])

    def test_toda_acao_tem_mnemonico_unico_no_menu(self):
        for menu, _title in ui_actions.MENUS:
            letters = [ui_actions.mnemonic(action.text) for action in ui_actions.ACTIONS if action.menu == menu]
            with self.subTest(menu=menu):
                self.assertNotIn(None, letters)
                self.assertEqual([k for k, n in Counter(letters).items() if n > 1], [])

    def test_titulos_de_menu_com_mnemonico_unico(self):
        letters = [ui_actions.mnemonic(title) for _menu, title in ui_actions.MENUS]
        self.assertNotIn(None, letters)
        self.assertEqual(len(letters), len(set(letters)))

    def test_atalhos_da_spec(self):
        expected = {
            "open_pgn": "Ctrl+O", "save_pgn": "Ctrl+S", "save_pgn_as": "Ctrl+Shift+S",
            "export_html": "Ctrl+Shift+H", "export_pdf": "Ctrl+Shift+P", "open_browser": "Ctrl+Shift+B",
            "quit": "Ctrl+Q", "generate": "F5", "cancel": "Esc", "validate": "F7",
            "insert_diagram": "Ctrl+D", "focus_book": "Ctrl+1", "focus_source": "Ctrl+2",
            "focus_preview": "Ctrl+3", "shortcuts_help": "F1", "next_region": "F6", "prev_region": "Shift+F6",
        }
        for action_id, shortcut in expected.items():
            self.assertEqual(ui_actions.by_id(action_id).shortcuts[0], shortcut, action_id)
        self.assertIn("Ctrl+Return", ui_actions.by_id("generate").shortcuts)

    def test_sem_atalhos_de_edicao_de_texto(self):
        reserved = {"CTRL+C", "CTRL+V", "CTRL+X", "CTRL+Z", "CTRL+Y", "CTRL+A", "CTRL+SHIFT+V", "TAB"}
        for action in ui_actions.ACTIONS:
            for shortcut in action.shortcuts:
                self.assertNotIn(ui_actions.normalize_shortcut(shortcut), reserved, action.id)

    def test_dica_traz_o_atalho(self):
        self.assertEqual(ui_actions.tooltip(ui_actions.by_id("generate")), "Gerar o livro a partir do PGN (F5)")
        self.assertEqual(ui_actions.tooltip(ui_actions.Action("x", "&Xis", "file")), "Xis")

    def test_texto_sem_mnemonico_nem_reticencias(self):
        self.assertEqual(ui_actions.plain_text("Abrir &PGN…"), "Abrir PGN")
        self.assertEqual(ui_actions.plain_text("&Gerar livro"), "Gerar livro")
        self.assertEqual(ui_actions.plain_text("Rock && roll"), "Rock & roll")

    def test_lista_de_atalhos_para_o_f1(self):
        rows = ui_actions.shortcut_rows()
        self.assertIn(("Livro", "Gerar livro", "F5, Ctrl+Return"), rows)
        self.assertTrue(all(row[2] for row in rows))

    def test_ocupado_desabilita_so_o_que_depende_de_estar_livre(self):
        self.assertTrue(ui_actions.by_id("export_pdf").idle_only)
        self.assertFalse(ui_actions.by_id("cancel").idle_only)
        self.assertFalse(ui_actions.by_id("generate").idle_only)  # vira Cancelar, nao some

    def test_by_id_desconhecido(self):
        with self.assertRaises(KeyError):
            ui_actions.by_id("nao-existe")



class MnemonicTests(unittest.TestCase):
    def test_casos_de_borda(self):
        self.assertEqual(ui_actions.mnemonic("&Abrir"), "a")
        self.assertEqual(ui_actions.mnemonic("Abrir &PGN"), "p")
        self.assertIsNone(ui_actions.mnemonic("Fim&"))
        self.assertIsNone(ui_actions.mnemonic("Rock && roll"))
        self.assertEqual(ui_actions.mnemonic("Rock && &roll"), "r")
        self.assertEqual(ui_actions.mnemonic("A&&&B"), "b")
        self.assertEqual(ui_actions.mnemonic("&&&x"), "x")
        self.assertIsNone(ui_actions.mnemonic(""))
        self.assertEqual(ui_actions.mnemonic("a&b"), "b")



class StaleReasonsTests(unittest.TestCase):
    """2.3 (UI-RF-12, R1-03): o que mudou desde a ultima geracao, em portugues."""

    BASE = {"pgn": "1. e4 *", "book_title": "Livro", "book_author": "", "book_footer": "",
            "diagram_style": "classic", "content": "book", "inline_comment_max": 120,
            "engine": (False, "", 12), "games": None}

    def test_nada_mudou(self):
        self.assertEqual(ui_actions.stale_reasons(dict(self.BASE), dict(self.BASE)), [])

    def test_sem_geracao_nao_ha_o_que_desatualizar(self):
        self.assertEqual(ui_actions.stale_reasons(dict(self.BASE), None), [])

    def test_lista_o_que_mudou_na_ordem_da_tabela(self):
        current = dict(self.BASE, diagram_style="font:chesscuernavaca.ttf", book_title="Outro", pgn="1. d4 *")
        self.assertEqual(ui_actions.stale_reasons(current, self.BASE), ["PGN", "título", "diagramas"])

    def test_frase(self):
        self.assertEqual(ui_actions.stale_sentence(["título"]), "Prévia desatualizada: título mudou.")
        self.assertEqual(ui_actions.stale_sentence(["título", "diagramas"]),
                         "Prévia desatualizada: título e diagramas mudaram.")
        self.assertEqual(ui_actions.stale_sentence(["PGN", "título", "diagramas"]),
                         "Prévia desatualizada: PGN, título e diagramas mudaram.")
        self.assertEqual(ui_actions.stale_sentence([]), "")


if __name__ == "__main__":
    unittest.main()
