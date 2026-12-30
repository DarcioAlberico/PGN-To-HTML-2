# -*- coding: utf-8 -*-
"""Criador e editor de capas: catalogo, SVG, campos obrigatorios, exportacoes, CLI e editor."""
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import replace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import cli
import cover
import cover_history
import cover_textures
import html_export
from models import BookCover, BookInfo

try:
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])  # widgets no mesmo processo (test_qt_app)
    import cover_dialog
    import cover_raster
except ImportError:  # PySide6 ausente
    cover_raster = cover_dialog = None

SVG_NS = "{http://www.w3.org/2000/svg}"
TEXT = cover.CoverText("Finais <práticos> & cia", "Ana Souza", "200 posições", "Editora Xeque")
PGN = '[Event "Ok"]\n[White "Ana"]\n[Black "Bia"]\n\n1. e4 e5 *\n'


def make_image(path, size=(800, 600)):
    from PIL import Image

    Image.new("RGB", size, (40, 90, 160)).save(path)
    return path


class CatalogTests(unittest.TestCase):
    def test_hundreds_of_templates_with_unique_ids(self):
        templates = cover.list_templates()
        self.assertGreaterEqual(len(templates), 2000)
        self.assertEqual(len({t.id for t in templates}), len(templates))
        self.assertEqual(len(templates), len(cover.LAYOUTS) * len(cover.PALETTES) * len(cover.TYPEPAIRS))

    def test_catalog_size_and_the_styles_of_2026_12_04(self):
        self.assertEqual(len(cover.list_templates()), 15000)  # 75 estilos x 20 paletas x 10 tipografias
        ids = {layout.id for layout in cover.LAYOUTS}
        self.assertLessEqual({"relogio", "brancas-pretas", "rei-tombado", "passeio-cavalo", "mosaico", "promocao",
                              "art-deco", "perspectiva"}, ids)
        self.assertTrue(cover.get_template("classico.marfim.classica"))  # ids antigos continuam valendo

    def test_every_style_belongs_to_a_group(self):
        groups = {key for key, _name in cover.CATEGORIES}
        self.assertEqual({layout.category for layout in cover.LAYOUTS}, groups)  # nenhum grupo vazio
        for layout in cover.LAYOUTS:
            with self.subTest(layout=layout.id):
                self.assertEqual(layout.category == "imagem", layout.uses_image)

    def test_knight_tour_on_the_cover_is_made_of_knight_moves(self):
        tour = cover.KNIGHT_TOUR
        self.assertEqual(len(set(tour)), len(tour))  # sem repetir casa
        for (c1, r1), (c2, r2) in zip(tour, tour[1:], strict=False):
            with self.subTest(de=(c1, r1), para=(c2, r2)):
                self.assertEqual(sorted((abs(c1 - c2), abs(r1 - r2))), [1, 2])

    def test_first_page_of_the_gallery_shows_every_layout(self):
        first = cover.list_templates()[: len(cover.LAYOUTS)]
        self.assertEqual({t.layout.id for t in first}, {layout.id for layout in cover.LAYOUTS})
        self.assertGreater(len({t.palette.id for t in first}), 10)

    def test_templates_with_image_are_offered(self):
        self.assertGreaterEqual(sum(t.layout.uses_image for t in cover.list_templates()), 100)

    def test_every_palette_has_readable_text(self):
        for palette in cover.PALETTES:
            with self.subTest(palette=palette.id):
                self.assertGreaterEqual(cover.contrast(palette.fg, palette.bg), 4.5)
                self.assertGreaterEqual(cover.contrast(palette.on_accent, palette.accent), 4.5)
                self.assertGreaterEqual(cover.contrast(palette.muted, palette.bg), 4.5)

    def test_diagram_pieces_show_on_both_square_colours(self):
        # Pecas classicas: brancas contornadas e pretas cheias. Casa escura de tom medio, casa clara clara.
        for palette in cover.PALETTES:
            light, dark = cover.diagram_squares(palette)
            with self.subTest(palette=palette.id):
                self.assertGreaterEqual(cover.contrast(light, "#000000"), 7)
                self.assertGreaterEqual(min(cover.contrast(dark, "#000000"), cover.contrast(dark, "#FFFFFF")), 2.5)
                self.assertGreaterEqual(cover.contrast(light, dark), 2)

    def test_diagram_shows_the_whole_position(self):
        template_id = next(t.id for t in cover.list_templates() if t.layout.id == "diagrama")
        svg = cover.render_cover_svg(cover.CoverSettings(template_id=template_id), TEXT)
        pieces = len(__import__("chess").Board(cover.DIAGRAM_FEN).piece_map())
        publisher_mark = 1  # o cavalinho ao lado da editora tambem e uma peca desenhada
        self.assertEqual(svg.count("scale("), pieces + publisher_mark)

    def test_every_diagram_style_shows_the_position_of_the_user(self):
        fen = "8/8/4k3/8/4P3/4K3/8/8"
        layouts = [layout for layout in cover.LAYOUTS if layout.uses_position]
        self.assertGreaterEqual(len(layouts), 3)
        for layout in layouts:
            with self.subTest(layout=layout.id):
                settings = cover.CoverSettings(template_id=f"{layout.id}.marfim.classica")
                sample = cover.render_cover_svg(settings, TEXT)
                mine = cover.render_cover_svg(cover.CoverSettings(template_id=settings.template_id, position=fen), TEXT)
                self.assertEqual(sample.count("scale(") - mine.count("scale("),
                                 len(cover.read_position(cover.DIAGRAM_FEN).piece_map()) - 3)

    def test_position_reading(self):
        self.assertEqual(len(cover.read_position(cover.DIAGRAM_FEN).piece_map()), 31)
        self.assertEqual(len(cover.read_position("  8/8/4k3/8/4P3/4K3/8/8  ").piece_map()), 3)
        for text in ("", None, "nada", "8/8/8", "8/8/8/8/8/8/8/8", "9/8/8/8/8/8/8/8"):
            with self.subTest(text=text):
                self.assertIsNone(cover.read_position(text))

    def test_saved_texture_and_position_are_checked(self):
        read = cover.CoverSettings.from_dict
        good = read({"texture": "pontos", "position": cover.DIAGRAM_FEN})
        self.assertEqual((good.texture, good.position), ("pontos", cover.DIAGRAM_FEN))
        bad = read({"texture": "veludo", "position": "lixo"})
        self.assertEqual((bad.texture, bad.position), ("", ""))

    def test_textures_keep_the_text_readable(self):
        for palette in cover.PALETTES:
            for fill, texts in ((palette.bg, (palette.fg, palette.muted)), (palette.accent, (palette.on_accent,))):
                color = cover_textures.texture_color(fill, texts)
                with self.subTest(palette=palette.id, fundo=fill):
                    self.assertNotEqual(color.upper(), fill.upper())  # aparece
                    for text in texts:
                        self.assertGreaterEqual(cover.contrast(text, color), 4.5)

    def test_board_letters_are_readable_on_their_column(self):
        # Achado da auditoria do FigCraft (color.contrast): letras a-h a 2,3:1 no layout "colunas".
        for palette in cover.PALETTES:
            template_id = f"colunas.{palette.id}.classica"
            root = ET.fromstring(cover.render_cover_svg(cover.CoverSettings(template_id=template_id), TEXT))
            letters = [n for n in root.iter(SVG_NS + "text") if (n.text or "") in "abcdefgh" and n.text]
            self.assertEqual(len(letters), 8)
            for index, node in enumerate(letters):
                column = palette.dark if index % 2 else palette.light
                with self.subTest(palette=palette.id, letter=node.text):
                    self.assertGreaterEqual(cover.contrast(node.get("fill"), column), 3.0)

    def test_custom_accent_keeps_the_text_on_it_readable(self):
        template = cover.list_templates()[0]
        for accent in ("#FFFF00", "#000080", "#808080"):
            palette = cover.resolve_palette(template, cover.CoverSettings(template_id=template.id, accent=accent))
            self.assertGreaterEqual(cover.contrast(palette.on_accent, palette.accent), 4.5)


class HistoryTests(unittest.TestCase):
    def history(self):
        return cover_history.History(cover.CoverSettings())

    def test_same_field_in_a_row_is_one_step(self):
        history = self.history()
        for index, scale in enumerate((1.1, 1.2, 1.3)):
            history.push(cover.CoverSettings(title_scale=scale), now=index * 0.3)
        self.assertEqual(history.undo().title_scale, 1.0)
        self.assertEqual(history.redo().title_scale, 1.3)
        history.push(cover.CoverSettings(title_scale=1.4), now=0.9)  # depois de refazer: passo novo
        self.assertEqual(history.undo().title_scale, 1.3)

    def test_slow_or_different_changes_are_separate_steps(self):
        history = self.history()
        history.push(cover.CoverSettings(title_scale=1.1), now=0)
        history.push(cover.CoverSettings(title_scale=1.2), now=1.0)
        history.push(cover.CoverSettings(title_scale=1.2, align="left"), now=1.1)
        self.assertEqual(history.undo().align, "")
        self.assertEqual(history.undo().title_scale, 1.1)

    def test_new_change_drops_what_could_be_redone(self):
        history = self.history()
        history.push(cover.CoverSettings(align="left"), now=0)
        history.undo()
        history.push(cover.CoverSettings(), now=1)  # igual ao atual: nao conta
        self.assertTrue(history.can_redo)
        history.push(cover.CoverSettings(align="right"), now=2)
        self.assertFalse(history.can_redo)
        self.assertIsNone(history.redo())
        self.assertEqual(history.undo().align, "")
        self.assertIsNone(history.undo())

    def test_old_steps_are_forgotten_past_the_limit(self):
        history = self.history()
        for index in range(cover_history.STEP_LIMIT + 20):
            history.push(cover.CoverSettings(pages=float(index + 1)), now=index * 10)
        steps = 0
        while history.undo():
            steps += 1
        self.assertEqual(steps, cover_history.STEP_LIMIT - 1)


class RequiredFieldsTests(unittest.TestCase):
    def test_title_and_author_are_required(self):
        self.assertEqual(cover.cover_errors("", ""), {"title": cover.TITLE_REQUIRED, "author": cover.AUTHOR_REQUIRED})
        self.assertEqual(set(cover.cover_errors("Livro", "   ")), {"author"})
        self.assertEqual(set(cover.cover_errors("  ", "Ana")), {"title"})

    def test_publisher_and_subtitle_are_optional(self):
        self.assertEqual(cover.cover_errors("Livro", "Ana"), {})

    @unittest.skipIf(cover_raster is None, "PySide6 indisponivel")
    def test_book_cover_is_refused_without_author(self):
        with self.assertRaisesRegex(ValueError, "autor"):
            cover_raster.build_book_cover(cover.CoverSettings(), BookInfo(title="Livro", author=""))


class SvgTests(unittest.TestCase):
    def render(self, template_id, text=TEXT, **settings):
        svg = cover.render_cover_svg(cover.CoverSettings(template_id=template_id, **settings), text)
        return svg, ET.fromstring(svg)

    def test_every_layout_draws_valid_svg_with_title_and_author(self):
        for layout in cover.LAYOUTS:
            template = next(t for t in cover.list_templates() if t.layout.id == layout.id)
            with self.subTest(layout=layout.id):
                svg, root = self.render(template.id)
                texts = " ".join("".join(node.itertext()) for node in root.iter(SVG_NS + "text")).lower()
                self.assertIn("finais", texts)
                self.assertIn("ana souza", texts)
                self.assertIn("editora xeque", texts)
                self.assertEqual(root.get("role"), "img")
                self.assertIn("Ana Souza", root.get("aria-label"))

    def test_cover_has_the_a4_proportion(self):
        self.assertAlmostEqual(cover.HEIGHT / cover.WIDTH, 297 / 210, places=3)

    def test_long_texts_stay_inside_the_sheet_in_every_layout(self):
        # Com a altura do A4 (menor que a de 2:3), nada pode escorregar para fora da folha.
        text = cover.CoverText("Manual completo de finais de torre, peão e rei para torneios",
                               "Maria Aparecida dos Santos Figueiredo",
                               "Mais de duzentas posições comentadas com exercícios resolvidos",
                               "Editora Xeque-Mate Livros")
        for layout in cover.LAYOUTS:
            for typepair in cover.TYPEPAIRS:  # a tipografia muda a largura e o numero de linhas
                _svg, root = self.render(f"{layout.id}.marfim.{typepair.id}", text=text)
                for node in root.iter(SVG_NS + "text"):
                    with self.subTest(layout=layout.id, tipografia=typepair.id, text=node.text):
                        self.assertLess(float(node.get("y")), cover.HEIGHT - 10)

    def test_every_texture_is_drawn_inside_the_sheet(self):
        plain, _root = self.render("classico.marfim.classica")
        seen = set()
        for texture in cover_textures.TEXTURES:
            with self.subTest(texture=texture):
                svg, _root = self.render("classico.marfim.classica", texture=texture)
                self.assertNotEqual(svg, plain)
                self.assertLess(len(svg) - len(plain), 80_000)  # um caminho so, leve
                seen.add(svg)
        self.assertEqual(len(seen), len(cover_textures.TEXTURES))
        self.assertEqual(self.render("classico.marfim.classica", texture="veludo")[0], plain)

    @unittest.skipIf(cover_raster is None, "PySide6 indisponivel")
    def test_nothing_crosses_the_left_edge(self):
        # Na capa completa a frente encosta na lombada: o que passasse da borda cairia sobre ela.
        for layout in cover.LAYOUTS:
            svg, _root = self.render(f"{layout.id}.noite.classica")
            page = f'viewBox="0 0 {cover.WIDTH} {cover.HEIGHT}"'
            self.assertIn(page, svg)
            image = cover_raster.svg_to_image(svg.replace(page, f'viewBox="-122 0 120 {cover.HEIGHT}"'), 24)
            colors = {image.pixel(x, y) for x in range(image.width()) for y in range(0, image.height(), 2)}
            with self.subTest(layout=layout.id):
                self.assertEqual(colors, {0xFFFFFFFF})

    def test_text_is_escaped(self):
        svg, _root = self.render(cover.default_template_id())
        self.assertNotIn("<práticos>", svg)
        self.assertIn("&lt;práticos&gt; &amp; cia", svg)

    def test_long_title_is_wrapped_within_the_line_limit(self):
        size, lines = cover.fit_text("Uma coleção muito longa de finais de torre e peão " * 3, 1000, 150, 0.56, 4)
        self.assertLessEqual(len(lines), 4)
        self.assertTrue(all(len(line) * size * 0.56 <= 1000 + size for line in lines))

    def test_gallery_filters_combine(self):
        templates = cover.list_templates()
        first = templates[0]
        self.assertEqual(cover.filter_templates(templates), list(templates))  # sem filtro, todos, na ordem
        only = cover.filter_templates(templates, layout_id=first.layout.id, palette_id=first.palette.id,
                                      type_id=first.typepair.id)
        self.assertIn(first, only)
        self.assertTrue(all(t.layout.id == first.layout.id and t.palette.id == first.palette.id
                            and t.typepair.id == first.typepair.id for t in only))
        with_image = cover.filter_templates(templates, image_only=True)
        self.assertTrue(with_image and all(t.layout.uses_image for t in with_image))
        self.assertLess(len(with_image), len(templates))
        word = first.name.split()[0]
        found = cover.filter_templates(templates, query=word.upper())
        self.assertTrue(found and all(cover.template_matches(t, word) for t in found))
        self.assertEqual(cover.filter_templates(templates, query="zzzz-nada"), [])

    def test_text_that_never_fits_is_cut_with_an_ellipsis(self):
        # Medida: 10 px por caractere, sem depender do tamanho. Largura 100: cabem 10.
        measure = lambda line, size: len(line) * 10  # noqa: E731
        size, lines = cover.fit_text("Abcdefghijklmnop Qrstuvwxyzabcdef", 100, 60, 0.56, 1, min_size=28,
                                     measure=measure)
        self.assertEqual(size, 28)  # desceu ate o minimo
        self.assertEqual(lines, ["Abcdefghi…"])  # 9 letras + reticencias = 10 caracteres
        self.assertLessEqual(measure(lines[0], size), 100)

    def test_ellipsis_keeps_at_least_one_letter(self):
        measure = lambda line, size: len(line) * 60  # noqa: E731  (nem uma letra cabe em 50)
        self.assertEqual(cover._truncated(["Abc"], 1, 50, 28, measure), ["A…"])

    def test_only_the_last_line_is_cut(self):
        measure = lambda line, size: len(line) * 10  # noqa: E731
        self.assertEqual(cover._truncated(["curta", "longa demais aqui"], 2, 100, 28, measure),
                         ["curta", "longa dem…"])

    def test_lines_that_fit_at_the_minimum_are_not_cut(self):
        measure = lambda line, size: len(line) * 10  # noqa: E731
        self.assertEqual(cover._truncated(["curta", "outra"], 2, 100, 28, measure), ["curta", "outra"])
        self.assertEqual(cover._truncated([], 2, 100, 28, measure), [])
        # Mais linhas do que cabem: ficam as primeiras, e as reticencias dizem que falta texto.
        size, lines = cover.fit_text("aaaa bbbb cccc dddd", 40, 60, 0.56, 2, min_size=28, measure=measure)
        self.assertEqual((size, lines), (28, ["aaaa", "bbb…"]))

    def test_user_image_is_embedded_cropped_to_the_box(self):
        import base64

        from PIL import Image

        with tempfile.TemporaryDirectory() as folder:
            image = make_image(os.path.join(folder, "foto.png"))
            template = next(t for t in cover.list_templates() if t.layout.id == "foto-cheia")
            svg, root = self.render(template.id, image_path=image)
        uri = next(node for node in root.iter(SVG_NS + "image")).get("{http://www.w3.org/1999/xlink}href")
        self.assertTrue(uri.startswith("data:image/jpeg;base64,"))
        embedded = Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1])))
        self.assertEqual(embedded.size, (cover.WIDTH, cover.HEIGHT))

    def test_focus_point_chooses_the_part_of_the_photo_that_stays(self):
        import base64

        from PIL import Image

        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "metades.png")
            photo = Image.new("RGB", (1600, 600), (220, 30, 30))
            photo.paste((30, 30, 220), (800, 0, 1600, 600))  # esquerda vermelha, direita azul
            photo.save(path)
            template = next(t for t in cover.list_templates() if t.layout.id == "foto-cheia")
            colors = {}
            for focus_x in (0.0, 0.5, 1.0):
                _svg, root = self.render(template.id, image_path=path, focus_x=focus_x)
                uri = next(node for node in root.iter(SVG_NS + "image")).get("{http://www.w3.org/1999/xlink}href")
                embedded = Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))).convert("RGB")
                colors[focus_x] = embedded.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
        self.assertGreater(colors[0.0][0], 200)  # so a metade vermelha
        self.assertGreater(colors[1.0][2], 200)  # so a metade azul
        self.assertTrue(abs(colors[0.5][0] - colors[0.5][2]) < 40)  # centro: metade de cada

    def test_focus_point_is_read_back_clamped(self):
        settings = cover.CoverSettings.from_dict({"focus_x": 1.7, "focus_y": "x"})
        self.assertEqual((settings.focus_x, settings.focus_y), (1.0, 0.5))

    def test_missing_image_falls_back_to_the_sample_background(self):
        template = next(t for t in cover.list_templates() if t.layout.id == "foto-cheia")
        _svg, root = self.render(template.id, image_path="nao-existe.png")
        self.assertEqual(list(root.iter(SVG_NS + "image")), [])

    def test_text_over_own_cover_image_can_be_turned_off(self):
        template = next(t for t in cover.list_templates() if t.layout.id == "capa-propria")
        _svg, root = self.render(template.id, show_text=False)
        self.assertEqual(list(root.iter(SVG_NS + "text")), [])

    def test_check_image_rejects_files_that_are_not_images(self):
        with tempfile.TemporaryDirectory() as folder:
            fake = os.path.join(folder, "capa.png")
            with open(fake, "w", encoding="utf-8") as file_obj:
                file_obj.write("isto nao e imagem")
            self.assertIn("Não foi possível", cover.check_image(fake))
            self.assertEqual(cover.check_image(make_image(os.path.join(folder, "ok.png"))), "")
        self.assertIn("não encontrado", cover.check_image("nao-existe.png"))


class SettingsTests(unittest.TestCase):
    def test_round_trip(self):
        settings = cover.CoverSettings(template_id=cover.list_templates()[5].id, bg="#112233", title_scale=1.2,
                                       align="left", overlay=0.3, show_text=False)
        self.assertEqual(cover.CoverSettings.from_dict(settings.to_dict()), settings)

    def test_bad_values_fall_back_to_defaults(self):
        settings = cover.CoverSettings.from_dict({"template_id": "nao-existe", "bg": "vermelho", "title_scale": "x",
                                                  "align": "torto", "overlay": 9, "image_path": 3})
        self.assertEqual(settings.template_id, cover.default_template_id())
        self.assertEqual((settings.bg, settings.title_scale, settings.align, settings.overlay, settings.image_path),
                         ("", 1.0, "", 0.9, ""))
        self.assertIsNone(cover.CoverSettings.from_dict(None))


class HtmlCoverTests(unittest.TestCase):
    COVER = BookCover(svg='<svg xmlns="http://www.w3.org/2000/svg"><title>Capa</title></svg>', alt="Capa")

    def test_cover_comes_before_the_table_of_contents(self):
        document = html_export.gerar_html_final(["<p>partida</p>"], info=BookInfo(cover=self.COVER), timestamp=False)
        self.assertLess(document.index('class="book-cover"'), document.index("<p>partida</p>"))
        self.assertIn("break-after:page", document)

    def test_without_cover_the_book_is_unchanged(self):
        args = (["<p>partida</p>"],)
        self.assertEqual(html_export.gerar_html_final(*args, timestamp=False),
                         html_export.gerar_html_final(*args, info=BookInfo(), timestamp=False))
        self.assertNotIn("book-cover", html_export.gerar_html_final(*args, timestamp=False))

    def test_replace_cover_keeps_the_rest_of_the_document(self):
        plain = html_export.gerar_html_final(["<p>editado à mão</p>"], timestamp=False)
        with_cover = html_export.replace_cover_html(plain, self.COVER)
        self.assertEqual(with_cover.count('class="book-cover"'), 1)
        other = replace(self.COVER, svg='<svg xmlns="http://www.w3.org/2000/svg"><title>Outra</title></svg>')
        swapped = html_export.replace_cover_html(with_cover, other)
        self.assertEqual(swapped.count('class="book-cover"'), 1)
        self.assertIn("Outra", swapped)
        self.assertEqual(html_export.replace_cover_html(swapped, None), plain)


@unittest.skipIf(cover_raster is None, "PySide6 indisponivel")
class RasterTests(unittest.TestCase):
    def test_png_has_the_cover_proportion(self):
        from PIL import Image

        svg = cover.render_cover_svg(cover.CoverSettings(template_id=cover.default_template_id()), TEXT)
        png = cover_raster.svg_to_png_bytes(svg, 300)
        self.assertEqual(Image.open(io.BytesIO(png)).size, (300, 424))  # A4: 1 por raiz de 2

    def test_cover_pdf_page_is_a_whole_a4_sheet(self):
        from pypdf import PdfReader

        svg = cover.render_cover_svg(cover.CoverSettings(template_id=cover.default_template_id()), TEXT)
        page = PdfReader(io.BytesIO(cover_raster.svg_to_pdf_bytes(svg, "Finais"))).pages[0]
        width_mm, height_mm = (float(value) * 25.4 / 72 for value in (page.mediabox.width, page.mediabox.height))
        self.assertAlmostEqual(width_mm, 210, delta=0.5)
        self.assertAlmostEqual(height_mm, 297, delta=0.5)

    def test_pdf_page_looks_like_the_png_in_every_layout(self):
        # O QPdfWriter pintava de preto solido o degrade com transparencia de "foto-cheia".
        try:
            import fitz
        except ImportError:
            self.skipTest("PyMuPDF indisponivel")
        from PIL import Image, ImageChops, ImageStat

        with tempfile.TemporaryDirectory() as folder:
            image = make_image(os.path.join(folder, "foto.png"))
            for layout in cover.LAYOUTS:
                template = next(t for t in cover.list_templates() if t.layout.id == layout.id)
                svg = cover.render_cover_svg(cover.CoverSettings(template_id=template.id, image_path=image), TEXT)
                png = Image.open(io.BytesIO(cover_raster.svg_to_png_bytes(svg, 248))).convert("RGB")
                with fitz.open(stream=cover_raster.svg_to_pdf_bytes(svg), filetype="pdf") as document:
                    pixmap = document[0].get_pixmap(dpi=30)
                pdf = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples).resize(png.size)
                difference = sum(ImageStat.Stat(ImageChops.difference(png, pdf)).mean) / 3
                with self.subTest(layout=layout.id):
                    self.assertLess(difference, 6)

    def test_round_photo_does_not_leak_past_its_mask_in_the_pdf(self):
        # Mascara rente a foto deixava um fio da foto visivel no PDF visto inteiro (40 dpi): 244 pixels.
        try:
            import fitz
        except ImportError:
            self.skipTest("PyMuPDF indisponivel")
        import math

        from PIL import Image

        palette = next(p for p in cover.PALETTES if p.id == "marinho")
        with tempfile.TemporaryDirectory() as folder:
            image = make_image(os.path.join(folder, "foto.png"), (900, 900))
            svg = cover.render_cover_svg(cover.CoverSettings(template_id="foto-medalhao.marinho.classica",
                                                             image_path=image), TEXT)
        with fitz.open(stream=cover_raster.svg_to_pdf_bytes(svg), filetype="pdf") as document:
            pixmap = document[0].get_pixmap(dpi=40)
        picture = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
        scale = pixmap.width / cover.WIDTH
        background = tuple(int(palette.bg[i:i + 2], 16) for i in (1, 3, 5))
        size, top = 780, 130  # medalhao de draw_foto_medalhao
        left, right = (cover.WIDTH - size) / 2, (cover.WIDTH + size) / 2
        center_x, center_y, ring = cover.WIDTH / 2, top + size / 2, size / 2 + 14 + 8
        edges = [*range(int(left) - 14, int(left) + 16), *range(int(right) - 16, int(right) + 16)]
        leaks = [
            (x, y) for y in range(top - 30, top + size + 30) for x in edges
            if math.hypot(x - center_x, y - center_y) > ring
            and max(abs(a - b) for a, b in zip(picture.getpixel((int(x * scale), int(y * scale))), background,
                                               strict=True)) > 12
        ]
        self.assertEqual(leaks, [])

    def test_text_stays_inside_the_margins_measured_with_the_real_font(self):
        # A quebra de linha usava uma estimativa por caractere: medido com a fonte de verdade, 17 de
        # 250 combinacoes passavam ate 39 px da margem (nomes longos em maiusculas, palavras longas).
        import html
        import re

        from PySide6.QtGui import QFont, QFontMetricsF

        installed = cover_raster._installed_families()
        texts = (
            cover.CoverText("Manual completo de finais de torre, peão e rei para torneios",
                            "Maria Aparecida dos Santos Figueiredo",
                            "Mais de duzentas posições comentadas com exercícios", "Editora Xeque-Mate Livros"),
            cover.CoverText("Contra-ataques Hipermodernos", "Aleksandr Konstantinopolsky", "", "Edições"),
        )
        text_re = re.compile(r'<text x="([\d.]+)" y="[\d.]+" font-family="([^"]*)" font-size="([\d.]+)"'
                             r'(?: font-weight="(\d+)")? fill="[^"]*" text-anchor="(\w+)"([^>]*)>([^<]*)</text>')
        problems = []
        for text in texts:
            for layout in cover.LAYOUTS:
                for typepair in cover.TYPEPAIRS:
                    template_id = f"{layout.id}.marfim.{typepair.id}"
                    svg = cover.render_cover_svg(cover.CoverSettings(template_id=template_id), text)
                    for x, family, size, weight, anchor, rest, content in text_re.findall(svg):
                        if len(content) < 3:
                            continue
                        font = QFont(cover_raster.pick_family(html.unescape(family), installed))
                        font.setPixelSize(100)
                        font.setWeight(QFont.Weight(int(weight or 400)))
                        font.setItalic("italic" in rest)
                        spacing = re.search(r'letter-spacing="([\d.]+)"', rest)
                        width = (QFontMetricsF(font).horizontalAdvance(html.unescape(content)) * float(size) / 100
                                 + (float(spacing.group(1)) * len(content) if spacing else 0))
                        left = {"start": float(x), "middle": float(x) - width / 2, "end": float(x) - width}[anchor]
                        over = max(60 - left, left + width - (cover.WIDTH - 60))
                        if over > 2:
                            problems.append(f"{template_id}: {content!r} passa {over:.0f} px")
        self.assertEqual(problems, [])

    def light_photo(self, folder):
        from PIL import Image

        path = os.path.join(folder, "clara.png")
        Image.new("RGB", (900, 1300), (245, 242, 235)).save(path)
        return path

    def test_contrast_is_measured_over_what_is_behind_the_text(self):
        # Texto branco sobre foto clara, sem escurecer: o aviso antigo so olhava as cores escolhidas.
        template = next(t for t in cover.list_templates() if t.layout.id == "foto-cheia")
        with tempfile.TemporaryDirectory() as folder:
            photo = self.light_photo(folder)
            plain = cover.render_cover_svg(cover.CoverSettings(template_id=template.id, image_path=photo,
                                                               overlay=0.0), TEXT)
            darkened = cover.render_cover_svg(cover.CoverSettings(template_id=template.id, image_path=photo,
                                                                  overlay=0.9), TEXT)
        self.assertTrue(any(ratio < minimum for _text, ratio, minimum in cover_raster.text_contrasts(plain)))
        self.assertFalse([item for item in cover_raster.text_contrasts(darkened) if item[1] < item[2]])

    def test_templates_without_photo_have_readable_text(self):
        # Todos os estilos sem foto em 4 paletas (clara, escura, branca, verde); a varredura das 14
        # paletas (350 modelos, nenhum texto abaixo do minimo) foi feita a mao e leva 14 s.
        for template in cover.list_templates():
            if (template.layout.uses_image or template.typepair.id != "classica"
                    or template.palette.id not in ("marfim", "noite", "papel", "torneio")):
                continue
            svg = cover.render_cover_svg(cover.CoverSettings(template_id=template.id), TEXT)
            low = [item for item in cover_raster.text_contrasts(svg) if item[1] < item[2]]
            with self.subTest(modelo=template.id):
                self.assertEqual(low, [])

    def test_font_lists_become_one_installed_family_for_qt(self):
        installed = {"georgia": "Georgia", "arial": "Arial"}
        self.assertEqual(cover_raster.pick_family("'Palatino Linotype', Georgia, serif", installed), "Georgia")
        self.assertEqual(cover_raster.pick_family("serif", installed), "Georgia")
        self.assertEqual(cover_raster.pick_family("'Fonte Rara'", installed), "Arial")
        svg = cover.render_cover_svg(cover.CoverSettings(template_id=cover.default_template_id()), TEXT)
        families = set(__import__("re").findall(r'font-family="([^"]*)"', cover_raster.qt_font_families(svg)))
        self.assertTrue(families and all("," not in family for family in families))

    def test_cover_file_formats(self):
        svg = cover.render_cover_svg(cover.CoverSettings(template_id=cover.default_template_id()), TEXT)
        with tempfile.TemporaryDirectory() as folder:
            for name, magic in (("c.png", b"\x89PNG"), ("c.pdf", b"%PDF"), ("c.svg", b"<?xml")):
                path = os.path.join(folder, name)
                cover_raster.write_cover_file(svg, path, title=TEXT.title)
                with open(path, "rb") as file_obj:
                    self.assertTrue(file_obj.read(8).startswith(magic), name)
            with self.assertRaises(ValueError):
                cover_raster.write_cover_file(svg, os.path.join(folder, "c.gif"))

    # ------------------------------------------------ textos em contornos (capa no HTML)

    def text_svg(self, *texts):
        body = "".join(texts)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {cover.WIDTH} {cover.HEIGHT}" role="img" '
                f'aria-label="Capa"><title>Capa</title>{body}</svg>')

    def path_xs(self, outlined):
        data = re.search(r'<path d="([^"]*)"', outlined).group(1)
        numbers = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", data)]
        return numbers[0::2]

    def test_outlined_cover_looks_like_the_text_version(self):
        from PIL import Image, ImageChops, ImageStat

        for layout_id in ("classico", "cartaz", "foto-cheia"):
            template = next(t for t in cover.list_templates() if t.layout.id == layout_id)
            # Sem letter-spacing: o QtSvg o ignora (os navegadores, nao), e o contorno o respeita.
            svg = re.sub(r' letter-spacing="[^"]*"', "", cover.render_cover_svg(cover.CoverSettings(template.id), TEXT))
            outlined = cover_raster.outline_text(svg)
            self.assertNotIn("<text", outlined)
            self.assertIn("<title>", outlined)
            before, after = (Image.open(io.BytesIO(cover_raster.svg_to_png_bytes(s, 600))).convert("L")
                             for s in (svg, outlined))
            self.assertLess(ImageStat.Stat(ImageChops.difference(before, after)).mean[0], 3, layout_id)

    def test_outline_follows_anchor_spacing_and_attributes(self):
        def text(anchor, extra=""):
            return (f'<text x="600" y="800" font-family="Georgia, serif" font-size="80" fill="#123456" '
                    f'text-anchor="{anchor}"{extra}>Xadrez &amp; Cia</text>')

        start = self.path_xs(cover_raster.outline_text(self.text_svg(text("start"))))
        end = self.path_xs(cover_raster.outline_text(self.text_svg(text("end"))))
        middle = self.path_xs(cover_raster.outline_text(self.text_svg(text("middle"))))
        self.assertAlmostEqual(min(start), 600, delta=10)
        self.assertAlmostEqual(max(end), 600, delta=10)
        self.assertAlmostEqual((min(middle) + max(middle)) / 2, 600, delta=10)
        spaced = self.path_xs(cover_raster.outline_text(self.text_svg(text("start", ' letter-spacing="10"'))))
        self.assertGreater(max(spaced) - min(spaced), max(start) - min(start) + 100)  # 13 espacos de 10
        outlined = cover_raster.outline_text(self.text_svg(text("start", ' opacity="0.5"')))
        self.assertRegex(outlined, r'<path d="M[^"]+" fill="#123456" opacity="0.5"/>')

    def test_text_that_cannot_be_outlined_stays(self):
        broken = '<text x="10" y="20" fill="#000000">sem tamanho</text>'
        self.assertIn(broken, cover_raster.outline_text(self.text_svg(broken)))

    def test_book_cover_carries_the_outlined_svg_for_html(self):
        from models import BookInfo as Info

        book = cover_raster.build_book_cover(cover.CoverSettings(cover.default_template_id()),
                                             Info(title="Finais", author="Ana Souza"))
        self.assertIn("<text", book.svg)  # o SVG exportado continua editavel
        self.assertNotIn("<text", book.html_svg)
        self.assertIn(book.html_svg, html_export.cover_html(book))


@unittest.skipIf(cover_raster is None, "PySide6 indisponivel")
class PrintPdfTests(unittest.TestCase):
    """PDF para grafica pelo DesignCraft (cover_print)."""

    SVG = cover.render_cover_svg(cover.CoverSettings(template_id=cover.default_template_id()), TEXT)

    def test_commands_put_the_cover_over_the_bleed_and_ask_for_pdfx1a(self):
        import cover_print

        args = cover_print.build_commands(r"C:\tmp\capa.pdf", r"C:\out\grafica.pdf", "Finais", "Ana")
        commands = dict(arg.split("=", 1) for arg in args[2::2])
        place = json.loads(commands["file.place"])
        bleed = cover_print.BLEED
        self.assertEqual((place["x"], place["width"]), (-bleed, cover_print.PAGE_W + 2 * bleed))
        self.assertEqual(place["path"], "C:/tmp/capa.pdf")
        export = json.loads(commands["file.exportPdf"])
        self.assertEqual((export["standard"], export["bleed"]), ("x1a", True))

    def test_designcraft_is_found_by_the_environment_variable(self):
        import cover_print

        with tempfile.TemporaryDirectory() as folder:
            fake = os.path.join(folder, "designcraft-cli.exe")
            open(fake, "wb").close()
            self.assertEqual(cover_print.find_designcraft({"DESIGNCRAFT_CLI": fake}), fake)

    def test_missing_designcraft_is_a_clear_error(self):
        import cover_print

        with mock.patch.object(cover_print, "find_designcraft", return_value=""), \
                self.assertRaisesRegex(RuntimeError, "DesignCraft"):
            cover_print.write_print_pdf(self.SVG, "x.pdf")

    def test_refused_validation_is_reported(self):
        import cover_print

        calls = []

        def runner(_cli, args):
            calls.append(args[0])
            if args[0] == "run":
                out = json.loads(dict(a.split("=", 1) for a in args[2::2])["file.exportPdf"])["path"]
                with open(out, "wb") as file_obj:
                    file_obj.write(b"%PDF-1.4")
                return 0, ""
            return 1, "RGB fills on page 1"

        with tempfile.TemporaryDirectory() as folder, self.assertRaisesRegex(RuntimeError, "validação"):
            cover_print.write_print_pdf(self.SVG, os.path.join(folder, "g.pdf"), cli="designcraft", runner=runner)
        self.assertEqual(calls, ["run", "validate-pdf"])

    @unittest.skipUnless(os.path.isfile(r"C:\Program Files\DesignCraft\designcraft-cli.exe"), "DesignCraft ausente")
    def test_real_designcraft_produces_a_valid_pdfx1a(self):
        import cover_print

        with tempfile.TemporaryDirectory() as folder:
            path = cover_print.write_print_pdf(self.SVG, os.path.join(folder, "grafica.pdf"), "Finais", "Ana")
            with open(path, "rb") as file_obj:
                self.assertTrue(file_obj.read(5).startswith(b"%PDF"))


@unittest.skipIf(cover_raster is None, "PySide6 indisponivel")
class ExportCoverTests(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.addCleanup(self._folder.cleanup)
        self.folder = self._folder.name
        self.pgn = os.path.join(self.folder, "entrada.pgn")
        with open(self.pgn, "w", encoding="utf-8") as file_obj:
            file_obj.write(PGN)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_cli_refuses_a_cover_without_author(self):
        code, _out, err = self.run_cli(self.pgn, "-o", os.path.join(self.folder, "l.html"),
                                       "--cover", cover.default_template_id())
        self.assertEqual(code, cli.EXIT_ERROR)
        self.assertIn("exige título e autor", err)
        self.assertFalse(os.path.exists(os.path.join(self.folder, "l.html")))

    def test_cli_lists_the_templates(self):
        code, out, _err = self.run_cli("--list-covers")
        self.assertEqual(code, cli.EXIT_OK)
        self.assertEqual(len(out.splitlines()), len(cover.list_templates()))

    def test_cli_rejects_unknown_template(self):
        code, _out, err = self.run_cli(self.pgn, "-o", os.path.join(self.folder, "l.html"), "--author", "Ana",
                                       "--cover", "nao-existe")
        self.assertEqual(code, cli.EXIT_ERROR)
        self.assertIn("--list-covers", err)

    def test_html_epub_and_docx_get_the_cover(self):
        from docx import Document

        image = make_image(os.path.join(self.folder, "foto.png"))
        common = ["--title", "Finais", "--author", "Ana Souza", "--publisher", "Editora Xeque",
                  "--subtitle", "200 posições", "--cover-image", image, "--no-timestamp"]
        for name in ("l.html", "l.epub", "l.docx"):
            code, _out, err = self.run_cli(self.pgn, "-o", os.path.join(self.folder, name), *common)
            self.assertEqual(code, cli.EXIT_OK, err)
        with open(os.path.join(self.folder, "l.html"), encoding="utf-8") as file_obj:
            page = file_obj.read()
        self.assertIn('<section class="book-cover">', page)
        self.assertIn("data:image/jpeg;base64,", page)
        cover_part = page[page.index('<section class="book-cover">'):page.index("</section>")]
        self.assertNotIn("<text", cover_part)  # textos em contornos: a fonte nao muda em outro computador
        self.assertIn('aria-label="Capa: Finais', cover_part)
        with zipfile.ZipFile(os.path.join(self.folder, "l.epub")) as archive:
            opf = archive.read("EPUB/content.opf").decode("utf-8")
            self.assertIn("EPUB/cover.png", archive.namelist())
        self.assertIn('properties="cover-image"', opf)
        self.assertIn("<dc:publisher>Editora Xeque</dc:publisher>", opf)
        self.assertLess(opf.index('idref="cover"'), opf.index('idref="nav"'))
        document = Document(os.path.join(self.folder, "l.docx"))
        self.assertEqual(len(document.inline_shapes), 1)
        self.assertIn("Ana Souza", document.inline_shapes[0]._inline.docPr.get("descr"))
        self.assertEqual(document.core_properties.subject, "200 posições")

    def test_cover_images_have_print_and_ebook_resolution(self):
        # DOCX: a capa ocupa a folha A4 inteira; com 1200 px dava ~145 dpi, borrado na impressao.
        from docx import Document
        from PIL import Image

        common = ["--title", "Finais", "--author", "Ana Souza", "--cover", cover.default_template_id(),
                  "--no-timestamp"]
        docx_path, epub_path = (os.path.join(self.folder, name) for name in ("l.docx", "l.epub"))
        for path in (docx_path, epub_path):
            self.assertEqual(self.run_cli(self.pgn, "-o", path, *common)[0], cli.EXIT_OK)
        part = Document(docx_path).inline_shapes[0]._inline.graphic.graphicData.pic.blipFill.blip.embed
        docx_image = Image.open(io.BytesIO(Document(docx_path).part.related_parts[part].blob))
        self.assertGreaterEqual(docx_image.width, 2480)  # 300 dpi em 210 mm
        with zipfile.ZipFile(epub_path) as archive:
            epub_image = Image.open(io.BytesIO(archive.read("EPUB/cover.png")))
        self.assertEqual(epub_image.width, 1600)  # o que as lojas de e-book pedem

    def test_exported_png_is_print_resolution(self):
        from PIL import Image

        svg = cover.render_cover_svg(cover.CoverSettings(template_id=cover.default_template_id()), TEXT)
        path = os.path.join(self.folder, "capa.png")
        cover_raster.write_cover_file(svg, path)
        with Image.open(path) as image:
            self.assertEqual(image.size, (2480, round(2480 * cover.HEIGHT / cover.WIDTH)))

    def test_docx_cover_fills_an_a4_sheet_and_the_book_keeps_its_page(self):
        from docx import Document
        from docx.shared import Mm

        plain, with_cover = (os.path.join(self.folder, name) for name in ("sem.docx", "com.docx"))
        common = ["--title", "Finais", "--author", "Ana Souza", "--no-timestamp"]
        self.assertEqual(self.run_cli(self.pgn, "-o", plain, *common)[0], cli.EXIT_OK)
        self.assertEqual(self.run_cli(self.pgn, "-o", with_cover, *common, "--cover",
                                      cover.default_template_id())[0], cli.EXIT_OK)
        original = Document(plain).sections[0]
        cover_section, body = Document(with_cover).sections
        self.assertEqual((round(cover_section.page_width.mm), round(cover_section.page_height.mm)), (210, 297))
        self.assertEqual((cover_section.top_margin, cover_section.left_margin), (0, 0))
        self.assertEqual((body.page_width, body.page_height, body.top_margin, body.left_margin),
                         (original.page_width, original.page_height, original.top_margin, original.left_margin))
        picture = Document(with_cover).inline_shapes[0]
        self.assertLessEqual(picture.height, Mm(297))
        self.assertGreater(picture.width, Mm(209))

    @unittest.skipUnless(__import__("qt_pdf").available(), "Qt WebEngine indisponivel")
    def test_pdf_cover_fills_the_first_a4_sheet_without_margins(self):
        import fitz

        pgn = os.path.join(self.folder, "duas.pgn")
        with open(pgn, "w", encoding="utf-8") as file_obj:
            file_obj.write(PGN + '\n[Event "Dois"]\n[White "Caio"]\n[Black "Dora"]\n\n1. d4 d5 *\n')
        path = os.path.join(self.folder, "livro.pdf")
        template = "medalhao.noite.classica"  # fundo escuro: margem branca apareceria nos cantos
        code, _out, err = self.run_cli(pgn, "-o", path, "--title", "Finais", "--author", "Ana Souza",
                                       "--cover", template)
        self.assertEqual(code, cli.EXIT_OK, err)
        document = fitz.open(path)
        self.addCleanup(document.close)
        first = document[0]
        self.assertAlmostEqual(first.rect.width * 25.4 / 72, 210, delta=0.5)
        self.assertAlmostEqual(first.rect.height * 25.4 / 72, 297, delta=0.5)
        pixmap = first.get_pixmap(dpi=30)
        background = tuple(int(cover.PALETTES[11].bg[i:i + 2], 16) for i in (1, 3, 5))
        for x, y in ((1, 1), (pixmap.width - 2, 1), (1, pixmap.height - 2), (pixmap.width - 2, pixmap.height - 2)):
            with self.subTest(canto=(x, y)):
                self.assertTrue(all(abs(a - b) <= 8 for a, b in zip(pixmap.pixel(x, y), background, strict=True)))
        self.assertIn("Ana Souza", first.get_text())
        self.assertEqual(document.metadata["title"], "Finais")
        # O livro continua com as margens de 18 mm: nenhum texto colado na borda da pagina 2.
        words = document[1].get_text("words")
        self.assertTrue(words and min(word[0] for word in words) > 40)
        # Links do sumario (destinos nomeados do Chromium) seguem apontando para o livro, nao para a capa.
        internal = (fitz.LINK_GOTO, fitz.LINK_NAMED)
        targets = [link["page"] for page in document for link in page.get_links() if link.get("kind") in internal]
        self.assertTrue(targets and all(target >= 1 for target in targets))

    def test_same_input_same_epub_with_cover(self):
        # RNF-05: rodar o comando de novo da os mesmos bytes. Cada execucao e um processo novo. No
        # mesmo processo o PNG da capa pode variar alguns pixels de antialiasing (ate 15 tons em 255,
        # invisivel): o cache de glifos do Qt muda com as fontes ja usadas, inclusive pela medida do
        # texto. Por isso as duas execucoes aqui sao processos separados, como no uso real.
        import subprocess

        cli_path = os.path.join(os.path.dirname(cli.__file__), "cli.py")
        args = ["--title", "Finais", "--author", "Ana", "--cover", cover.default_template_id(), "--no-timestamp"]
        outputs = []
        for name in ("a.epub", "b.epub"):
            path = os.path.join(self.folder, name)
            done = subprocess.run([sys.executable, cli_path, self.pgn, "-o", path, *args], capture_output=True,
                                  env=dict(os.environ, QT_QPA_PLATFORM="offscreen"), timeout=120)
            self.assertEqual(done.returncode, cli.EXIT_OK, done.stderr)
            with open(path, "rb") as file_obj:
                outputs.append(file_obj.read())
        self.assertEqual(outputs[0], outputs[1])


class IsbnTests(unittest.TestCase):
    """ISBN e codigo de barras da contracapa (cover_spread, puro)."""

    def test_isbn_forms(self):
        import cover_spread

        normalize = cover_spread.normalize_isbn
        self.assertEqual(normalize("978-0-306-40615-7"), ("9780306406157", ""))
        self.assertEqual(normalize("ISBN: 0-306-40615-2"), ("9780306406157", ""))  # ISBN-10 vira 13
        self.assertEqual(normalize("0-8044-2957-x")[0], "9780804429573")  # digito X
        self.assertEqual(normalize("  "), ("", ""))
        for wrong, message in (("978-0-306-40615-8", "verificador"), ("977-0-306-40615-7", "978 ou 979"),
                               ("12345", "13 dígitos"), ("0-306-40615-3", "verificador")):
            self.assertIn(message, normalize(wrong)[1], wrong)

    def test_ean13_bars_decode_back_to_the_digits(self):
        import cover_spread

        modules = cover_spread.ean13_modules("9780306406157")
        self.assertEqual(len(modules), 95)
        self.assertEqual((modules[:3], modules[45:50], modules[-3:]), ("101", "01010", "101"))
        left = [modules[3 + 7 * i: 10 + 7 * i] for i in range(6)]
        right = [modules[50 + 7 * i: 57 + 7 * i] for i in range(6)]
        digits, parity = [], ""
        for code in left:
            kind = "L" if code in cover_spread._L else "G"
            parity += kind
            digits.append((cover_spread._L if kind == "L" else cover_spread._G).index(code))
        digits += [cover_spread._R.index(code) for code in right]
        first = cover_spread._PARITY.index(parity)
        self.assertEqual(str(first) + "".join(map(str, digits)), "9780306406157")

    def test_label_keeps_the_hyphens_typed(self):
        import cover_spread

        self.assertEqual(cover_spread.isbn_label("978-0-306-40615-7", "9780306406157"), "ISBN 978-0-306-40615-7")
        self.assertEqual(cover_spread.isbn_label("0-306-40615-2", "9780306406157"), "ISBN 9780306406157")


@unittest.skipIf(cover_raster is None, "PySide6 indisponivel")
class SpreadTests(unittest.TestCase):
    """Capa completa para grafica: contracapa, lombada e capa com sangria."""

    def settings(self, layout="classico", **values):
        template = next(t for t in cover.list_templates() if t.layout.id == layout)
        return cover.CoverSettings(template_id=template.id, **values)

    def test_size_follows_pages_and_paper(self):
        import cover_spread

        self.assertEqual(cover_spread.spine_width_mm(120, "offset75"), 6.0)
        self.assertEqual(cover_spread.spine_width_mm(120, "polen80"), 7.2)
        spread = cover_raster.build_spread(self.settings(pages=120), TEXT)
        self.assertEqual((spread.spine_mm, spread.trim_mm), (6.0, (426.0, 297.0)))
        for size, trim in ((spread.width_mm, 426.0), (spread.height_mm, 297.0)):
            self.assertGreaterEqual(size, trim + 6)
            self.assertLess(size, trim + 6 + 25.4 / 72)  # arredonda so para o ponto inteiro seguinte
            self.assertAlmostEqual(size / (25.4 / 72), round(size / (25.4 / 72)), places=6)
        fixed = cover_raster.build_spread(self.settings(pages=120, spine_mm=9.5), TEXT)
        self.assertEqual(fixed.trim_mm, (429.5, 297.0))  # a lombada informada vale mais que a estimativa

    def test_spine_sits_between_back_and_front(self):
        import cover_spread

        spread = cover_raster.build_spread(self.settings(pages=200), TEXT)  # 10 mm
        unit = cover_spread.units_per_mm()
        x = (3 + 210) * unit
        self.assertIn(f'<rect x="{x:.1f}" y="0" width="{10 * unit:.1f}"', spread.svg)
        self.assertIn(f'translate({x + 10 * unit:.1f},0) scale(', spread.svg)  # frente encostada na lombada
        self.assertIn("rotate(90)", spread.svg)  # titulo na lombada
        thin = cover_raster.build_spread(self.settings(pages=60), TEXT)  # 3 mm
        self.assertNotIn("rotate(90)", thin.svg)

    def test_back_cover_has_synopsis_barcode_and_publisher(self):
        spread = cover_raster.build_spread(
            self.settings(back_text="Primeiro parágrafo.\n\nSegundo parágrafo.", isbn="978-0-306-40615-7"), TEXT)
        self.assertIn(">Primeiro parágrafo.</text>", spread.svg)
        self.assertIn(">Segundo parágrafo.</text>", spread.svg)
        self.assertIn(">ISBN 978-0-306-40615-7</text>", spread.svg)
        self.assertIn(">EDITORA XEQUE</text>", spread.svg)
        self.assertFalse(spread.overflow)
        no_isbn = cover_raster.build_spread(self.settings(isbn="978-0-306-40615-8"), TEXT)  # invalido: sem codigo
        self.assertNotIn("ISBN", no_isbn.svg.split("<title>")[1].split("</title>")[1])

    def test_long_synopsis_is_cut_and_reported(self):
        spread = cover_raster.build_spread(self.settings(back_text="Muito texto na contracapa. " * 400), TEXT)
        self.assertTrue(spread.overflow)
        self.assertIn("…</text>", spread.svg)

    def test_back_cover_gets_the_same_texture(self):
        import cover_spread

        settings = cover.CoverSettings(template_id="classico.marfim.classica", texture="losangos")
        svg = cover_spread.render_spread_svg(settings, TEXT).svg
        path = cover_textures.TEXTURES["losangos"][2]()
        self.assertEqual(svg.count(path), 2)  # frente e contracapa

    def test_back_color_follows_the_front(self):
        import cover_spread

        for layout, expected in (("cartaz", "accent"), ("classico", "bg")):
            settings = self.settings(layout)
            dominant = cover_raster.dominant_color(cover.render_cover_svg(settings, TEXT))
            self.assertEqual(cover_spread.back_choice(settings, dominant), expected, layout)
        self.assertEqual(cover_spread.back_choice(self.settings("cartaz", back_color="bg"), "#000000"), "bg")
        cartaz = cover_raster.build_spread(self.settings("cartaz"), TEXT)
        palette = cover.get_template(self.settings("cartaz").template_id).palette
        self.assertTrue(cartaz.svg.split("<rect", 1)[1].startswith(f' x="0" y="0" width="1217.1" height="{cartaz.height_mm * cover_spread.units_per_mm():.1f}" fill="{palette.accent}"'))

    def test_pdf_has_the_exact_size(self):
        from pypdf import PdfReader

        spread = cover_raster.build_spread(self.settings(pages=333), TEXT)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "completa.pdf")
            cover_raster.write_spread_pdf(spread, path, TEXT.title)
            box = PdfReader(path).pages[0].mediabox
        self.assertAlmostEqual(float(box.width) * 25.4 / 72, spread.width_mm, places=2)
        self.assertAlmostEqual(float(box.height) * 25.4 / 72, spread.height_mm, places=2)

    def test_print_pdf_of_the_spread_uses_trim_size_and_full_width(self):
        import cover_print

        spread = cover_raster.build_spread(self.settings(pages=200), TEXT)
        seen = {}

        def runner(_cli, args):
            if args[0] == "run":
                commands = dict(arg.split("=", 1) for arg in args[2::2])
                seen.update(new=json.loads(commands["file.new"]), place=json.loads(commands["file.place"]))
                with open(json.loads(commands["file.exportPdf"])["path"], "wb") as file_obj:
                    file_obj.write(b"%PDF-1.4")
            return 0, ""

        with tempfile.TemporaryDirectory() as folder:
            cover_print.write_print_pdf(spread.svg, os.path.join(folder, "g.pdf"), cli="dc", runner=runner,
                                        spread=spread)
        points = 72 / 25.4
        self.assertAlmostEqual(seen["new"]["width"], 430 * points, places=1)  # 210 + 10 + 210 mm
        self.assertAlmostEqual(seen["new"]["height"], 297 * points, places=1)
        self.assertAlmostEqual(seen["place"]["width"], spread.width_mm * points, places=1)
        self.assertEqual((seen["place"]["x"], seen["place"]["y"]), (-cover_print.BLEED, -cover_print.BLEED))

    def test_settings_read_back_with_limits(self):
        settings = cover.CoverSettings.from_dict({"pages": 9999.4, "spine_mm": -3, "back_color": "verde",
                                                  "isbn": "978", "back_text": "Sinopse"})
        self.assertEqual((settings.pages, settings.spine_mm, settings.back_color), (5000.0, 0.0, ""))
        self.assertEqual((settings.isbn, settings.back_text), ("978", "Sinopse"))


@unittest.skipIf(cover_dialog is None, "PySide6 indisponivel")
class FullCoverDialogTests(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.addCleanup(self._folder.cleanup)
        self.folder = self._folder.name

    def dialog(self, **values):
        settings = cover.CoverSettings(template_id=cover.default_template_id(), **values)
        dialog = cover_dialog.FullCoverDialog(None, settings, TEXT, self.folder)
        self.addCleanup(dialog.deleteLater)
        return dialog

    def test_pages_and_paper_set_the_spine_and_a_typed_spine_sticks(self):
        dialog = self.dialog()
        self.assertEqual(dialog.spine_spin.value(), 6.0)  # 120 paginas de offset 75
        dialog.pages_spin.setValue(300)
        self.assertEqual((dialog.spine_spin.value(), dialog.settings.spine_mm), (15.0, 0.0))
        dialog.spine_spin.setValue(16.4)
        self.assertEqual(dialog.settings.spine_mm, 16.4)
        dialog.paper_combo.setCurrentIndex(dialog.paper_combo.findData("polen80"))
        self.assertEqual((dialog.spine_spin.value(), dialog.settings.spine_mm), (18.0, 0.0))

    def test_isbn_error_is_shown_and_blocks_the_export(self):
        dialog = self.dialog()
        dialog.isbn_edit.setText("978-0-306-40615-8")
        self.assertIn("verificador", dialog.isbn_error.text())
        with mock.patch.object(cover_dialog.QMessageBox, "warning") as warning, \
                mock.patch.object(cover_dialog.QFileDialog, "getSaveFileName") as save:
            dialog.export_pdf()
        warning.assert_called_once()
        save.assert_not_called()

    def test_export_writes_the_spread_pdf(self):
        dialog = self.dialog(back_text="Sinopse curta.", isbn="9780306406157")
        path = os.path.join(self.folder, "completa.pdf")
        with mock.patch.object(cover_dialog.cover_print, "find_designcraft", return_value=""), \
                mock.patch.object(cover_dialog.QFileDialog, "getSaveFileName",
                                  return_value=(path, cover_dialog.SPREAD_FILTER)) as save:
            dialog.export_pdf()
        self.assertNotIn(cover_dialog.PRINT_FILTER, save.call_args.args[3])
        with open(path, "rb") as file_obj:
            self.assertTrue(file_obj.read(5).startswith(b"%PDF"))
        self.assertIn("completa.pdf", dialog.size_label.text())

    def test_cut_synopsis_asks_before_exporting(self):
        dialog = self.dialog(back_text="Muito texto. " * 900)
        dialog.update_preview()
        self.assertIn("não coube", dialog.warning_label.text())
        no = cover_dialog.QMessageBox.StandardButton.No
        with mock.patch.object(cover_dialog.QMessageBox, "question", return_value=no), \
                mock.patch.object(cover_dialog.QFileDialog, "getSaveFileName") as save:
            dialog.export_pdf()
        save.assert_not_called()

    def test_editor_keeps_the_back_cover_choices(self):
        editor = cover_dialog.CoverEditorDialog(None, BookInfo(title="Finais", author="Ana"), None, self.folder, "")
        self.addCleanup(editor.deleteLater)

        def fake_exec(full):
            full.back_text_edit.setPlainText("Sinopse nova.")
            full.pages_spin.setValue(200)
            return 1

        with mock.patch.object(cover_dialog.FullCoverDialog, "exec", fake_exec):
            editor.open_full_cover()
        self.assertEqual((editor.settings.back_text, editor.settings.pages), ("Sinopse nova.", 200.0))
        editor.reset_adjustments()  # sao do livro, nao do modelo
        self.assertEqual(editor.settings.back_text, "Sinopse nova.")


@unittest.skipIf(cover_dialog is None, "PySide6 indisponivel")
class CoverEditorTests(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        self.addCleanup(self._folder.cleanup)
        self.folder = self._folder.name

    def dialog(self, info=None, settings=None, gallery_state=None):
        info = info or BookInfo(title="Finais", author="")
        dialog = cover_dialog.CoverEditorDialog(None, info, settings, self.folder, os.path.join(self.folder, "capas"),
                                                gallery_state=gallery_state)
        self.addCleanup(dialog.deleteLater)
        return dialog

    def test_use_cover_needs_title_and_author(self):
        dialog = self.dialog()
        self.assertFalse(dialog.ok_button.isEnabled())
        self.assertEqual(dialog.author_error.text(), cover.AUTHOR_REQUIRED)
        dialog.accept_cover()
        self.assertIsNone(dialog.accepted_settings)
        dialog.author_edit.setText("Ana Souza")
        self.assertTrue(dialog.ok_button.isEnabled())
        dialog.title_edit.setText("   ")
        self.assertFalse(dialog.ok_button.isEnabled())
        self.assertEqual(dialog.title_error.text(), cover.TITLE_REQUIRED)

    def test_accept_returns_texts_and_chosen_template(self):
        dialog = self.dialog()
        dialog.author_edit.setText("Ana Souza")
        dialog.publisher_edit.setText("Editora Xeque")
        chosen = dialog.model.index(7)
        dialog.gallery.setCurrentIndex(chosen)
        dialog.accept_cover()
        self.assertEqual(dialog.accepted_settings.template_id, chosen.data(cover_dialog.Qt.ItemDataRole.UserRole))
        self.assertEqual(dialog.accepted_info, cover.CoverText("Finais", "Ana Souza", "", "Editora Xeque"))

    def test_filters_narrow_the_gallery(self):
        dialog = self.dialog()
        self.assertEqual(dialog.model.rowCount(), len(cover.list_templates()))
        dialog.layout_filter.setCurrentIndex(dialog.layout_filter.findData("medalhao"))
        dialog.palette_filter.setCurrentIndex(dialog.palette_filter.findData("noite"))
        self.assertEqual(dialog.model.rowCount(), len(cover.TYPEPAIRS))
        dialog.layout_filter.setCurrentIndex(0)
        dialog.palette_filter.setCurrentIndex(0)
        self.choose(dialog.category_filter, "imagem")
        self.assertTrue(dialog.model.templates and all(t.layout.uses_image for t in dialog.model.templates))

    @staticmethod
    def choose(combo, value):
        combo.setCurrentIndex(combo.findData(value))

    def test_group_narrows_the_list_of_styles(self):
        dialog = self.dialog()
        self.choose(dialog.layout_filter, "medalhao")
        self.choose(dialog.category_filter, "classicos")
        self.assertEqual(dialog.layout_filter.currentData(), "medalhao")  # e do grupo: fica
        listed = {dialog.layout_filter.itemData(i) for i in range(1, dialog.layout_filter.count())}
        self.assertEqual(listed, {layout.id for layout in cover.LAYOUTS if layout.category == "classicos"})
        self.choose(dialog.category_filter, "temas")
        self.assertEqual(dialog.layout_filter.currentData(), "")  # nao e do grupo: volta a todos
        self.assertEqual({t.layout.category for t in dialog.model.templates}, {"temas"})

    def test_favorites_are_kept_and_filter_the_gallery(self):
        dialog = self.dialog()
        self.assertFalse(dialog.favorite_check.isEnabled())
        first = dialog.settings.template_id
        dialog.toggle_favorite()
        dialog.gallery.setCurrentIndex(dialog.model.index(9))
        second = dialog.settings.template_id
        self.assertEqual(dialog.favorite_button.text(), "☆")
        dialog.toggle_favorite()
        self.assertEqual(dialog.favorite_button.text(), "★")
        dialog.favorite_check.setChecked(True)
        self.assertEqual([t.id for t in dialog.model.templates], [second, first])

        again = self.dialog(settings=cover.CoverSettings(template_id=first), gallery_state=dialog.gallery_state())
        self.assertTrue(again.favorite_check.isChecked())
        self.assertEqual([t.id for t in again.model.templates], [second, first])
        again.toggle_favorite()
        self.assertEqual([t.id for t in again.model.templates], [second])
        again.gallery.setCurrentIndex(again.model.index(0))
        again.toggle_favorite()  # o ultimo: a galeria volta inteira
        self.assertFalse(again.favorite_check.isChecked())
        self.assertEqual(again.model.rowCount(), len(cover.list_templates()))

    def test_surprise_stays_inside_the_filters(self):
        dialog = self.dialog()
        self.choose(dialog.layout_filter, "cubos")
        for _try in range(5):
            before = dialog.settings.template_id
            dialog.pick_random()
            self.assertNotEqual(dialog.settings.template_id, before)
            self.assertEqual(dialog.current_template().layout.id, "cubos")
        dialog.search_edit.setText("zzzz")
        self.assertFalse(dialog.random_button.isEnabled())
        dialog.pick_random()  # sem modelos: nada acontece

    def test_undo_and_redo_restore_the_choices(self):
        dialog = self.dialog()
        first = dialog.settings.template_id
        self.assertFalse(dialog.undo_button.isEnabled())
        dialog.gallery.setCurrentIndex(dialog.model.index(5))
        dialog.update_preview()  # o que o temporizador faz
        second = dialog.settings.template_id
        self.choose(dialog.texture_combo, "ondas")
        dialog.update_preview()
        dialog.settings = replace(dialog.settings, back_text="Sinopse")  # da janela da capa completa
        dialog.undo()
        self.assertEqual((dialog.settings.template_id, dialog.settings.texture), (second, ""))
        self.assertEqual(dialog.texture_combo.currentData(), "")
        dialog.undo()
        self.assertEqual(dialog.settings.template_id, first)
        self.assertEqual(dialog.gallery.currentIndex().data(cover_dialog.Qt.ItemDataRole.UserRole), first)
        self.assertFalse(dialog.undo_button.isEnabled())
        dialog.undo()  # nada a desfazer
        dialog.redo()
        dialog.redo()
        self.assertEqual((dialog.settings.template_id, dialog.settings.texture), (second, "ondas"))
        self.assertFalse(dialog.redo_button.isEnabled())
        self.assertEqual(dialog.settings.back_text, "Sinopse")  # o desfazer nao mexe na contracapa

    def test_position_is_asked_until_it_is_valid(self):
        dialog = self.dialog(settings=cover.CoverSettings(template_id="medalhao.marfim.classica"))
        self.assertFalse(dialog.position_button.isEnabled())
        self.assertIn("Diagrama grande", dialog.position_button.toolTip())
        dialog = self.dialog(settings=cover.CoverSettings(template_id="jornal.marfim.classica"))
        self.assertTrue(dialog.position_button.isEnabled())
        fen = "8/8/4k3/8/4P3/4K3/8/8 w - - 0 1"
        with mock.patch.object(cover_dialog.QInputDialog, "getText", side_effect=[("lixo", True), (fen, True)]), \
                mock.patch.object(cover_dialog.QMessageBox, "warning") as warning:
            dialog.choose_position()
        warning.assert_called_once()
        self.assertEqual(dialog.settings.position, fen)
        dialog.reset_adjustments()
        self.assertEqual(dialog.settings.position, fen)  # e do livro, nao do modelo
        with mock.patch.object(cover_dialog.QInputDialog, "getText", return_value=("", False)):
            dialog.choose_position()  # cancelar
        self.assertEqual(dialog.settings.position, fen)
        with mock.patch.object(cover_dialog.QInputDialog, "getText", return_value=("", True)):
            dialog.choose_position()  # vazio: a do modelo
        self.assertEqual(dialog.settings.position, "")

    def test_image_dropped_on_the_window_is_imported(self):
        from PySide6.QtCore import QMimeData, QUrl

        dialog = self.dialog()
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(os.path.join(self.folder, "partidas.pgn"))])
        event = mock.Mock(mimeData=lambda: mime)
        dialog.dragEnterEvent(event)
        dialog.dropEvent(event)
        event.acceptProposedAction.assert_not_called()
        image = make_image(os.path.join(self.folder, "foto.PNG"))
        mime.setUrls([*mime.urls(), QUrl.fromLocalFile(image)])
        dialog.dragEnterEvent(event)
        dialog.dropEvent(event)
        self.assertEqual(event.acceptProposedAction.call_count, 2)
        self.assertTrue(os.path.isfile(dialog.settings.image_path))

    def test_old_image_only_filter_becomes_the_image_group(self):
        dialog = self.dialog(settings=cover.CoverSettings(template_id="foto-cheia.marfim.classica"),
                             gallery_state={"image_only": True, "layout": "foto-cheia"})
        self.assertEqual(dialog.category_filter.currentData(), "imagem")
        self.assertEqual(dialog.layout_filter.currentData(), "foto-cheia")

    def test_imported_image_is_copied_and_switches_to_a_photo_template(self):
        dialog = self.dialog()
        image = make_image(os.path.join(self.folder, "foto.png"))
        self.assertTrue(dialog.set_image(image))
        self.assertTrue(dialog.current_template().layout.uses_image)
        self.assertTrue(dialog.settings.image_path.startswith(os.path.join(self.folder, "capas")))
        self.assertTrue(os.path.isfile(dialog.settings.image_path))
        dialog.remove_image()
        self.assertEqual(dialog.settings.image_path, "")

    def test_image_label_shows_the_original_name(self):
        # Mostrava o nome da copia guardada ("3f9a0c...png"), que o usuario nao reconhece.
        dialog = self.dialog()
        dialog.set_image(make_image(os.path.join(self.folder, "Torneio de Xadrez (2024).png")))
        self.assertEqual(dialog.image_label.text(), "Torneio de Xadrez (2024).png")
        self.assertRegex(os.path.basename(dialog.settings.image_path), r"^Torneio de Xadrez \(2024\)-[0-9a-f]{16}\.png$")

    def test_stored_names(self):
        digest = "0123456789abcdef"
        self.assertEqual(cover_dialog.stored_image_name(r"C:\fotos\Praia.JPG", digest), f"Praia-{digest}.jpg")
        self.assertEqual(cover_dialog.stored_image_name("???.png", digest), f"{digest}.png")
        self.assertEqual(cover_dialog.image_display_name(f"C:/capas/Praia-{digest}.jpg"), "Praia.jpg")
        self.assertEqual(cover_dialog.image_display_name(f"C:/capas/{digest}.png"), f"{digest}.png")  # formato antigo
        self.assertEqual(cover_dialog.image_display_name("C:/fotos/minha-foto.png"), "minha-foto.png")

    def test_prune_keeps_only_the_image_in_use(self):
        store = os.path.join(self.folder, "capas")
        os.makedirs(store)
        names = ["Praia-0123456789abcdef.jpg", "fedcba9876543210.png", "Campo-aaaaaaaaaaaaaaaa.png", "leia-me.txt"]
        for name in names:
            open(os.path.join(store, name), "wb").close()
        in_use = os.path.join(store, names[0])
        self.assertEqual(cover_dialog.prune_image_store(store, [in_use, ""]), 2)
        self.assertEqual(sorted(os.listdir(store)), sorted([names[0], "leia-me.txt"]))
        self.assertEqual(cover_dialog.prune_image_store(os.path.join(self.folder, "nao-existe"), []), 0)

    def test_focus_sliders_follow_the_image(self):
        dialog = self.dialog()
        sliders = dialog.focus_sliders
        self.assertFalse(sliders["focus_x"].isEnabled())  # sem imagem nao ha o que enquadrar
        dialog.set_image(make_image(os.path.join(self.folder, "foto.png")))
        self.assertTrue(sliders["focus_x"].isEnabled())
        sliders["focus_x"].setValue(20)
        sliders["focus_y"].setValue(90)
        self.assertEqual((dialog.settings.focus_x, dialog.settings.focus_y), (0.2, 0.9))
        dialog.reset_adjustments()  # o enquadramento e da foto, nao do modelo
        self.assertEqual((sliders["focus_x"].value(), dialog.settings.focus_y), (20, 0.9))
        dialog.set_image(make_image(os.path.join(self.folder, "outra.png"), size=(600, 900)))
        self.assertEqual((dialog.settings.focus_x, dialog.settings.focus_y), (0.5, 0.5))

    def test_invalid_image_is_refused_with_a_message(self):
        dialog = self.dialog()
        fake = os.path.join(self.folder, "capa.png")
        with open(fake, "w", encoding="utf-8") as file_obj:
            file_obj.write("x")
        with mock.patch.object(cover_dialog.QMessageBox, "warning") as warning:
            self.assertFalse(dialog.set_image(fake))
        warning.assert_called_once()
        self.assertEqual(dialog.settings.image_path, "")

    def test_search_ignores_case_and_accents(self):
        dialog = self.dialog()
        dialog.search_edit.setText("EBANO  blocos")
        names = {t.name for t in dialog.model.templates}
        self.assertEqual(len(names), len(cover.TYPEPAIRS))
        self.assertTrue(all(name.startswith("Bloco de cor") and "Ébano" in name for name in names))
        dialog.search_edit.setText("nada-disso")
        self.assertEqual(dialog.model.rowCount(), 0)
        self.assertEqual(dialog.count_label.text(), "Nenhum modelo com esses filtros.")

    def test_used_templates_come_first_in_recents(self):
        first = self.dialog(BookInfo(title="Finais", author="Ana"))
        self.assertFalse(first.recent_check.isEnabled())
        self.pick(first, "blocos.marfim.classica")
        first.accept_cover()
        second = self.dialog(BookInfo(title="Finais", author="Ana"), gallery_state=first.gallery_state())
        self.pick(second, "classico.marinho.classica")
        second.accept_cover()
        third = self.dialog(gallery_state=second.gallery_state())
        third.recent_check.setChecked(True)
        self.assertEqual([t.id for t in third.model.templates],
                         ["classico.marinho.classica", "blocos.marfim.classica"])

    def test_filters_and_search_are_remembered(self):
        first = self.dialog(settings=cover.CoverSettings(template_id="blocos.vinho.moderna"))
        first.layout_filter.setCurrentIndex(first.layout_filter.findData("blocos"))
        first.search_edit.setText("vinho")
        state = json.loads(json.dumps(first.gallery_state()))  # passa pelo arquivo de preferencias
        again = self.dialog(settings=cover.CoverSettings(template_id="blocos.vinho.moderna"), gallery_state=state)
        self.assertEqual((again.layout_filter.currentData(), again.search_edit.text()), ("blocos", "vinho"))
        self.assertEqual(again.model.rowCount(), len(cover.TYPEPAIRS))
        self.assertEqual(again.gallery.currentIndex().data(cover_dialog.Qt.ItemDataRole.UserRole),
                         "blocos.vinho.moderna")

    def test_remembered_filters_never_hide_the_current_cover(self):
        state = {"layout": "blocos", "search": "vinho", "recent": ["nao.existe", 7], "recent_only": True}
        dialog = self.dialog(settings=cover.CoverSettings(template_id="classico.marfim.classica"),
                             gallery_state=state)
        self.assertEqual((dialog.layout_filter.currentIndex(), dialog.search_edit.text()), (0, ""))
        self.assertEqual(dialog.recent_ids, [])
        self.assertEqual(dialog.model.rowCount(), len(cover.list_templates()))

    def pick(self, dialog, template_id):
        dialog.gallery.setCurrentIndex(dialog.model.index(dialog.model.row_of(template_id)))
        self.assertEqual(dialog.settings.template_id, template_id)

    def test_custom_colors_survive_a_change_of_layout_or_font(self):
        dialog = self.dialog(settings=cover.CoverSettings(template_id="classico.marfim.classica"))
        dialog.settings = replace(dialog.settings, accent="#AA0000", fg="#111111")
        self.pick(dialog, "blocos.marfim.classica")
        self.pick(dialog, "blocos.marfim.moderna")
        self.assertEqual((dialog.settings.accent, dialog.settings.fg, dialog.settings.bg), ("#AA0000", "#111111", ""))

    def test_custom_colors_come_back_with_their_palette(self):
        dialog = self.dialog(settings=cover.CoverSettings(template_id="classico.marfim.classica"))
        dialog.settings = replace(dialog.settings, accent="#AA0000")
        self.pick(dialog, "classico.marinho.classica")
        self.assertEqual(dialog.settings.accent, "")
        self.assertIn("Ébano e marfim", dialog.status_label.text())
        self.pick(dialog, "blocos.marfim.classica")
        self.assertEqual(dialog.settings.accent, "#AA0000")

    def test_reset_colors_are_not_brought_back(self):
        dialog = self.dialog(settings=cover.CoverSettings(template_id="classico.marfim.classica"))
        dialog.settings = replace(dialog.settings, accent="#AA0000")
        self.pick(dialog, "classico.marinho.classica")
        self.pick(dialog, "classico.marfim.classica")
        dialog.reset_adjustments()
        self.pick(dialog, "classico.marinho.classica")
        self.pick(dialog, "classico.marfim.classica")
        self.assertEqual(dialog.settings.accent, "")

    def test_adjustments_reach_the_settings_and_reset(self):
        dialog = self.dialog(settings=cover.CoverSettings(template_id=cover.default_template_id()))
        dialog.scale_slider.setValue(130)
        dialog.align_combo.setCurrentIndex(dialog.align_combo.findData("right"))
        self.assertEqual((dialog.settings.title_scale, dialog.settings.align), (1.3, "right"))
        dialog.settings = replace(dialog.settings, fg="#EEEEEE", bg="#FFFFFF")
        dialog.update_preview()
        self.assertIn("Contraste", dialog.contrast_label.text())
        dialog.reset_adjustments()
        self.assertEqual((dialog.settings.title_scale, dialog.settings.align, dialog.settings.fg), (1.0, "", ""))

    # ------------------------------------------------ fluxos com dialogos do sistema (simulados)

    def complete_dialog(self):
        return self.dialog(BookInfo(title="Finais", author="Ana Souza"))

    def save_as(self, path, chosen):
        return mock.patch.object(cover_dialog.QFileDialog, "getSaveFileName", return_value=(path, chosen))

    def test_export_writes_png_svg_and_pdf(self):
        dialog = self.complete_dialog()
        filters = dict(zip(("png", "svg", "pdf"), cover_dialog.EXPORT_FILTERS.split(";;"), strict=True))
        starts = {"png": b"\x89PNG", "svg": b"<", "pdf": b"%PDF"}
        out = os.path.join(self.folder, "saida")
        os.makedirs(out)
        for ext, chosen in filters.items():
            with self.subTest(ext=ext):
                path = os.path.join(out, f"capa.{ext}")
                with mock.patch.object(cover_dialog.cover_print, "find_designcraft", return_value=""), \
                        self.save_as(path, chosen) as save:
                    dialog.export_cover()
                self.assertNotIn(cover_dialog.PRINT_FILTER, save.call_args.args[3])
                with open(path, "rb") as file_obj:
                    self.assertTrue(file_obj.read().lstrip().startswith(starts[ext]))
                self.assertEqual(dialog.status_label.text(), f"Capa exportada: capa.{ext}")
                self.assertEqual(dialog.last_dir, out)

    def test_export_needs_title_and_author(self):
        dialog = self.dialog()
        with mock.patch.object(cover_dialog.QMessageBox, "warning") as warning, self.save_as("", "") as save:
            dialog.export_cover()
        warning.assert_called_once()
        save.assert_not_called()

    def test_cancelled_export_writes_nothing(self):
        dialog = self.complete_dialog()
        with self.save_as("", ""), mock.patch.object(cover_dialog, "write_cover_file") as write:
            dialog.export_cover()
        write.assert_not_called()
        self.assertEqual(dialog.status_label.text(), "")

    def test_print_filter_goes_to_designcraft(self):
        dialog = self.complete_dialog()
        path = os.path.join(self.folder, "grafica.pdf")
        with mock.patch.object(cover_dialog.cover_print, "find_designcraft", return_value="dc.exe"), \
                mock.patch.object(cover_dialog.cover_print, "write_print_pdf") as write, \
                self.save_as(path, cover_dialog.PRINT_FILTER) as save:
            dialog.export_cover()
        self.assertIn(cover_dialog.PRINT_FILTER, save.call_args.args[3])
        svg, out, title, author = write.call_args.args
        self.assertEqual((out, title, author, write.call_args.kwargs["cli"]), (path, "Finais", "Ana Souza", "dc.exe"))
        self.assertIn("<svg", svg)
        self.assertEqual(dialog.status_label.text(), "Capa exportada: grafica.pdf")

    def test_export_error_is_shown_and_status_cleared(self):
        dialog = self.complete_dialog()
        chosen = cover_dialog.EXPORT_FILTERS.split(";;")[0]
        with self.save_as(os.path.join(self.folder, "capa.png"), chosen), \
                mock.patch.object(cover_dialog, "write_cover_file", side_effect=OSError("disco cheio")), \
                mock.patch.object(cover_dialog.QMessageBox, "critical") as critical:
            dialog.export_cover()
        self.assertEqual(critical.call_args.args[2], "disco cheio")
        self.assertEqual(dialog.status_label.text(), "")
        self.assertEqual(dialog.last_dir, self.folder)

    def test_import_image_uses_the_chosen_file(self):
        dialog = self.dialog()
        image = make_image(os.path.join(self.folder, "foto.png"))
        open_file = cover_dialog.QFileDialog
        with mock.patch.object(open_file, "getOpenFileName", return_value=("", "")):
            dialog.import_image()
        self.assertEqual(dialog.settings.image_path, "")
        with mock.patch.object(open_file, "getOpenFileName", return_value=(image, "")) as ask:
            dialog.import_image()
        self.assertEqual(ask.call_args.args[2], self.folder)
        self.assertTrue(os.path.isfile(dialog.settings.image_path))
        self.assertTrue(dialog.current_template().layout.uses_image)

    def test_choose_color_sets_the_field_and_cancel_keeps_it(self):
        dialog = self.dialog(settings=cover.CoverSettings(template_id=cover.default_template_id()))
        with mock.patch.object(cover_dialog.QColorDialog, "getColor", return_value=cover_dialog.QColor("#12ab34")):
            dialog.choose_color("accent", "Destaque")
        self.assertEqual(dialog.settings.accent, "#12AB34")
        with mock.patch.object(cover_dialog.QColorDialog, "getColor", return_value=cover_dialog.QColor()):
            dialog.choose_color("accent", "Destaque")
        self.assertEqual(dialog.settings.accent, "#12AB34")

    def test_store_image_keeps_the_original_when_the_copy_fails(self):
        dialog = self.dialog()
        image = make_image(os.path.join(self.folder, "foto.png"))
        with mock.patch.object(cover_dialog.shutil, "copyfile", side_effect=OSError("sem permissão")):
            self.assertEqual(dialog._store_image(image), os.path.abspath(image))
        dialog.image_store_dir = ""
        self.assertEqual(dialog._store_image(image), os.path.abspath(image))

    def shown(self, width, height):
        dialog = self.dialog(BookInfo(title="Estratégia Moderna no Xadrez", author="Ana"))
        dialog.resize(width, height)
        dialog.show()
        QApplication.processEvents()
        dialog.update_preview()
        QApplication.processEvents()
        self.addCleanup(dialog.close)
        return dialog

    def preview_size(self, dialog):
        pixmap = dialog.preview_label.pixmap()
        ratio = pixmap.devicePixelRatio()
        return pixmap.width() / ratio, pixmap.height() / ratio

    def test_preview_fits_the_space_it_has(self):
        # Na tela do notebook de referencia (1093 x 650) a capa saia cortada: largura fixa de 420 px.
        for width, height in ((1093, 650), (1320, 800), (1800, 1000)):
            dialog = self.shown(width, height)
            label = dialog.preview_label
            shown_w, shown_h = self.preview_size(dialog)
            with self.subTest(janela=(width, height)):
                self.assertLessEqual(shown_w, label.width() + 1)
                self.assertLessEqual(shown_h, label.height() + 1)
                self.assertAlmostEqual(shown_h / shown_w, cover.HEIGHT / cover.WIDTH, places=2)
                self.assertGreaterEqual(max(shown_w / label.width(), shown_h / label.height()), 0.97)  # usa o espaco

    def test_bigger_window_gives_a_bigger_preview(self):
        small = self.preview_size(self.shown(1093, 650))[1]
        big = self.preview_size(self.shown(1800, 1000))[1]
        self.assertGreater(big, small + 100)

    def test_opening_size_respects_the_screen(self):
        # Abria com 1320 x 800, maior que o notebook de referencia (1093 x 650 livres).
        fit = cover_dialog.fit_dialog_size
        self.assertEqual(fit((1320, 800), (1093, 650), (914, 604)), (1038, 618))
        self.assertEqual(fit((1320, 800), (1920, 1040), (914, 604)), (1320, 800))
        self.assertEqual(fit((1320, 800), (800, 600), (914, 604)), (914, 604))  # tela menor que o minimo
        dialog = self.dialog()
        available = dialog.screen().availableGeometry()
        minimum = dialog.minimumSizeHint()
        self.assertLessEqual(dialog.width(), max(round(available.width() * 0.95), minimum.width()))
        self.assertLessEqual(dialog.height(), max(round(available.height() * 0.95), minimum.height()))
        # Cada controle novo aumenta o minimo: ele precisa continuar cabendo no notebook de referencia.
        room_w, room_h = fit((1320, 800), (1093, 650), (0, 0))
        self.assertLessEqual(minimum.width(), room_w)
        self.assertLessEqual(minimum.height(), room_h)

    def test_thumbnail_cache_keeps_only_the_most_recent(self):
        # Percorrer a galeria inteira guardava as 2.170 miniaturas (318 KB cada): o processo ia a 761 MB.
        dialog = self.dialog(BookInfo(title="Finais", author="Ana"))
        templates = cover.list_templates()[: cover_dialog.THUMB_CACHE_SIZE + 50]
        for template in templates:
            dialog.thumbnail(template)
        self.assertEqual(len(dialog._thumbs), cover_dialog.THUMB_CACHE_SIZE)
        recent = dialog.thumbnail(templates[-1])
        self.assertIs(dialog.thumbnail(templates[-1]), recent)  # a mais recente continua guardada
        oldest_kept = templates[50]
        dialog.thumbnail(oldest_kept)  # usada de novo: passa a ser a mais recente
        dialog.thumbnail(cover.list_templates()[-1])
        self.assertIn((oldest_kept.id, dialog._thumb_key()), dialog._thumbs)
        self.assertNotIn((templates[51].id, dialog._thumb_key()), dialog._thumbs)

    def test_editor_warns_about_text_over_a_light_photo(self):
        from PIL import Image

        photo = os.path.join(self.folder, "clara.png")
        Image.new("RGB", (900, 1300), (245, 242, 235)).save(photo)
        dialog = self.dialog(BookInfo(title="Finais", author="Ana"))
        dialog.set_image(photo)
        dialog.overlay_slider.setValue(0)
        dialog.update_preview()
        self.assertIn("Escurecer sob o texto", dialog.contrast_label.text())
        dialog.overlay_slider.setValue(90)
        dialog.update_preview()
        self.assertEqual(dialog.contrast_label.text(), "")

    def tab_chain(self, dialog, start):
        from PySide6.QtCore import Qt

        chain, widget = [start], start.nextInFocusChain()
        while widget is not start and len(chain) < 60:
            if widget.isVisible() and widget.isEnabled() and widget.focusPolicy() & Qt.FocusPolicy.TabFocus:
                chain.append(widget)
            widget = widget.nextInFocusChain()
        return chain

    def test_tab_follows_the_visual_order(self):
        # Ia do formulario aos botoes, depois aos filtros e so entao a galeria, a esquerda.
        dialog = self.shown(1320, 800)
        d = dialog
        expected = [d.search_edit, d.category_filter, d.layout_filter, d.palette_filter, d.type_filter,
                    d.random_button, d.gallery, d.favorite_button,
                    d.title_edit, d.subtitle_edit, d.author_edit, d.publisher_edit, d.import_button]
        chain = self.tab_chain(d, d.search_edit)
        self.assertEqual(chain[:len(expected)], expected)
        self.assertLess(chain.index(d.align_combo), chain.index(d.ok_button))
        self.assertEqual(chain[-1], d.ok_button)  # o ultimo antes de voltar aos filtros

    def test_first_focus_goes_to_the_missing_required_field(self):
        without_author = self.dialog(BookInfo(title="Finais", author=""))
        without_author.show()
        QApplication.processEvents()
        self.addCleanup(without_author.close)
        self.assertIs(without_author.focusWidget(), without_author.author_edit)
        complete = self.shown(1320, 800)
        self.assertIs(complete.focusWidget(), complete.gallery)

    def test_existing_cover_can_be_removed(self):
        dialog = self.dialog(BookInfo(title="Finais", author="Ana"),
                             cover.CoverSettings(template_id=cover.default_template_id()))
        dialog.remove_cover()
        self.assertTrue(dialog.removed)


if __name__ == "__main__":
    unittest.main()
