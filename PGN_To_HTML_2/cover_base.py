# -*- coding: utf-8 -*-
"""Base das capas: medidas da folha, cores, paletas, tipografias, pecas e formas simples.

Sem Qt e sem depender de cover.py: os estilos (cover.py e cover_styles.py) usam daqui.
"""
import re
from dataclasses import dataclass

import chess
import chess.svg

WIDTH, HEIGHT = 1200, 1697  # proporcao do A4 (1:raiz de 2): a capa ocupa a folha inteira
DY = HEIGHT - 1800  # os layouts nasceram em 1200 x 1800; o que fica no pe da pagina sobe DY
BOTTOM_LIMIT = HEIGHT - 24  # nenhum texto passa daqui (pe da folha)
MARGIN = 100
INNER = WIDTH - 2 * MARGIN


# ----------------------------------------------------------------- dados


@dataclass(frozen=True)
class Palette:
    id: str
    name: str
    bg: str  # fundo
    fg: str  # texto sobre o fundo (contraste AA)
    accent: str  # faixas, blocos, molduras
    on_accent: str  # texto sobre accent (contraste AA)
    light: str  # casa clara (decorativa)
    dark: str  # casa escura (decorativa)
    muted: str  # subtitulo e editora sobre o fundo (contraste AA)


@dataclass(frozen=True)
class TypePair:
    id: str
    name: str
    title_family: str
    body_family: str
    title_weight: str = "700"
    uppercase: bool = False
    italic: bool = False
    width_factor: float = 0.56  # largura media de um caractere, em em


@dataclass(frozen=True)
class Layout:
    id: str
    name: str
    draw: object  # funcao(canvas) -> None
    uses_image: bool = False
    category: str = "modernos"  # CATEGORIES: agrupa os estilos no editor
    uses_position: bool = False  # mostra um diagrama: a posicao pode ser a do usuario


# ----------------------------------------------------------------- contraste (WCAG 2.2)


def _channel(value):
    value /= 255
    return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4


def luminance(color):
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast(color_a, color_b):
    high, low = sorted((luminance(color_a), luminance(color_b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def readable_on(color):
    """Preto ou branco, o que contrastar mais com color."""
    return "#FFFFFF" if contrast("#FFFFFF", color) >= contrast("#111111", color) else "#111111"


def legible_on(background, candidates, minimum=4.5):
    """A cor de candidates que mais contrasta com background; abaixo do minimo, preto ou branco.

    As casas claras e escuras sao decorativas e nem sempre contrastam entre si
    (a auditoria do FigCraft achou letras a-h a 2,3:1 sobre as colunas)."""
    best = max(candidates, key=lambda color: contrast(color, background))
    return best if contrast(best, background) >= minimum else readable_on(background)


# ----------------------------------------------------------------- catalogo

PALETTES = (
    Palette("marfim", "Ébano e marfim", "#F5F0E6", "#1C1A17", "#1C1A17", "#F5F0E6", "#EDE3CF", "#2B2620", "#5A5246"),
    Palette("torneio", "Verde de torneio", "#F3F1E7", "#1F3A2B", "#2E5E43", "#FFFFFF", "#EEEED2", "#769656", "#4A5A4F"),
    Palette("marinho", "Azul-marinho e ouro", "#14213D", "#F4EBD0", "#C9A227", "#14213D", "#E5D3A1", "#24375E", "#C9B98A"),
    Palette("vinho", "Vinho e creme", "#5B1A2B", "#F8EBD8", "#E8C07D", "#3A0F1B", "#F3DFC1", "#7A2A3E", "#E7C9B5"),
    Palette("grafite", "Grafite e coral", "#22252A", "#F2F2F2", "#E0533D", "#16181C", "#3A3F47", "#2C3036", "#B8BDC6"),
    Palette("sepia", "Sépia antigo", "#EADBC0", "#3B2A1A", "#7A4E2D", "#FBF3E4", "#F2E6CF", "#B58863", "#6B513A"),
    Palette("areia", "Areia e ferrugem", "#E9E2D4", "#2D2A26", "#A4522A", "#FFFFFF", "#F3EDE2", "#8C7B66", "#5E574D"),
    Palette("floresta", "Floresta", "#1E3B2F", "#EEF3E8", "#A7C957", "#14261E", "#C9DDB0", "#2D5443", "#B9CDB0"),
    Palette("oceano", "Oceano", "#E8F1F5", "#0E2A3B", "#0B5D7A", "#FFFFFF", "#CFE3EC", "#2F7FA0", "#3C5A6B"),
    Palette("terracota", "Terracota", "#F6E9DF", "#3D1F12", "#B34A26", "#FFFFFF", "#F0D5C2", "#C4693F", "#6E4330"),
    Palette("lavanda", "Lavanda", "#EFEAF6", "#2A1E44", "#5B3E96", "#FFFFFF", "#DDD3EE", "#8E79B9", "#55467A"),
    Palette("noite", "Noite e âmbar", "#0F1020", "#E9E6FF", "#F2C14E", "#1A1426", "#2A2C4A", "#1B1D36", "#B3AFD6"),
    Palette("papel", "Papel e tinta", "#FFFFFF", "#111111", "#D7263D", "#FFFFFF", "#EEEEEE", "#222222", "#555555"),
    Palette("rosa", "Rosa antigo", "#F7E8E6", "#3E1F28", "#A63D5A", "#FFFFFF", "#F1D3D2", "#C77D8E", "#74434F"),
    Palette("ameixa", "Ameixa e pêssego", "#321B3A", "#FBEDE3", "#F2A07B", "#2A1230", "#F5CDB6", "#54305F", "#D9BCC9"),
    Palette("petroleo", "Petróleo e cobre", "#0E3A40", "#EAF4F2", "#E39B5D", "#0B2A2E", "#CBE0DC", "#1B555C", "#A9CAC8"),
    Palette("mostarda", "Mostarda", "#F3C94B", "#241C08", "#26313F", "#FFF4CF", "#FBE59F", "#A97F12", "#54430F"),
    Palette("ouro-negro", "Preto e ouro", "#0B0B0C", "#F5EBD2", "#D4AF37", "#14100A", "#E9D9A6", "#2A261C", "#C2B48C"),
    Palette("gelo", "Gelo e cobalto", "#EDF3FA", "#0C1E42", "#1F4FBF", "#FFFFFF", "#D5E2F4", "#6E93D6", "#40557F"),
    Palette("madeira", "Madeira", "#F0D9B5", "#2B1B0E", "#B58863", "#1E120A", "#F0D9B5", "#B58863", "#5C3F26"),
)

TYPEPAIRS = (
    TypePair("classica", "Serifa clássica", "Georgia, 'Times New Roman', serif", "Georgia, 'Times New Roman', serif",
             width_factor=0.56),
    TypePair("elegante", "Elegante", "'Palatino Linotype', 'Book Antiqua', Palatino, serif",
             "'Palatino Linotype', 'Book Antiqua', Palatino, serif", title_weight="400", italic=True,
             width_factor=0.5),
    TypePair("moderna", "Moderna", "'Segoe UI', 'Helvetica Neue', Arial, sans-serif",
             "'Segoe UI', 'Helvetica Neue', Arial, sans-serif", width_factor=0.56),
    TypePair("impacto", "Impacto", "Impact, 'Arial Narrow', sans-serif", "'Segoe UI', Arial, sans-serif",
             title_weight="400", uppercase=True, width_factor=0.62),
    TypePair("editorial", "Editorial", "Georgia, 'Times New Roman', serif", "'Trebuchet MS', 'Segoe UI', sans-serif",
             uppercase=True, width_factor=0.76),
    TypePair("geometrica", "Geométrica", "'Century Gothic', Bahnschrift, 'Segoe UI', sans-serif",
             "Bahnschrift, 'Segoe UI', sans-serif", width_factor=0.6),
    TypePair("livresca", "Livresca", "Constantia, Cambria, Georgia, serif", "Constantia, Cambria, Georgia, serif",
             title_weight="400", width_factor=0.52),
    TypePair("pesada", "Pesada", "'Arial Black', 'Segoe UI Black', Arial, sans-serif",
             "'Segoe UI', Arial, sans-serif", title_weight="900", width_factor=0.68),
    TypePair("manuscrita", "Manuscrita", "'Segoe Print', 'Segoe Script', 'Comic Sans MS', sans-serif",
             "Candara, 'Segoe UI', sans-serif", width_factor=0.64),
    TypePair("maquina", "Máquina de escrever", "'Courier New', Consolas, 'Liberation Mono', serif",
             "'Courier New', Consolas, 'Liberation Mono', serif", width_factor=0.62),
)

# Grupos de estilos do editor (Layout.category).
CATEGORIES = (
    ("classicos", "Clássicos"), ("modernos", "Modernos"), ("geometricos", "Geométricos"),
    ("tabuleiro", "Tabuleiro e diagramas"), ("pecas", "Peças"), ("temas", "Cenas e temas"),
    ("imagem", "Com imagem"),
)

# Fontes oferecidas no editor (as de TYPEPAIRS e outras comuns no Windows).
TITLE_FONTS = (
    "Georgia", "Palatino Linotype", "Book Antiqua", "Times New Roman", "Cambria", "Garamond",
    "Segoe UI", "Arial", "Arial Black", "Trebuchet MS", "Verdana", "Tahoma", "Impact", "Century Gothic",
    "Franklin Gothic Medium", "Bookman Old Style", "Constantia", "Calibri", "Bahnschrift", "Candara", "Corbel",
    "Consolas", "Courier New", "Gabriola", "Segoe Print", "Segoe Script", "Segoe UI Black", "Segoe UI Light",
    "Sitka Banner",
)


# ----------------------------------------------------------------- pecas


def _piece_markup(symbol, fill, detail):
    """Peca do python-chess (45 x 45) recolorida: fill no corpo, detail nos tracos claros."""
    markup = chess.svg.PIECES[symbol.lower()]  # pecas pretas: corpo cheio, detalhes claros
    markup = re.sub(r'\s(id|class)="[^"]*"', "", markup)
    # Em dois passos: se fill for branco, a segunda troca nao pode pega-lo.
    markup = re.sub(r"#000000\b|#000\b", "@FILL@", markup)
    markup = re.sub(r"#ffffff\b|#fff\b", "@DETAIL@", markup, flags=re.IGNORECASE)
    return markup.replace("@FILL@", fill).replace("@DETAIL@", detail)


def piece(symbol, x, y, size, fill, detail, opacity=1.0):
    scale = size / 45
    opacity_attr = f' opacity="{opacity:.2f}"' if opacity < 1 else ""
    return (f'<g transform="translate({x:.1f},{y:.1f}) scale({scale:.4f})"{opacity_attr}>'
            f"{_piece_markup(symbol, fill, detail)}</g>")


def mix(color_a, color_b, weight=0.5):
    """Cor entre color_a (weight 0) e color_b (weight 1)."""
    channels = [round(int(color_a[i:i + 2], 16) * (1 - weight) + int(color_b[i:i + 2], 16) * weight)
                for i in (1, 3, 5)]
    return "#" + "".join(f"{value:02X}" for value in channels)


def flatten(colors, opacity, under):
    """(cores ja misturadas com o fundo liso under, 1.0): o mesmo resultado da transparencia, em vetor.

    O PDF do Qt troca um grupo translucido por imagem. Sem under (foto ou textura), nada muda."""
    if not under or opacity >= 1:
        return colors, opacity
    return [color if color == "none" else mix(under, color, opacity) for color in colors], 1.0


def diagram_squares(p):
    """Casas de um diagrama com pecas classicas (brancas contornadas e pretas) visiveis nas duas.

    Casa clara: a cor da paleta mais clara (contraste com as pecas pretas).
    Casa escura: um tom medio, nem tao escuro que esconda a peca preta nem tao
    claro que se confunda com a casa clara."""
    light = max((p.light, p.bg, p.fg), key=lambda color: contrast(color, "#000000"))
    candidates = [p.dark, p.accent, p.muted, mix(light, p.accent), mix(light, p.dark), mix(light, "#808080")]
    candidates = [color for color in candidates if contrast(color, light) >= 1.6] or [mix(light, "#000000", 0.45)]
    dark = max(candidates, key=lambda color: min(contrast(color, "#000000"), contrast(color, "#FFFFFF")))
    return light, dark


def classic_piece(symbol, x, y, size):
    """Peca do python-chess nas cores de diagrama (branca com contorno preto, preta cheia)."""
    markup = re.sub(r'\s(id|class)="[^"]*"', "", chess.svg.PIECES[symbol])
    return f'<g transform="translate({x:.1f},{y:.1f}) scale({size / 45:.4f})">{markup}</g>'


def diagram(c, left, top, square):
    """Diagrama 8 x 8 com a posicao da capa (a do usuario ou a do modelo) em casas de square px."""
    light, dark = diagram_squares(c.p)
    c.board(left, top, 8, 8, square, light=light, dark=dark)
    inset = round(square * 0.045)
    for index, man in c.position.piece_map().items():
        col, row = chess.square_file(index), 7 - chess.square_rank(index)
        c.add(classic_piece(man.symbol(), left + col * square + inset, top + row * square + inset,
                            square - 2 * inset))


# ----------------------------------------------------------------- formas e blocos de texto


def circle(c, cx, cy, r, fill, stroke=None, width=0, opacity=1.0):
    attrs = f'cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{fill}"'
    if opacity < 1:
        attrs += f' fill-opacity="{opacity:.2f}"'
    if stroke:
        attrs += f' stroke="{stroke}" stroke-width="{width}"'
    c.add(f"<circle {attrs}/>")


def polygon(c, points, fill, opacity=1.0):
    path = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in points) + " Z"
    extra = f' fill-opacity="{opacity:.2f}"' if opacity < 1 else ""
    c.add(f'<path d="{path}" fill="{fill}"{extra}/>')


def rotated_piece(c, symbol, cx, cy, size, angle, fill, detail):
    """Peca girada em torno do proprio centro (o rei tombado)."""
    c.add(f'<g transform="translate({cx:.1f},{cy:.1f}) rotate({angle})">'
          f"{piece(symbol, -size / 2, -size / 2, size, fill, detail)}</g>")


def text_below(c, top, align="center", x=MARGIN, width=INNER, min_author=1300, colors=None):
    """Subtitulo, autor e editora a partir de top. colors: (autor, subtitulo e editora); sem ele,
    as do texto sobre o fundo."""
    strong, soft = colors or (c.p.fg, c.p.muted)
    y = c.subtitle(x, top, width, soft, size=46, align=align)
    y = c.author(x, max(min_author, y + 50), width, strong, size=54, align=align)
    if c.text.publisher:
        c.publisher(x, max(y + 40, HEIGHT - 150), width, soft, size=30, align=align)


def title_below(c, top, align="center", size=120, x=MARGIN, width=INNER, min_author=1300, colors=None):
    """Titulo e todo o resto do texto sob uma ilustracao que acaba em top."""
    y = c.title(x, top, width, (colors or (c.p.fg,))[0], size=size, max_lines=3, align=align)
    text_below(c, y + 26, align, x, width, min_author, colors)


def text_above(c, top=130, align="center", size=124, width=INNER, soft_width=None):
    """Titulo, subtitulo e autor no alto, sobre o fundo; devolve onde a ilustracao pode comecar."""
    soft_width = soft_width or width
    y = c.title(MARGIN, top, width, c.p.fg, size=size, max_lines=3, align=align)
    y = c.subtitle(MARGIN, y + 28, soft_width, c.p.muted, size=46, align=align)
    return c.author(MARGIN, y + 54, soft_width, c.p.fg, size=52, align=align)


def draw_behind(c, start, draw):
    """Desenha agora, mas por baixo do que entrou depois de start (o painel que segue a altura do texto)."""
    mark = len(c.parts)
    draw()
    late = c.parts[mark:]
    del c.parts[mark:]
    c.parts[start:start] = late


def mask(c, box, hole, color):
    """Cobre box (x, y, largura, altura) com color, menos o caminho hole: a foto aparece so por ele.

    Passa 20 px de cada lado: rente a borda, a foto vazava um fio no PDF."""
    x, y, w, h = box
    pad = 20
    c.add(f'<path fill="{color}" fill-rule="evenodd" d="M{x - pad},{y - pad} h{w + 2 * pad} v{h + 2 * pad} '
          f'h-{w + 2 * pad} Z {hole}"/>')


# ----------------------------------------------------------------- posicao do diagrama

DIAGRAM_FEN = "r1bqkb1r/pppp1Qpp/2n2n2/4p3/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 0 4"  # mate do pastor


def read_position(text):
    """chess.Board de um FEN (ou so do primeiro campo dele); None se nao da para ler ou esta vazio."""
    fields = (text or "").split()
    if not fields:
        return None
    board = chess.Board(None)
    try:
        board.set_board_fen(fields[0])
    except ValueError:
        return None
    return board if board.piece_map() else None


def bottom_block(c, top, color, muted, align="center", x=MARGIN, width=INNER):
    """Autor e editora empilhados a partir de top."""
    y = c.author(x, top, width, color, align=align)
    if c.text.publisher:
        c.publisher(x, max(y + 60, HEIGHT - 170), width, muted, align=align)
