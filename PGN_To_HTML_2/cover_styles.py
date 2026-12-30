# -*- coding: utf-8 -*-
"""Estilos de capa de 2026-12-30: geometricos, classicos, cenas do jogo e molduras de foto.

Cada draw_* recebe a Canvas de cover.py (c) e desenha a capa inteira; STYLES entra no fim de
cover.LAYOUTS. Regras: nada passa da borda esquerda (na capa completa ela encosta na lombada), as
cores vem da paleta (mix para tons intermediarios, sem transparencia) e o texto fica sempre sobre
uma cor lisa.
"""
import html
import math

try:
    from .cover_base import (
        HEIGHT, INNER, MARGIN, WIDTH, Layout, circle, diagram, draw_behind, legible_on, mask, mix,
        polygon, rotated_piece, text_above, text_below, title_below,
    )
except ImportError:
    from cover_base import (
        HEIGHT, INNER, MARGIN, WIDTH, Layout, circle, diagram, draw_behind, legible_on, mask, mix,
        polygon, rotated_piece, text_above, text_below, title_below,
    )

CENTER = WIDTH / 2


def _path(c, data, fill="none", stroke=None, width=0):
    line = f' stroke="{stroke}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"' if stroke else ""
    c.add(f'<path d="{data}" fill="{fill}"{line}/>')


def _centered_piece(c, symbol, cx, cy, size, fill, detail=None):
    c.piece(symbol, cx - size / 2, cy - size / 2, size, fill, detail)


def _shades(c, count):
    """count tons do fundo ao destaque, do mais claro ao cheio."""
    return [mix(c.p.bg, c.p.accent, (index + 1) / count) for index in range(count)]


# ----------------------------------------------------------------- geometricos

# Ladrilhos: 1 a 4 = quarto de circulo com o centro num canto; o = circulo; k n r = peca; . = vazio
BAUHAUS = ("1o2k4", "r31.2", "4n2o3")


def _quarter(c, x, y, size, corner, fill):
    """Quarto de circulo que enche o ladrilho; corner 1 a 4: canto do centro, em sentido horario."""
    cx, cy, dx, dy = {"1": (x, y, 1, 1), "2": (x + size, y, -1, 1), "3": (x + size, y + size, -1, -1),
                      "4": (x, y + size, 1, -1)}[corner]
    sweep = 1 if dx * dy > 0 else 0
    _path(c, f"M{cx},{cy} L{cx + dx * size},{cy} A{size},{size} 0 0,{sweep} {cx},{cy + dy * size} Z", fill)


def draw_bauhaus(c):
    """Mural de ladrilhos: quartos de circulo, circulos e pecas."""
    p = c.p
    c.page(p.bg)
    size = 240
    for row, line in enumerate(BAUHAUS):
        for col, code in enumerate(line):
            x, y, strong = col * size, row * size, (row + col) % 2 == 0
            ground, ink = (p.accent, p.on_accent) if strong else (mix(p.bg, p.accent, 0.22), p.fg)
            c.rect(x, y, size, size, ground)
            if code in "1234":
                _quarter(c, x, y, size, code, ink)
            elif code == "o":
                circle(c, x + size / 2, y + size / 2, size * 0.34, ink)
            elif code != ".":
                _centered_piece(c, code, x + size / 2, y + size / 2, size * 0.8, ink, ground)
    title_below(c, 3 * size + 90, align="left")


def draw_alvo(c):
    """Circulos concentricos com um peao no centro."""
    p = c.p
    c.page(p.bg)
    for index, tone in enumerate((0.16, 1, 0, 1, 0)):
        circle(c, CENTER, 480, 390 - index * 62, mix(p.bg, p.accent, tone))
    _centered_piece(c, "p", CENTER, 476, 210, p.fg, p.bg)
    title_below(c, 940)


def draw_suico(c):
    """Cartaz suico: texto no alto, a esquerda, e um disco enorme com o bispo."""
    p = c.p
    c.page(p.bg)
    top = text_above(c, 120, align="left", size=132)
    if c.text.publisher:
        top = c.publisher(MARGIN, top + 36, INNER, p.muted, size=30, align="left")
    radius = 410
    cx, cy = WIDTH - radius - 20, max(1240, top + radius + 40)
    circle(c, cx, cy, radius, p.accent)
    _centered_piece(c, "b", cx, cy - 10, 560, p.on_accent, p.accent)


def draw_triangulos(c):
    """Mosaico de triangulos em tons do destaque (sempre o mesmo desenho)."""
    p = c.p
    c.page(p.bg)
    tones, size = _shades(c, 5), 150
    for row in range(5):
        for col in range(8):
            x, y = col * size, row * size
            corners = [(x, y), (x + size, y), (x + size, y + size), (x, y + size)]
            if (row + col) % 2:
                corners = corners[1:] + corners[:1]
            for half, points in enumerate((corners[:3], [corners[0], corners[2], corners[3]])):
                polygon(c, points, tones[(col * 7 + row * 11 + half * 3 + col * row) % 5])
    c.rect(0, 5 * size, WIDTH, 10, p.fg)
    title_below(c, 5 * size + 90)


def draw_ondas(c):
    """Ondas em camadas no pe da pagina e um cavalo na crista."""
    p = c.p
    c.page(p.bg)
    top = max(1130, text_above(c) + 270)
    _centered_piece(c, "n", 820, top - 100, 300, p.fg, p.bg)
    for index, tone in enumerate(_shades(c, 4)):
        y, height = top + index * 110, 74
        curve = "".join(f" q{WIDTH / 8:g},{-height if (half + index) % 2 else height} {WIDTH / 4:g},0" for half in range(4))
        _path(c, f"M0,{y}{curve} V{HEIGHT} H0 Z", tone)
    if c.text.publisher:
        c.publisher(MARGIN, HEIGHT - 100, INNER, p.on_accent, size=30)


def draw_divisas(c):
    """Faixas em V (divisas militares) e a coroa da dama."""
    p = c.p
    c.page(p.bg)
    tones = _shades(c, 5)
    for index, tone in enumerate(tones):
        y = index * 100
        polygon(c, [(0, y), (CENTER, y + 260), (WIDTH, y), (WIDTH, y + 72), (CENTER, y + 332), (0, y + 72)], tone)
    _centered_piece(c, "q", CENTER, 150, 230, p.fg, p.bg)
    title_below(c, 860)


def _cube(c, cx, cy, side, faces):
    """Cubo em projecao isometrica; o que passaria das bordas da folha e cortado (x limitado a 0..WIDTH)."""
    half = side * math.sqrt(3) / 2
    top, left, right = faces

    def face(points, fill):
        polygon(c, [(min(max(x, 0), WIDTH), y) for x, y in points], fill)

    face([(cx, cy - side), (cx + half, cy - side / 2), (cx, cy), (cx - half, cy - side / 2)], top)
    face([(cx - half, cy - side / 2), (cx, cy), (cx, cy + side), (cx - half, cy + side / 2)], left)
    face([(cx + half, cy - side / 2), (cx, cy), (cx, cy + side), (cx + half, cy + side / 2)], right)


def draw_cubos(c):
    """Parede de cubos em ilusao de profundidade, com um rei sobre um deles."""
    p = c.p
    c.page(p.bg)
    side = WIDTH / (6 * math.sqrt(3))
    faces = (mix(p.bg, p.accent, 0.18), p.accent, mix(p.bg, p.accent, 0.58))
    for row in range(5):
        shift = 0.5 if row % 2 == 0 else 0
        for col in range(7):
            _cube(c, (col + shift) * WIDTH / 6, row * side * 1.5 + side * 0.5, side, faces)
    title_below(c, 5 * side * 1.5 + 90, align="left")


def draw_espiral(c):
    """As pecas numa espiral, do peao ao rei, cada vez maiores."""
    p = c.p
    c.page(p.bg)
    cx, cy = CENTER, 470
    symbols = "ppppnnbbrrqk"
    for index, symbol in enumerate(symbols):
        angle, radius = 1.55 + index * 0.62, 70 + index * 21
        size = 72 + index * 13
        x, y = cx + radius * 1.45 * math.cos(angle), cy + radius * math.sin(angle)
        _centered_piece(c, symbol, x, y, size, p.accent if symbol != "k" else p.fg, p.bg)
    title_below(c, 930)


# ----------------------------------------------------------------- classicos


def _flourish(c, x, y, flip_x, flip_y, color):
    """Voluta de canto, espelhada para cada um dos quatro cantos."""
    c.add(f'<g transform="translate({x},{y}) scale({flip_x},{flip_y})">')
    _path(c, "M0,250 C0,110 110,0 250,0", stroke=color, width=7)
    _path(c, "M26,250 C26,130 130,26 250,26", stroke=color, width=3)
    _path(c, "M70,190 C40,120 120,40 190,70 C230,90 215,140 175,135 C145,130 150,95 175,100", stroke=color, width=5)
    _path(c, "M70,190 C90,230 140,215 135,175 C130,145 95,150 100,175", stroke=color, width=5)
    circle(c, 60, 60, 10, color)
    c.add("</g>")


def _diamond_rule(c, y, half, color):
    """Filete com um losango no meio."""
    c.line(CENTER - half, y, CENTER - 34, y, color, 4)
    c.line(CENTER + 34, y, CENTER + half, y, color, 4)
    polygon(c, [(CENTER, y - 18), (CENTER + 18, y), (CENTER, y + 18), (CENTER - 18, y)], color)


def draw_volutas(c):
    """Pagina de rosto antiga: volutas nos cantos e filetes com losango."""
    p = c.p
    c.bottom_limit = HEIGHT - 130
    c.page(p.bg)
    for x, y, flip_x, flip_y in ((60, 60, 1, 1), (WIDTH - 60, 60, -1, 1), (60, HEIGHT - 60, 1, -1),
                                 (WIDTH - 60, HEIGHT - 60, -1, -1)):
        _flourish(c, x, y, flip_x, flip_y, p.accent)
    for y in (60, HEIGHT - 60):
        c.line(330, y, WIDTH - 330, y, p.accent, 7)
    for x in (60, WIDTH - 60):
        c.line(x, 330, x, HEIGHT - 330, p.accent, 7)
    x, width = MARGIN + 60, INNER - 120
    _centered_piece(c, "q", CENTER, 320, 170, p.accent, p.bg)
    _diamond_rule(c, 450, 230, p.accent)
    y = c.title(x, 520, width, p.fg, size=124, max_lines=4)
    y = c.subtitle(x, y + 30, width, p.muted, size=46)
    _diamond_rule(c, y + 60, 230, p.accent)
    y = c.author(x, max(1290, y + 120), width, p.fg, size=54)
    if c.text.publisher:
        c.publisher(x, max(y + 40, HEIGHT - 240), width, p.muted, size=30)


def draw_etiqueta(c):
    """Livro de capa dura com etiqueta colada: titulo no papel, cavalo gravado embaixo."""
    p = c.p
    c.page(p.accent)
    c.frame(44, 44, WIDTH - 88, HEIGHT - 88, mix(p.accent, p.on_accent, 0.45), 3)
    x, width, top = 200, WIDTH - 400, 240
    start = len(c.parts)
    y = c.title(x, top + 90, width, p.fg, size=112, max_lines=4)
    y = c.subtitle(x, y + 26, width, p.muted, size=42)
    y = c.author(x, y + 60, width, p.fg, size=48)
    bottom = max(y + 80, 900)

    def label():
        c.rect(x - 70, top, width + 140, bottom - top, p.bg)
        c.frame(x - 48, top + 22, width + 96, bottom - top - 44, p.accent, 5)
        c.frame(x - 36, top + 34, width + 72, bottom - top - 68, p.accent, 2)

    draw_behind(c, start, label)
    size = min(330, HEIGHT - 260 - bottom)
    _centered_piece(c, "n", CENTER, (bottom + HEIGHT - 170) / 2, size, p.on_accent, p.accent)
    if c.text.publisher:
        c.publisher(MARGIN, HEIGHT - 140, INNER, p.on_accent, size=30)


def draw_encadernacao(c):
    """Meia encadernacao: lombo e cantoneiras na cor de destaque."""
    p = c.p
    c.page(p.bg)
    spine, corner = 230, 250
    edge = mix(p.accent, p.fg if p.fg != p.accent else p.bg, 0.45)
    c.rect(0, 0, spine, HEIGHT, p.accent)
    for y in (180, 520, 1160, 1500):
        c.rect(0, y, spine, 26, edge)
    c.rect(spine, 0, 8, HEIGHT, edge)
    for y, inner in ((0, corner), (HEIGHT, HEIGHT - corner)):
        polygon(c, [(WIDTH, y), (WIDTH - corner, y), (WIDTH, inner)], p.accent)
        c.line(WIDTH - corner - 14, y, WIDTH, inner + (14 if y == 0 else -14), edge, 6)
    _centered_piece(c, "r", spine / 2, 853, 170, p.on_accent, p.accent)
    left, width = spine + 90, WIDTH - spine - 90 - MARGIN
    y = c.title(left, 330, width, p.fg, size=126, align="left")
    y = c.subtitle(left, y + 30, width, p.muted, size=46, align="left")
    y = c.author(left, max(y + 70, 1180), width, p.fg, size=54, align="left")
    if c.text.publisher:
        c.publisher(left, max(y + 40, HEIGHT - 150), width - 170, p.muted, size=30, align="left")


def draw_brasao(c):
    """Escudo esquartelado com rei, torre, cavalo e dama."""
    p = c.p
    c.page(p.bg)
    left, top, half, mid, tip = 350, 130, 250, 400, 780
    soft = mix(p.bg, p.accent, 0.16)
    c.rect(left, top, half, mid - top, p.accent)
    c.rect(left + half, top, half, mid - top, soft)
    _path(c, f"M{left},{mid} H{CENTER} V{tip} C{left + 90},{tip - 80} {left},{tip - 190} {left},{mid} Z", soft)
    _path(c, f"M{left + 2 * half},{mid} H{CENTER} V{tip} C{left + 2 * half - 90},{tip - 80} {left + 2 * half},{tip - 190} "
             f"{left + 2 * half},{mid} Z", p.accent)
    _path(c, f"M{left},{top} H{left + 2 * half} V{mid} C{left + 2 * half},{tip - 190} {left + 2 * half - 90},{tip - 80} "
             f"{CENTER},{tip} C{left + 90},{tip - 80} {left},{tip - 190} {left},{mid} Z", stroke=p.fg, width=10)
    for symbol, cx, cy, strong in (("k", 475, 268, True), ("r", 725, 268, False), ("n", 490, 520, False),
                                   ("q", 710, 520, True)):
        _centered_piece(c, symbol, cx, cy, 190, p.on_accent if strong else p.fg, p.accent if strong else soft)
    title_below(c, tip + 90)


def draw_portal(c):
    """Arco de pedras com o rei a porta."""
    p = c.p
    c.page(p.bg)
    cx, cy, inner, outer, base = CENTER, 440, 210, 310, 790
    stones, tones = 9, (p.accent, mix(p.bg, p.accent, 0.7))
    for index in range(stones):
        a, b = math.pi * index / stones, math.pi * (index + 1) / stones
        polygon(c, [(cx - radius * math.cos(t), cy - radius * math.sin(t))
                    for radius, t in ((inner, a), (outer, a), (outer, (a + b) / 2), (outer, b), (inner, b))],
                tones[index % 2])
    for side in (-1, 1):
        for index in range(4):
            height = (base - cy) / 4
            c.rect(cx + side * (inner + outer) / 2 - 50, cy + index * height, 100, height, tones[(index + 1) % 2])
    door = mix(p.bg, p.accent, 0.14)
    _path(c, f"M{cx - inner},{base} V{cy} A{inner},{inner} 0 0,1 {cx + inner},{cy} V{base} Z", door)
    c.piece("k", cx - 165, base - 320, 330, p.fg, door)
    c.rect(cx - outer - 40, base, 2 * outer + 80, 24, p.accent)
    title_below(c, base + 90)


def draw_baralho(c):
    """Carta de baralho: rei em cima, rei de cabeca para baixo, texto no meio."""
    p = c.p
    c.bottom_limit = HEIGHT - 470
    c.page(p.accent)
    c.rect(50, 50, WIDTH - 100, HEIGHT - 100, p.bg, rx=50)
    c.rect(78, 78, WIDTH - 156, HEIGHT - 156, "none", stroke=p.accent, stroke_width=5, rx=34)
    c.piece("k", 115, 110, 120, p.accent, p.bg)
    rotated_piece(c, "k", WIDTH - 175, HEIGHT - 170, 120, 180, p.accent, p.bg)
    _centered_piece(c, "k", CENTER, 295, 300, p.fg, p.bg)
    rotated_piece(c, "k", CENTER, HEIGHT - 295, 300, 180, p.fg, p.bg)
    x, width = 160, WIDTH - 320
    y = c.title(x, 510, width, p.fg, size=120, max_lines=3)
    y = c.subtitle(x, y + 24, width, p.muted, size=42)
    y = c.author(x, max(y + 44, 960), width, p.fg, size=50)
    if c.text.publisher:
        c.publisher(x, max(y + 30, 1130), width, p.muted, size=28)


def draw_selo(c):
    """Selo de correio com o cavalo, picotado, e o carimbo por cima."""
    p = c.p
    c.page(p.accent)
    left, top, width, height, hole = 330, 130, 540, 660, 15
    c.rect(left, top, width, height, p.bg)
    for index in range(round(width / 45) + 1):
        for y in (top, top + height):
            circle(c, left + index * 45, y, hole, p.accent)
    for index in range(round(height / 44) + 1):
        for x in (left, left + width):
            circle(c, x, top + index * 44, hole, p.accent)
    soft = mix(p.bg, p.accent, 0.2)
    c.rect(left + 50, top + 50, width - 100, height - 100, soft)
    c.frame(left + 50, top + 50, width - 100, height - 100, p.fg, 4)
    _centered_piece(c, "n", CENTER, top + height / 2, 400, p.fg, soft)
    mark = mix(p.accent, p.fg if p.on_accent != p.fg else p.bg, 0.55)
    for radius in (120, 92):
        circle(c, left + width - 10, top + height - 60, radius, "none", mark, 6)
    title_below(c, top + height + 90, colors=(p.on_accent, p.on_accent))


# ----------------------------------------------------------------- cenas do jogo


def draw_sombra(c):
    """O peao que projeta a sombra de um rei."""
    p = c.p
    c.page(p.bg)
    floor = max(1290, text_above(c) + 470)
    shade = mix(p.bg, p.accent, 0.26)
    c.piece("k", 420, floor - 616, 700, shade, shade)
    c.rect(0, floor, WIDTH, HEIGHT - floor, p.accent)
    c.piece("p", 170, floor - 246, 280, p.fg, p.bg)
    if c.text.publisher:
        c.publisher(MARGIN, HEIGHT - 130, INNER, p.on_accent, size=30)


def draw_reflexo(c):
    """Um peao na beira da agua e, no reflexo, a dama que ele quer ser."""
    p = c.p
    c.page(p.bg)
    size = 330
    line = max(1110, text_above(c) + size + 10)
    water = mix(p.bg, p.accent, 0.16)
    c.rect(0, line, WIDTH, HEIGHT - line, water)
    c.piece("p", CENTER - size / 2, line - size * 0.89, size, p.fg, p.bg)
    c.add(f'<g transform="translate(0,{2 * line:.1f}) scale(1,-1)">')
    c.piece("q", CENTER - size / 2, line - size * 0.89, size, mix(p.bg, p.accent, 0.75), water)
    c.add("</g>")
    for index in range(6):
        c.rect(CENTER - 220, line + 40 + index * 44, 440, 5 + index, water)  # ondulacao: cortes no reflexo
    c.rect(0, line - 3, WIDTH, 6, p.accent)
    if c.text.publisher:
        soft = legible_on(water, (p.muted, p.fg))
        c.publisher(MARGIN, HEIGHT - 110, INNER, soft, size=30)


def draw_holofote(c):
    """O rei sozinho sob um holofote."""
    p = c.p
    c.page(p.bg)
    beam, floor = mix(p.bg, p.accent, 0.2), 740
    polygon(c, [(CENTER - 46, 0), (CENTER + 46, 0), (CENTER + 330, floor), (CENTER - 330, floor)], beam)
    c.add(f'<ellipse cx="{CENTER}" cy="{floor}" rx="330" ry="62" fill="{p.accent}"/>')
    c.piece("k", CENTER - 190, floor - 352, 380, p.fg, beam)
    c.rect(CENTER - 70, 0, 140, 36, p.fg)
    title_below(c, floor + 130)


def draw_evolucao(c):
    """Do peao ao rei: a fila cresce da esquerda para a direita."""
    p = c.p
    c.page(p.bg)
    floor = max(1330, text_above(c, align="left") + 330)
    x = 50
    for index, symbol in enumerate("pnbrqk"):
        size = 130 + index * 28
        tone = p.accent if symbol != "k" else p.fg
        c.piece(symbol, x, floor - size * 0.885, size, tone, p.bg)
        x += size * 0.89
    c.rect(0, floor, WIDTH, HEIGHT - floor, p.accent)
    if c.text.publisher:
        c.publisher(MARGIN, HEIGHT - 130, INNER, p.on_accent, size=30, align="left")


ADVANTAGE = (0, 0.1, 0.05, 0.25, 0.15, -0.1, -0.35, -0.3, -0.55, -0.2, 0.1, 0.05, 0.4, 0.35, 0.6, 0.5, 0.85, 1)


def draw_avaliacao(c):
    """Grafico da vantagem lance a lance, como o do motor."""
    p = c.p
    c.page(p.bg)
    left, top, width, height = MARGIN, 130, INNER, 620
    middle = top + height / 2
    soft = mix(p.bg, p.accent, 0.12)
    c.rect(left, top, width, height, soft)
    for index in range(1, 6):
        c.line(left, top + index * height / 6, left + width, top + index * height / 6, p.bg, 4)
    step = width / (len(ADVANTAGE) - 1)
    points = [(left + index * step, middle - value * height * 0.44) for index, value in enumerate(ADVANTAGE)]
    polygon(c, [(left, middle), *points, (left + width, middle)], mix(p.bg, p.accent, 0.45))
    _path(c, "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in points), stroke=p.accent, width=10)
    c.line(left, middle, left + width, middle, p.fg, 4)
    end_x, end_y = points[-1]
    circle(c, end_x, end_y, 20, p.fg)
    _centered_piece(c, "k", left + 110, top + 110, 150, p.fg, soft)
    title_below(c, top + height + 90, align="left")


SCORESHEET = ("e4 e5", "f4 exf4", "Bc4 Dh4+", "Rf1 b5", "Bxb5 Cf6", "Cf3 Dh6", "d3 Ch5", "Ch4 Dg5", "Cf5 c6",
              "g4 Cf6", "Tg1 cxb5", "h4 Dg6", "h5 Dg5", "Df3 Cg8")  # a Imortal, Anderssen x Kieseritzky


def draw_planilha(c):
    """Planilha de anotacao com os lances da Imortal."""
    p = c.p
    c.page(p.bg)
    top, step = max(900, text_above(c, align="left") + 80), 62
    bottom = HEIGHT - 190
    rows = min(len(SCORESHEET), int((bottom - top) // step) - 1)
    soft = mix(p.bg, p.accent, 0.13)
    c.rect(MARGIN, top, INNER, step, p.accent)

    def cell(x, y, content, color):
        c.add(f'<text x="{x}" y="{y + 43}" font-family="{c.t.body_family}" font-size="36" fill="{color}">'
              f"{html.escape(content)}</text>")

    cell(330, top, "Brancas", p.on_accent)
    cell(770, top, "Pretas", p.on_accent)
    ink = legible_on(soft, (p.fg, p.muted))
    for index in range(rows):
        y = top + (index + 1) * step
        if index % 2:
            c.rect(MARGIN, y, INNER, step, soft)
        for x, content in zip((150, 330, 770), (f"{index + 1}.", *SCORESHEET[index].split()), strict=True):
            cell(x, y, content, ink)
    end = top + (rows + 1) * step
    for x in (MARGIN, 290, 730, WIDTH - MARGIN):
        c.line(x, top, x, end, p.accent, 3)
    c.line(MARGIN, end, WIDTH - MARGIN, end, p.accent, 3)
    if c.text.publisher:
        c.publisher(MARGIN, HEIGHT - 120, INNER, p.muted, size=30, align="left")


def _news_column(c, x, top, bottom, width, color):
    """Coluna de texto fingido: linhas cinzentas, com paragrafos."""
    for index in range(int((bottom - top) // 26)):
        last = index % 7 == 6
        c.rect(x, top + index * 26, width * (0.55 if last else 1), 10, color)


def draw_jornal(c):
    """Primeira pagina de jornal: o titulo e a manchete, o diagrama e a foto do dia."""
    p = c.p
    c.page(p.bg)
    c.rect(MARGIN, 90, INNER, 10, p.fg)
    c.rect(MARGIN, 108, INNER, 3, p.fg)
    y = c.title(MARGIN, 150, INNER, p.fg, size=140, max_lines=3)
    y = c.subtitle(MARGIN, y + 24, INNER, p.muted, size=46)
    y = c.author(MARGIN, y + 34, INNER, p.fg, size=46)
    c.rect(MARGIN, y + 30, INNER, 3, p.fg)
    c.rect(MARGIN, y + 40, INNER, 10, p.fg)
    top, bottom = y + 90, HEIGHT - 160
    square = min(70, (bottom - top - 60) / 8)
    board = 8 * square
    left = CENTER - board / 2
    ink = mix(p.bg, p.fg, 0.28)
    c.rect(left - 8, top - 8, board + 16, board + 16, p.accent)
    diagram(c, left, top, square)
    side = left - 40 - MARGIN
    _news_column(c, MARGIN, top, bottom, side, ink)
    _news_column(c, WIDTH - MARGIN - side, top, bottom, side, ink)
    for x in (left - 8, CENTER + 14):
        _news_column(c, x, top + board + 40, bottom, board / 2 - 6, ink)
    if c.text.publisher:
        c.publisher(MARGIN, HEIGHT - 110, INNER, p.muted, size=28)


def draw_diagrama_grande(c):
    """O diagrama quase da largura da folha, sobre a cor de destaque."""
    p = c.p
    c.page(p.accent)
    y = c.title(MARGIN, 90, INNER, p.on_accent, size=112, max_lines=2, align="left")
    y = c.subtitle(MARGIN, y + 20, INNER, p.on_accent, size=40, align="left")
    y = c.author(MARGIN, y + 34, INNER, p.on_accent, size=46, align="left")
    if c.text.publisher:
        y = c.publisher(MARGIN, y + 24, INNER, p.on_accent, size=26, align="left")
    square = min(125, (HEIGHT - 80 - y - 50) / 8)
    left, top = CENTER - 4 * square, HEIGHT - 80 - 8 * square
    c.rect(left - 14, top - 14, 8 * square + 28, 8 * square + 28, p.on_accent)
    diagram(c, left, top, square)


def draw_rosacea(c):
    """Doze peoes em roda em torno do rei."""
    p = c.p
    c.page(p.bg)
    cx, cy, radius = CENTER, 470, 305
    circle(c, cx, cy, radius + 72, "none", p.accent, 6)
    circle(c, cx, cy, radius - 82, mix(p.bg, p.accent, 0.16), p.accent, 6)
    for index in range(12):
        angle = index * 30
        x, y = cx + radius * math.sin(math.radians(angle)), cy - radius * math.cos(math.radians(angle))
        rotated_piece(c, "p", x, y, 120, angle, p.accent, p.bg)
    _centered_piece(c, "k", cx, cy, 280, p.fg, mix(p.bg, p.accent, 0.16))
    title_below(c, 930)


def draw_frente_a_frente(c):
    """Os dois exercitos nas margens, como na posicao inicial vista de lado."""
    p = c.p
    c.page(p.bg)
    band, step = 250, HEIGHT / 8
    far = mix(p.bg, p.accent, 0.2)
    c.rect(0, 0, band, HEIGHT, p.accent)
    c.rect(WIDTH - band, 0, band, HEIGHT, far)
    for index, symbol in enumerate("rnbqkbnr"):
        cy = (index + 0.5) * step
        _centered_piece(c, symbol, 70, cy, 116, p.on_accent, p.accent)
        _centered_piece(c, "p", 185, cy, 96, p.on_accent, p.accent)
        _centered_piece(c, symbol, WIDTH - 70, cy, 116, p.fg, far)
        _centered_piece(c, "p", WIDTH - 185, cy, 96, p.fg, far)
    x, width = band + 40, WIDTH - 2 * band - 80
    y = c.title(x, 330, width, p.fg, size=118, max_lines=5)
    y = c.subtitle(x, y + 30, width, p.muted, size=42)
    c.rect(CENTER - 50, y + 46, 100, 6, p.accent)
    y = c.author(x, max(y + 100, 1180), width, p.fg, size=50)
    if c.text.publisher:
        c.publisher(x, max(y + 40, HEIGHT - 170), width, p.muted, size=28)


# Contorno do cavalo em pontos (x, y de 0 a 100): as estrelas da constelacao.
KNIGHT_STARS = ((30, 96), (34, 72), (48, 56), (42, 50), (26, 58), (14, 54), (16, 42), (30, 26), (36, 10), (46, 18),
                (64, 22), (78, 40), (84, 64), (84, 96))


def draw_constelacao(c):
    """O cavalo desenhado em estrelas ligadas por linhas."""
    p = c.p
    c.page(p.bg)
    left, top, size = 270, 100, 7
    faint = mix(p.bg, p.fg, 0.4)
    for index in range(70):  # ceu fixo: a mesma capa sempre
        x, y = (index * 397 + 61) % 1160 + 20, (index * 211 + 37) % 800 + 20
        circle(c, x, y, 2 + index % 3, faint)
    stars = [(left + x * size, top + y * size) for x, y in KNIGHT_STARS]
    _path(c, "M" + " L".join(f"{x},{y}" for x, y in stars) + " Z", stroke=p.accent, width=4)
    for index, (x, y) in enumerate(stars):
        circle(c, x, y, 13 if index % 3 == 0 else 9, p.fg)
    circle(c, left + 40 * size, top + 34 * size, 11, p.accent)  # o olho
    title_below(c, 880)


def draw_castelo(c):
    """Muralha com ameias ao luar."""
    p = c.p
    c.page(p.bg)
    top = max(1010, text_above(c, align="left") + 180)
    circle(c, 930, top - 20, 150, mix(p.bg, p.accent, 0.35))
    far, near = mix(p.bg, p.accent, 0.6), p.accent

    def tower(x, width, y, color):
        c.rect(x, y, width, HEIGHT - y, color)
        merlon = width / 5
        for index in (0, 2, 4):
            c.rect(x + index * merlon, y - merlon * 0.9, merlon, merlon, color)

    for x, width, y in ((90, 170, top + 110), (430, 200, top + 30), (820, 170, top + 130)):
        tower(x, width, y, far)
    for x, width, y in ((0, 240, top + 260), (300, 150, top + 330), (560, 280, top + 230), (960, 240, top + 290)):
        tower(x, width, y, near)
    c.rect(0, top + 355, WIDTH, HEIGHT - top - 355, near)
    _centered_piece(c, "r", 700, top + 350, 190, p.on_accent, near)
    if c.text.publisher:
        c.publisher(MARGIN, HEIGHT - 90, INNER, p.on_accent, size=28)


# ----------------------------------------------------------------- tipograficos


def _initial(title):
    """Primeira letra ou algarismo do titulo, maiuscula."""
    return next((char.upper() for char in title if char.isalnum()), "?")


def draw_capitular(c):
    """A inicial do titulo, enorme, dentro de um quadro como nas letras capitulares."""
    p = c.p
    c.page(p.bg)
    left, top, size = MARGIN, 120, 640
    c.rect(left, top, size, size, p.accent)
    c.frame(left + 24, top + 24, size - 48, size - 48, p.on_accent, 4)
    c.add(f'<text x="{left + size / 2}" y="{top + size * 0.79:.1f}" font-family="{c.title_family}" font-size="540" '
          f'font-weight="{c.t.title_weight}" fill="{p.on_accent}" text-anchor="middle">'
          f"{html.escape(_initial(c.text.title))}</text>")
    for index, symbol in enumerate("kqrbn"):
        c.piece(symbol, WIDTH - MARGIN - 116, top + index * 131, 116, p.accent, p.bg)
    title_below(c, top + size + 90, align="left")


def draw_faixas_titulo(c):
    """Cada linha do titulo numa faixa de lado a lado, em cores alternadas."""
    p = c.p
    c.page(p.bg)
    size, lines = c.fit_title(INNER, 190, 5)
    height, y = size * 1.5, 170
    for index, line in enumerate(lines):
        strong = index % 2 == 0
        c.rect(0, y, WIDTH, height, p.accent if strong else mix(p.bg, p.accent, 0.1))
        ink = p.on_accent if strong else legible_on(mix(p.bg, p.accent, 0.1), (p.fg,))
        c.text_lines([line], MARGIN, y + size * 0.27, INNER, size, ink, c.title_family, c.t.title_weight, c.t.italic,
                     "left")
        y += height
    text_below(c, y + 50, align="left", width=INNER - 260, min_author=1340)
    c.piece("n", WIDTH - MARGIN - 230, HEIGHT - 330, 230, p.accent, p.bg)


# ----------------------------------------------------------------- com a imagem do usuario


def _photo_text(c, top, align="center", min_author=1400):
    if c.show_text():
        title_below(c, top, align=align, size=108, min_author=min_author)


def draw_foto_arco(c):
    """Foto numa janela em arco."""
    p = c.p
    c.page(p.bg)
    x, y, w, h = 280, 110, 640, 830
    radius = w / 2
    c.image(x, y, w, h)
    arch = f"M{x},{y + h} V{y + radius} A{radius},{radius} 0 0,1 {x + w},{y + radius} V{y + h} Z"
    mask(c, (x, y, w, h), arch, p.bg)
    _path(c, f"M{x - 16},{y + h + 16} V{y + radius} A{radius + 16},{radius + 16} 0 0,1 {x + w + 16},{y + radius} "
             f"V{y + h + 16} Z", stroke=p.accent, width=8)
    _photo_text(c, y + h + 80)


def draw_foto_losango(c):
    """Foto num losango, com casas nos cantos."""
    p = c.p
    c.page(p.bg)
    x, y, size = 180, 80, 840
    half = size / 2
    c.image(x, y, size, size)
    mask(c, (x, y, size, size), f"M{x + half},{y} L{x + size},{y + half} L{x + half},{y + size} L{x},{y + half} Z", p.bg)
    grow = 22
    _path(c, f"M{x + half},{y - grow} L{x + size + grow},{y + half} L{x + half},{y + size + grow} "
             f"L{x - grow},{y + half} Z", stroke=p.accent, width=8)
    for cx, cy in ((x + 90, y + 90), (x + size - 90, y + 90), (x + 90, y + size - 90), (x + size - 90, y + size - 90)):
        polygon(c, [(cx, cy - 46), (cx + 46, cy), (cx, cy + 46), (cx - 46, cy)], p.accent)
    _photo_text(c, y + size + 70)


# As ultimas fileiras da foto em casas: # fica, . some.
PHOTO_SQUARES = ("###.####.#", "#.#.###.#.", ".#.#.#.#.#", "#...#.#...")


def draw_foto_xadrez(c):
    """Foto que se desfaz em casas de tabuleiro."""
    p = c.p
    c.page(p.bg)
    square, rows = 120, 8
    c.image(0, 0, WIDTH, rows * square)
    for row, cells in enumerate(PHOTO_SQUARES, start=rows - len(PHOTO_SQUARES)):
        for col, cell in enumerate(cells):
            if cell == ".":
                c.rect(col * square - 0.5, row * square - 0.5, square + 1, square + 1, p.bg)
    c.rect(0, rows * square - 1, WIDTH, 4, p.bg)
    _photo_text(c, rows * square + 40, align="left")


def draw_foto_cartao(c):
    """Foto na pagina inteira e um cartao com o texto."""
    p = c.p
    c.image(0, 0, WIDTH, HEIGHT)
    if not c.show_text():
        return
    x, width, top = 230, WIDTH - 460, 420
    start = len(c.parts)
    y = c.title(x, top + 80, width, p.fg, size=104, max_lines=4)
    y = c.subtitle(x, y + 24, width, p.muted, size=40)
    c.rect(CENTER - 60, y + 38, 120, 6, p.accent)
    y = c.author(x, y + 80, width, p.fg, size=48)
    if c.text.publisher:
        y = c.publisher(x, y + 50, width, p.muted, size=28)
    bottom = max(y + 80, 1080)

    def card():
        c.rect(x - 80, top, width + 160, bottom - top, p.bg)
        c.frame(x - 58, top + 22, width + 116, bottom - top - 44, p.accent, 5)

    draw_behind(c, start, card)


def draw_foto_polaroid(c):
    """Foto instantanea, um pouco torta, sobre a mesa."""
    p = c.p
    c.page(p.accent)
    c.add(f'<g transform="translate({CENTER},505) rotate(-4)">')
    c.rect(-368, -398, 760, 850, mix(p.accent, "#000000", 0.35))
    c.rect(-380, -410, 760, 850, "#FFFFFF")
    c.image(-330, -360, 660, 660)
    c.add("</g>")
    if c.show_text():
        title_below(c, 1010, size=108, min_author=1400, colors=(p.on_accent, p.on_accent))


def draw_foto_tiras(c):
    """Uma foto so, vista por quatro tiras desencontradas."""
    p = c.p
    c.page(p.bg)
    left, top, width, height, gap = MARGIN, 90, INNER, 860, 24
    c.image(left, top, width, height)
    strip = (width - 3 * gap) / 4
    for index, (up, down) in enumerate(((0, 120), (90, 30), (30, 90), (120, 0))):
        x = left + index * (strip + gap)
        c.rect(x - 2, top - 2, strip + 4, up + 2, p.bg)
        c.rect(x - 2, top + height - down, strip + 4, down + 2, p.bg)
        if index:
            c.rect(x - gap, top - 2, gap, height + 4, p.bg)
        c.rect(x, top + height - down + 12, strip, 8, p.accent)
    _photo_text(c, top + height + 70, align="left")


def draw_foto_curva(c):
    """Foto no alto com a base em curva."""
    p = c.p
    c.page(p.bg)
    edge = 960
    c.image(0, 0, WIDTH, edge)
    _path(c, f"M0,{edge - 210} Q{CENTER},{edge + 180} {WIDTH},{edge - 210} V{edge + 30} H0 Z", p.accent)
    _path(c, f"M0,{edge - 180} Q{CENTER},{edge + 210} {WIDTH},{edge - 180} V{edge + 60} H0 Z", p.bg)
    _photo_text(c, edge + 60)


STYLES = (
    Layout("bauhaus", "Mural de formas", draw_bauhaus, category="geometricos"),
    Layout("alvo", "Círculos concêntricos", draw_alvo, category="geometricos"),
    Layout("suico", "Cartaz suíço", draw_suico, category="modernos"),
    Layout("triangulos", "Mosaico de triângulos", draw_triangulos, category="geometricos"),
    Layout("ondas", "Ondas", draw_ondas, category="geometricos"),
    Layout("divisas", "Faixas em V", draw_divisas, category="geometricos"),
    Layout("cubos", "Parede de cubos", draw_cubos, category="geometricos"),
    Layout("espiral", "Espiral de peças", draw_espiral, category="pecas"),
    Layout("volutas", "Volutas nos cantos", draw_volutas, category="classicos"),
    Layout("etiqueta", "Etiqueta em capa dura", draw_etiqueta, category="classicos"),
    Layout("encadernacao", "Meia encadernação", draw_encadernacao, category="classicos"),
    Layout("brasao", "Brasão", draw_brasao, category="classicos"),
    Layout("portal", "Portal do rei", draw_portal, category="classicos"),
    Layout("baralho", "Carta de baralho", draw_baralho, category="classicos"),
    Layout("selo", "Selo de correio", draw_selo, category="classicos"),
    Layout("sombra", "Sombra de rei", draw_sombra, category="temas"),
    Layout("reflexo", "Reflexo na água", draw_reflexo, category="temas"),
    Layout("holofote", "Rei sob o holofote", draw_holofote, category="temas"),
    Layout("evolucao", "Do peão ao rei", draw_evolucao, category="pecas"),
    Layout("avaliacao", "Gráfico de vantagem", draw_avaliacao, category="temas"),
    Layout("planilha", "Planilha de anotação", draw_planilha, category="temas"),
    Layout("jornal", "Primeira página", draw_jornal, category="temas", uses_position=True),
    Layout("diagrama-grande", "Diagrama grande", draw_diagrama_grande, category="tabuleiro", uses_position=True),
    Layout("rosacea", "Roda de peões", draw_rosacea, category="pecas"),
    Layout("frente-a-frente", "Exércitos frente a frente", draw_frente_a_frente, category="pecas"),
    Layout("constelacao", "Constelação do cavalo", draw_constelacao, category="temas"),
    Layout("castelo", "Muralha ao luar", draw_castelo, category="temas"),
    Layout("capitular", "Letra capitular", draw_capitular, category="modernos"),
    Layout("faixas-titulo", "Título em faixas", draw_faixas_titulo, category="modernos"),
    Layout("foto-arco", "Foto em arco", draw_foto_arco, uses_image=True, category="imagem"),
    Layout("foto-losango", "Foto em losango", draw_foto_losango, uses_image=True, category="imagem"),
    Layout("foto-xadrez", "Foto em casas", draw_foto_xadrez, uses_image=True, category="imagem"),
    Layout("foto-cartao", "Foto com cartão", draw_foto_cartao, uses_image=True, category="imagem"),
    Layout("foto-polaroid", "Foto instantânea", draw_foto_polaroid, uses_image=True, category="imagem"),
    Layout("foto-tiras", "Foto em tiras", draw_foto_tiras, uses_image=True, category="imagem"),
    Layout("foto-curva", "Foto com base curva", draw_foto_curva, uses_image=True, category="imagem"),
)
