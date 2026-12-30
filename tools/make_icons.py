# -*- coding: utf-8 -*-
"""Gera os icones do programa (PGN_To_HTML_2/icons/programa.ico e arquivo-pgn.ico).

    python tools/make_icons.py [--preview docs/imagens/icones.png]

programa.ico: o do executavel, da janela, dos atalhos e do instalador. Um livro aberto com o
cavalo em pe sobre ele, num quadrado arredondado no azul da interface (ui_theme, accent.bg).
arquivo-pgn.ico: o dos arquivos .pgn em "Abrir com": folha com o canto dobrado, o cavalo e a
faixa "PGN".

O cavalo e o da fonte de diagrama padrao (Cuernavaca, Unlicense); "PGN" e a fonte embutida do
Pillow (Aileron, CC0). Cada tamanho e desenhado de novo, oito vezes maior, e reduzido: nos
pequenos (ate 24 px) sai o que nao se ve (livro, contorno, texto) e o cavalo cresce.
"""
import argparse
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGE = os.path.join(REPO, "PGN_To_HTML_2")
ICON_DIR = os.path.join(PACKAGE, "icons")
KNIGHT_FONT = os.path.join(PACKAGE, "Fonts", "ChessCuernavaca.ttf")
# Na fonte de diagrama, peca em casa clara: "m" e o cavalo preto (silhueta cheia), "n" o branco
# (so o contorno). Silhueta clara + contorno escuro por cima = cavalo branco de traco escuro.
KNIGHT_FILL, KNIGHT_LINE = "m", "n"

SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
SUPERSAMPLE = 8

BLUE_TOP = (47, 116, 219)      # um pouco mais claro que o accent.bg (#1F5FBF)
BLUE_BOTTOM = (22, 63, 130)
NAVY = (14, 42, 87)
PAGE = (251, 245, 230)
PAGE_EDGE = (214, 199, 163)
PAGE_LINE = (205, 190, 155)
WHITE = (255, 255, 255)
PAPER_BORDER = (150, 160, 175)


def knight_font(size):
    return ImageFont.truetype(KNIGHT_FONT, size)


def draw_glyph(image, char, font, center_x, bottom, color):
    """Desenha o glyph com a tinta centrada em x e apoiada em `bottom`."""
    draw = ImageDraw.Draw(image)
    left, top, right, base = draw.textbbox((0, 0), char, font=font)
    draw.text((center_x - (left + right) / 2, bottom - base), char, font=font, fill=color)


def knight(image, center_x, bottom, height, outline=True, shadow=True, fill=WHITE, line=NAVY, solid=False):
    """Cavalo de altura `height` (tinta), centrado em x, apoiado em `bottom`. `solid`: silhueta
    cheia, sem os tracos de dentro (os furos do "m" sao a tinta do "n"), para os tamanhos pequenos."""
    probe = knight_font(1000)
    left, top, right, base = ImageDraw.Draw(image).textbbox((0, 0), KNIGHT_FILL, font=probe)
    font = knight_font(max(1, round(1000 * height / (base - top))))
    if shadow:
        layer = Image.new("L", image.size, 0)
        offset = height * 0.035
        draw_glyph(layer, KNIGHT_FILL, font, center_x + offset, bottom + offset, 110)
        layer = layer.filter(ImageFilter.GaussianBlur(height * 0.03))
        image.paste((0, 0, 0, 255), (0, 0), layer)
    if solid:
        # Uniao dos dois glyphs, fechada (dilata e erode): sem a costura clara entre eles.
        mask = Image.new("L", image.size, 0)
        for char in (KNIGHT_FILL, KNIGHT_LINE):
            draw_glyph(mask, char, font, center_x, bottom, 255)
        kernel = max(3, int(height * 0.025)) | 1
        mask = mask.filter(ImageFilter.MaxFilter(kernel)).filter(ImageFilter.MinFilter(kernel))
        image.paste(fill + (255,), (0, 0), mask)
        return
    draw_glyph(image, KNIGHT_FILL, font, center_x, bottom, fill)
    if outline:
        draw_glyph(image, KNIGHT_LINE, font, center_x, bottom, line)


def gradient_tile(size, margin, radius):
    """Quadrado arredondado com degrade vertical azul."""
    tile = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ramp = Image.new("RGBA", (1, size))
    for y in range(size):
        t = y / (size - 1)
        ramp.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(BLUE_TOP, BLUE_BOTTOM, strict=False)) + (255,))
    ramp = ramp.resize((size, size))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((margin, margin, size - margin, size - margin), radius, fill=255)
    tile.paste(ramp, (0, 0), mask)
    # Brilho fino na borda de cima: o quadrado nao fica chapado em tela escura.
    rim = Image.new("L", (size, size), 0)
    ImageDraw.Draw(rim).rounded_rectangle((margin, margin, size - margin, size - margin), radius,
                                          outline=70, width=max(1, size // 128))
    rim = Image.composite(rim, Image.new("L", (size, size), 0), Image.linear_gradient("L").rotate(180).resize((size, size)))
    tile.paste((255, 255, 255, 255), (0, 0), rim)
    return tile


def curve(start, control, end, steps=24):
    """Pontos de uma curva quadratica."""
    points = []
    for i in range(steps + 1):
        t = i / steps
        points.append(tuple((1 - t) ** 2 * s + 2 * (1 - t) * t * c + t ** 2 * e for s, c, e in zip(start, control, end, strict=False)))
    return points


def open_book(image, lines):
    """Livro aberto na parte de baixo do quadrado (coordenadas em fracao do lado)."""
    size = image.size[0]
    draw = ImageDraw.Draw(image)

    def page(outer_x, thickness=0.0):
        sign = -1 if outer_x < 0.5 else 1
        top = curve((0.5, 0.635 + thickness), (0.5 + sign * 0.17, 0.57 + thickness), (outer_x, 0.6 + thickness))
        bottom = curve((outer_x, 0.83 + thickness), (0.5 + sign * 0.17, 0.80 + thickness), (0.5, 0.865 + thickness))
        return [(x * size, y * size) for x, y in top + bottom]

    for outer in (0.13, 0.87):
        draw.polygon(page(outer, 0.035), fill=PAGE_EDGE)  # espessura das folhas
        draw.polygon(page(outer), fill=PAGE)
    draw.line([(0.5 * size, 0.635 * size), (0.5 * size, 0.9 * size)], fill=PAGE_EDGE, width=max(1, size // 160))
    if lines:
        width = max(1, size // 170)
        for i in range(3):
            dy = 0.045 * i
            for sign in (-1, 1):
                start = (0.5 + sign * 0.2, 0.685 + dy)
                end = (0.5 + sign * 0.33, 0.675 + dy)
                draw.line([(start[0] * size, start[1] * size), (end[0] * size, end[1] * size)], fill=PAGE_LINE, width=width)


def program_icon(size):
    big = size * SUPERSAMPLE
    detailed = size >= 40
    image = gradient_tile(big, margin=big * (0.03 if detailed else 0.0), radius=big * (0.2 if detailed else 0.18))
    if detailed:
        open_book(image, lines=size >= 64)
        knight(image, big * 0.5, big * 0.70, big * 0.56, outline=True, shadow=size >= 48)
    else:
        knight(image, big * 0.52, big * 0.90, big * 0.80, shadow=False, solid=True)
    return image.resize((size, size), Image.LANCZOS)


def pgn_file_icon(size):
    big = size * SUPERSAMPLE
    detailed = size >= 48
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    left, right, top, bottom = 0.16 * big, 0.84 * big, 0.04 * big, 0.96 * big
    fold = 0.2 * big
    border = max(SUPERSAMPLE, big // 64)
    sheet = [(left, top), (right - fold, top), (right, top + fold), (right, bottom), (left, bottom)]
    draw.polygon(sheet, fill=WHITE, outline=PAPER_BORDER, width=border)
    draw.polygon([(right - fold, top), (right - fold, top + fold), (right, top + fold)],
                 fill=(225, 230, 238), outline=PAPER_BORDER, width=border)
    if detailed:
        band_top, band_bottom = 0.66 * big, 0.88 * big
        draw.rectangle((left + border, band_top, right - border, band_bottom), fill=BLUE_BOTTOM)
        font = ImageFont.load_default(size=round(0.17 * big))
        box = draw.textbbox((0, 0), "PGN", font=font, stroke_width=round(big * 0.008))
        draw.text(((left + right) / 2 - (box[0] + box[2]) / 2, (band_top + band_bottom) / 2 - (box[1] + box[3]) / 2),
                  "PGN", font=font, fill=WHITE, stroke_width=round(big * 0.008), stroke_fill=WHITE)
        knight(image, big * 0.5, big * 0.6, big * 0.42, outline=False, shadow=False, fill=BLUE_TOP)
    else:
        knight(image, big * 0.5, big * 0.86, big * 0.62, shadow=False, fill=BLUE_BOTTOM, solid=True)
    return image.resize((size, size), Image.LANCZOS)


def save_ico(path, render):
    images = [render(size) for size in SIZES]
    # O Pillow grava cada tamanho pedido a partir da maior imagem; append_images da a ele os
    # desenhos proprios de cada tamanho.
    images[-1].save(path, format="ICO", sizes=[(s, s) for s in SIZES], append_images=images[:-1])
    return images


def preview(path, program, document):
    """Folha com 16, 24, 32, 48 e 256 px dos dois icones, em fundo claro e escuro."""
    shown = [SIZES.index(size) for size in (16, 24, 32, 48, 256)]
    gap, row_height = 28, 256 + 40
    width = gap + 2 * sum(SIZES[i] + gap for i in shown) + gap
    sheet = Image.new("RGB", (width, 2 * row_height), (245, 246, 248))
    sheet.paste((32, 33, 36), (0, row_height, width, 2 * row_height))
    for row in range(2):
        x = gap
        for icons in (program, document):
            for index in shown:
                icon = icons[index]
                y = row * row_height + 20 + (256 - icon.height) // 2
                sheet.paste(icon, (x, y), icon)
                x += icon.width + gap
            x += gap
    sheet.save(path, optimize=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--preview", help="grava tambem uma folha PNG com os icones")
    options = parser.parse_args(argv)
    program = save_ico(os.path.join(ICON_DIR, "programa.ico"), program_icon)
    document = save_ico(os.path.join(ICON_DIR, "arquivo-pgn.ico"), pgn_file_icon)
    if options.preview:
        preview(options.preview, program, document)
    return 0


if __name__ == "__main__":
    sys.exit(main())
