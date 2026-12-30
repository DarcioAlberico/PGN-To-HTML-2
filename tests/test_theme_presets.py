# -*- coding: utf-8 -*-
"""Tema x estilo de comentarios (Interface Grafica 1.8, UI-RF-11, R4-01).

As 20 chaves antigas de STYLE_PRESETS viram um par (tema, comentarios) e
precisam gerar exatamente os mesmos arquivos CSS de antes; as 10
combinacoes que nao existiam passam a carregar tambem.
"""
import unittest

import css_vars
import html_export
import theme_presets


class ThemePresetTests(unittest.TestCase):
    def test_20_chaves_antigas_geram_os_mesmos_arquivos(self):
        self.assertEqual(len(html_export.STYLE_PRESETS), 20)
        for key, (_label, files) in html_export.STYLE_PRESETS.items():
            declared = () if not files else ((files,) if isinstance(files, str) else tuple(files))
            with self.subTest(key=key):
                self.assertEqual(theme_presets.preset_files(*theme_presets.split_preset(key)), declared)

    def test_ida_e_volta_entre_chave_e_par(self):
        for theme, _ in theme_presets.THEMES:
            for comments, _ in theme_presets.COMMENT_STYLES:
                key = theme_presets.join_preset(theme, comments)
                self.assertEqual(theme_presets.split_preset(key), (theme, comments))

    def test_chaves_antigas_mantem_o_nome(self):
        self.assertEqual(theme_presets.join_preset("magazine", "flat"), "magazine-flat-comments")
        self.assertEqual(theme_presets.join_preset("modern", "plain"), "modern-plain")
        self.assertEqual(theme_presets.join_preset("classic", "boxed"), "classic")

    def test_temas_e_tres_estilos(self):
        self.assertEqual(len(theme_presets.THEMES), 24)  # 10 temas, o Noturno (5.9), 6 de 2026-12-04 e 7 de editoras
        self.assertEqual([key for key, _ in theme_presets.COMMENT_STYLES], ["boxed", "flat", "plain"])

    def test_modelos_de_editora_somam_a_base_comum(self):
        publishers = [key for key, _ in theme_presets.THEMES if key.startswith(theme_presets.PUBLISHER_PREFIX)]
        self.assertEqual(len(publishers), 7)
        for key in publishers:
            with self.subTest(key=key):
                self.assertEqual(theme_presets.preset_files(key, "flat"),
                                 ("publisher.css", key + ".css", "comments-flat.css"))
                self.assertIn("--book-columns", css_vars.root_variables(html_export.build_css(preset=key)))
        self.assertEqual(theme_presets.preset_files("modern", "boxed"), ("modern.css",))

    def test_regra_de_pagina_nao_mistura_letra_e_caixas(self):
        # O epubcheck recusa (CSS-008) declaracao e @top-left na mesma regra @page.
        for key, _ in theme_presets.THEMES:
            for selector, body in css_vars._top_level_rules(html_export.build_css(preset=key)):
                if selector.startswith("@page") and "{" in body:
                    with self.subTest(key=key, selector=selector):
                        self.assertTrue(body.strip().startswith("@"), body)

    def test_nome_da_editora_vale_como_tema(self):
        for name, key in (("quality-chess", "publisher-quality"), ("Everyman", "publisher-everyman"),
                          ("solis", "publisher-solis"), ("new-in-chess", "publisher-nic")):
            with self.subTest(name=name):
                self.assertEqual(html_export.normalize_css_preset(name), key)

    def test_chave_desconhecida_e_erro(self):
        with self.assertRaises(ValueError):
            theme_presets.split_preset("inexistente")
        with self.assertRaises(ValueError):
            theme_presets.join_preset("classic", "sem-estilo")

    def test_as_30_combinacoes_carregam(self):
        for theme, _ in theme_presets.THEMES:
            for comments, _ in theme_presets.COMMENT_STYLES:
                key = theme_presets.join_preset(theme, comments)
                with self.subTest(key=key):
                    css = css_vars.resolve(html_export.load_css_preset(key))  # 5.8: comentarios em variaveis
                    self.assertIn("p.mainline", css)
                    if comments == "flat":
                        self.assertIn("padding: 0;", css)
                    if comments == "plain":
                        self.assertIn("background: transparent;", css)

    def test_combinacao_nova_e_a_soma_dos_dois_arquivos(self):
        css = css_vars.resolve(html_export.load_css_preset("classic-flat-comments"))
        self.assertIn("padding: 0;", css)
        self.assertEqual(theme_presets.preset_files("classic", "flat"), ("comments-flat.css",))


    def test_sufixo_sem_tema_conhecido_e_erro(self):
        for key in ("xyz-plain", "xyz-flat-comments", "-plain"):
            with self.subTest(key=key):
                self.assertFalse(theme_presets.is_preset(key))
                with self.assertRaises(ValueError):
                    theme_presets.split_preset(key)
        self.assertTrue(theme_presets.is_preset("tactics-plain"))


if __name__ == "__main__":
    unittest.main()
