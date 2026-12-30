# -*- coding: utf-8 -*-
"""Texturas de fundo da capa: um desenho discreto sobre a cor lisa da pagina.

Cada textura e um caminho so (poucos KB no SVG), numa cor solida vizinha a do fundo: sem
transparencia na impressao, e a medida de contraste ve a cor real atras do texto.
"""
import math

try:
    from .cover_base import HEIGHT, WIDTH, contrast, mix
except ImportError:
    from cover_base import HEIGHT, WIDTH, contrast, mix


def _horizontals(step):
    return "".join(f"M0,{y}H{WIDTH}" for y in range(step, HEIGHT, step))


def _verticals(step):
    return "".join(f"M{x},0V{HEIGHT}" for x in range(step, WIDTH, step))


def _diagonals(step, falling=True):
    """Linhas a 45 graus, ja cortadas na borda da folha."""
    parts = []
    for offset in range(-(HEIGHT // step) * step, WIDTH, step):
        x1, x2 = max(0, offset), min(WIDTH, HEIGHT + offset)
        a, b = (x1, x2) if falling else (WIDTH - x1, WIDTH - x2)
        parts.append(f"M{a},{x1 - offset}L{b},{x2 - offset}")
    return "".join(parts)


def _dots(step, radius):
    parts = []
    for row, y in enumerate(range(step // 2, HEIGHT, step)):
        for x in range(step // 2 if row % 2 else step, WIDTH, step):
            parts.append(f"M{x - radius},{y}a{radius},{radius} 0 1,0 {2 * radius},0a{radius},{radius} 0 1,0 -{2 * radius},0")
    return "".join(parts)


def _checks(square):
    rows, cols = math.ceil(HEIGHT / square), WIDTH // square
    return "".join(f"M{col * square},{row * square}h{square}v{square}h-{square}z"
                   for row in range(rows) for col in range(cols) if (row + col) % 2)


def _waves(step, half):
    """Linhas onduladas: arcos alternados de meia onda half."""
    line = "".join(f"q{half / 2:g},{-18 if index % 2 else 18} {half},0" for index in range(WIDTH // half))
    return "".join(f"M0,{y}{line}" for y in range(step, HEIGHT, step))


def _scales(radius):
    """Escamas: fileiras de semicirculos, uma deslocada em relacao a outra."""
    parts = []
    for row, y in enumerate(range(0, HEIGHT + radius, radius)):
        shift = radius if row % 2 else 0
        arcs = (WIDTH - 2 * shift) // (2 * radius)
        parts.append(f"M{shift},{y}" + f"a{radius},{radius} 0 0,0 {2 * radius},0" * arcs)
    return "".join(parts)


# id: (nome, preenchido, caminho)
TEXTURES = {
    "linhas": ("Linhas", False, lambda: _horizontals(24)),
    "diagonais": ("Diagonais", False, lambda: _diagonals(36)),
    "pontos": ("Pontos", True, lambda: _dots(48, 5)),
    "xadrez": ("Xadrez", True, lambda: _checks(75)),
    "grade": ("Grade", False, lambda: _horizontals(50) + _verticals(50)),
    "losangos": ("Losangos", False, lambda: _diagonals(80) + _diagonals(80, falling=False)),
    "ondas": ("Ondas", False, lambda: _waves(40, 60)),
    "escamas": ("Escamas", False, lambda: _scales(50)),
}


def texture_color(fill, text_colors):
    """Cor da textura: a mais visivel que deixa todo texto da pagina com contraste AA.

    Primeiro puxando para a cor do texto; se o contraste nao tem folga, para o lado oposto (clareia
    o fundo claro, escurece o escuro)."""
    away = "#FFFFFF" if contrast(fill, "#000000") > contrast(fill, "#FFFFFF") else "#000000"
    candidates = [mix(fill, text_colors[0], weight) for weight in (0.14, 0.11, 0.08)] + [mix(fill, away, 0.45)]
    for color in candidates:
        if min(contrast(text, color) for text in text_colors) >= 4.5:
            return color
    return candidates[-1]


def texture_markup(texture_id, fill, text_colors):
    """Marcacao SVG da textura sobre fill; vazio sem textura ou com id desconhecido."""
    if texture_id not in TEXTURES:
        return ""
    _name, filled, path = TEXTURES[texture_id]
    color = texture_color(fill, text_colors)
    paint = f'fill="{color}"' if filled else f'fill="none" stroke="{color}" stroke-width="3"'
    return f'<path d="{path()}" {paint}/>'
