# -*- coding: utf-8 -*-
"""Preferencias da janela, versao 2 (Interface Grafica 1.9, UI-RF-07, R3-11).

Puro: sem Qt e sem disco. A janela le o JSON, passa por load() e grava dump().
"""
import unittest

import settings_schema as schema


class LoadTests(unittest.TestCase):
    def test_vazio_ou_lixo_da_os_padroes(self):
        for raw in (None, {}, [], "texto", 3):
            with self.subTest(raw=raw):
                self.assertEqual(schema.load(raw), schema.defaults())

    def test_versao_1_e_lida_sem_perda(self):
        v1 = {
            "engine_enabled": True, "engine_path": "C:/sf.exe", "engine_depth": 18,
            "last_dir": "C:/pgn", "book_title": "Meu livro", "book_author": "Ana",
            "book_footer": "fim", "inline_comment_max": 80,
            "book_subtitle": "sub", "book_publisher": "ed", "cover": {"template_id": "x"},
        }
        settings = schema.load(v1)
        for key, value in v1.items():
            self.assertEqual(settings[key], value, key)
        self.assertEqual(settings["version"], 2)
        self.assertEqual(settings["theme"], "classic")

    def test_valor_invalido_volta_ao_padrao_sem_derrubar(self):
        settings = schema.load({
            "engine_depth": 99, "inline_comment_max": -1, "theme": "nao-existe",
            "comments": "x", "content": "tudo", "preview_zoom": 9, "engine_enabled": "sim",
            "recent_files": "C:/a.pgn", "book_title": 7, "cover": "capa",
        })
        defaults = schema.defaults()
        for key in ("engine_depth", "inline_comment_max", "theme", "comments", "content",
                    "preview_zoom", "engine_enabled", "recent_files", "book_title", "cover"):
            self.assertEqual(settings[key], defaults[key], key)

    def test_chave_desconhecida_e_ignorada(self):
        self.assertNotIn("qualquer", schema.load({"qualquer": 1}))

    def test_tema_antigo_combinado_vira_par(self):
        settings = schema.load({"theme": "magazine-flat-comments"})
        self.assertEqual((settings["theme"], settings["comments"]), ("magazine", "flat"))

    def test_recentes_sem_repeticao_e_no_maximo_8(self):
        paths = [f"C:/p{i}.pgn" for i in range(12)] + ["C:/p0.pgn", 5]
        recent = schema.load({"recent_files": paths})["recent_files"]
        self.assertEqual(recent, [f"C:/p{i}.pgn" for i in range(8)])


class DumpTests(unittest.TestCase):
    def test_ida_e_volta(self):
        settings = schema.load({"book_title": "X", "theme": "modern", "comments": "plain",
                                "window_geometry": schema.encode_bytes(b"\x01\x02\xff")})
        self.assertEqual(schema.load(schema.dump(settings)), settings)

    def test_dump_tem_versao_e_so_chaves_conhecidas(self):
        data = schema.dump({**schema.defaults(), "intrusa": 1})
        self.assertEqual(data["version"], 2)
        self.assertNotIn("intrusa", data)


class HelperTests(unittest.TestCase):
    def test_bytes_em_base64(self):
        self.assertEqual(schema.decode_bytes(schema.encode_bytes(b"abc\x00")), b"abc\x00")
        self.assertEqual(schema.decode_bytes("%%% nao e base64"), b"")
        self.assertEqual(schema.decode_bytes(""), b"")

    def test_add_recent_poe_na_frente(self):
        recent = schema.add_recent(["C:/a.pgn", "C:/b.pgn"], "C:/b.pgn")
        self.assertEqual(recent, ["C:/b.pgn", "C:/a.pgn"])
        self.assertEqual(len(schema.add_recent([f"C:/{i}" for i in range(8)], "C:/novo")), 8)

    def test_existing_recent_descarta_os_que_sumiram(self):
        recent = schema.existing_recent(["C:/a.pgn", "C:/b.pgn"], exists=lambda p: p.endswith("b.pgn"))
        self.assertEqual(recent, ["C:/b.pgn"])


class DriftTests(unittest.TestCase):
    def test_limite_do_comentario_igual_ao_do_renderizador(self):
        import game_html
        self.assertEqual(schema.INLINE_COMMENT_DEFAULT, game_html.INLINE_COMMENT_MAX)



class LimitesTests(unittest.TestCase):
    """Mutacao: limites dos validadores e entradas invalidas."""

    def test_limites_inclusivos(self):
        self.assertEqual(schema.load({"engine_depth": 1})["engine_depth"], 1)
        self.assertEqual(schema.load({"engine_depth": 30})["engine_depth"], 30)
        self.assertEqual(schema.load({"engine_depth": 0})["engine_depth"], 12)
        self.assertEqual(schema.load({"engine_depth": 31})["engine_depth"], 12)
        self.assertEqual(schema.load({"inline_comment_max": 0})["inline_comment_max"], 0)
        self.assertEqual(schema.load({"inline_comment_max": 1000})["inline_comment_max"], 1000)
        self.assertEqual(schema.load({"engine_depth": True})["engine_depth"], 12)

    def test_recentes_descartam_vazio_e_nao_texto(self):
        self.assertEqual(schema.load({"recent_files": ["", 5, None, "C:/a.pgn"]})["recent_files"], ["C:/a.pgn"])

    def test_dump_sem_valores_usa_os_padroes(self):
        data = schema.dump({})
        defaults = schema.defaults()
        self.assertEqual({k: v for k, v in data.items()}, defaults)

    def test_base64_invalido_nao_e_aceito_pela_metade(self):
        self.assertEqual(schema.decode_bytes("YWJj!!"), b"")



class SecoesTests(unittest.TestCase):
    def test_secoes_recolhidas(self):
        self.assertEqual(schema.load({"closed_sections": ["Aparência", 3, "Aparência"]})["closed_sections"],
                         ["Aparência"])
        self.assertEqual(schema.load({"closed_sections": "Aparência"})["closed_sections"], [])


if __name__ == "__main__":
    unittest.main()
