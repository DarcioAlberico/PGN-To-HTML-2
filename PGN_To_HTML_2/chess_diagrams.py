# -*- coding: utf-8 -*-
import html
import importlib.resources
import hashlib
import os
import re
import shutil
from functools import lru_cache

import chess
import chess.svg

try:
    from . import figurines
except ImportError:
    import figurines

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    Image = None
    ImageDraw = None
    ImageFont = None

try:
    from fontTools.ttLib import TTFont
    from fontTools.pens.qtPen import QtPen
except ImportError:
    TTFont = None
    QtPen = None

try:
    from PySide6.QtCore import QByteArray, QBuffer, QIODevice
    from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QTransform
except ImportError:
    QByteArray = None
    QBuffer = None
    QIODevice = None
    QColor = None
    QImage = None
    QPainter = None
    QPainterPath = None
    QTransform = None


CLASSIC_DIAGRAM_STYLE = "classic"
# "fonte" e "merida" (o nome antigo) pedem a fonte de diagrama padrao. O mapeamento de
# caracteres continua se chamando Merida: e o da Chess Merida, seguido pelas outras.
FONT_DIAGRAM_STYLE = "fonte"
MERIDA_DIAGRAM_STYLE = "merida"
DEFAULT_FONT_FILENAME = "ChessCuernavaca.ttf"
# Fontes que saíram do pacote (licença não confirmada, D6) e a que ficou no lugar de cada
# uma. Um estilo gravado com a antiga (preferências, linha de comando) passa para a nova
# quando a antiga não está na pasta de fontes.
REPLACED_FONT_FILENAMES = {
    "chessmerida.ttf": "chesscuernavaca.ttf",
    "chessleipzig.ttf": "chesstepoztlan.ttf",
    "chessadventurer.ttf": "chessjiutepec.ttf",
}
FONT_DIAGRAM_STYLE_PREFIX = "font:"
FONT_OUTPUT_DIRNAME = "Fonts"
EMBEDDED_FONT_FAMILY_PREFIX = "PGNToHTMLDiagramFont"
SEARCHABLE_FONT_EXTENSIONS = {".ttf", ".otf"}
VALID_PIECES = set("prnbqkPRNBQK")

MERIDA_PIECES = {
    "K": ("K", "k"),
    "Q": ("Q", "q"),
    "R": ("R", "r"),
    "B": ("B", "b"),
    "N": ("N", "n"),
    "P": ("P", "p"),
    "k": ("L", "l"),
    "q": ("W", "w"),
    "r": ("T", "t"),
    "b": ("V", "v"),
    "n": ("M", "m"),
    "p": ("O", "o"),
}

MERIDA_BORDER = {
    "top_left": "!",
    "top_right": "#",
    "bottom_left": "/",
    "bottom_right": ")",
    "left": "$",
    "right": "%",
    "top": '"',
    "bottom": "(",
}

MERIDA_REQUIRED_FONT_CHARS = {
    char
    for piece_chars in MERIDA_PIECES.values()
    for char in piece_chars
}
MERIDA_REQUIRED_FONT_CHARS.update(MERIDA_BORDER.values())


def _normalize_name(value):
    return "".join(char.lower() for char in value if char.isalnum())


def _style_from_font_filename(filename):
    return f"{FONT_DIAGRAM_STYLE_PREFIX}{os.path.basename(filename).lower()}"


def _embedded_font_family(filename):
    normalized = _normalize_name(os.path.splitext(os.path.basename(filename))[0]) or "default"
    return f"{EMBEDDED_FONT_FAMILY_PREFIX}-{normalized}"


def _read_font_family(font_path):
    """Familia da fonte: o primeiro registro 1 (nameID) nao vazio; sem ele, o nome do arquivo."""
    stem = os.path.splitext(os.path.basename(font_path))[0]
    if TTFont is None:
        return stem
    try:
        records = TTFont(font_path)["name"].names
    except Exception:
        return stem  # arquivo que nao e fonte: a busca segue com o nome do arquivo
    for record in records:
        if record.nameID == 1:
            value = record.toUnicode().strip()
            if value:
                return value
    return stem


def _display_name_from_path(font_path):
    stem = os.path.splitext(os.path.basename(font_path))[0]
    suffix = stem[5:]
    if stem.lower().startswith("chess") and suffix:
        return f"Chess{suffix}"
    return stem


def _font_has_required_chars(font_path, required_chars):
    if TTFont is None:
        return True

    try:
        font = TTFont(font_path)
    except Exception:
        return False

    available_chars = set()
    for table in font["cmap"].tables:
        for codepoint in table.cmap.keys():
            try:
                available_chars.add(chr(codepoint))
            except (ValueError, OverflowError):
                continue  # fonte malformada com codepoint fora do Unicode
    return required_chars.issubset(available_chars)


def _detect_font_encoding(font_path):
    basename = os.path.basename(font_path)
    name_blob = _normalize_name(" ".join([basename, _read_font_family(font_path)]))

    if not _font_has_required_chars(font_path, MERIDA_REQUIRED_FONT_CHARS):
        return None

    # Chess Leipzig and Chess Adventurer follow the same board/piece encoding
    # family used by Chess Merida for orthodox diagrams.
    if "leipzig" in name_blob:
        return "leipzig"
    if "adventurer" in name_blob:
        return "adventurer"
    if "merida" in name_blob or "kingdom" in name_blob:
        return "merida"

    if "chess" in name_blob:
        return "merida"

    return None


def font_dir():
    """Pasta das fontes de xadrez: recurso do pacote (RNF-06). No repositorio,
    instalado pelo pip ou dentro do executavel, fica em <pacote>/Fonts."""
    return os.path.abspath(str(importlib.resources.files(__package__ or __name__) / FONT_OUTPUT_DIRNAME))


def _iter_font_search_dirs():
    if os.path.isdir(font_dir()):
        yield font_dir()


def _font_sort_key(spec):
    filename = spec["font_filename"].lower()
    display_name = spec["display_name"].lower()
    is_default = filename == DEFAULT_FONT_FILENAME.lower()
    return (0 if is_default else 1, display_name, filename)


@lru_cache(maxsize=1)
def get_diagram_font_specs():
    raw_specs = []
    seen_styles = set()

    for directory in _iter_font_search_dirs():
        try:
            entries = sorted(os.scandir(directory), key=lambda entry: entry.name.lower())
        except OSError:
            continue

        for entry in entries:
            if not entry.is_file():
                continue
            extension = os.path.splitext(entry.name)[1].lower()
            if extension not in SEARCHABLE_FONT_EXTENSIONS:
                continue

            font_path = os.path.abspath(entry.path)
            encoding = _detect_font_encoding(font_path)
            if not encoding:
                continue

            style = _style_from_font_filename(entry.name)
            if style in seen_styles:
                continue

            raw_specs.append(
                {
                    "style": style,
                    "font_path": font_path,
                    "font_filename": os.path.basename(font_path),
                    "font_family": _read_font_family(font_path),
                    "css_font_family": _embedded_font_family(font_path),
                    "display_name": _display_name_from_path(font_path),
                    "encoding": encoding,
                }
            )
            seen_styles.add(style)

    for spec in raw_specs:
        spec["option_label"] = _option_label(spec["display_name"])

    raw_specs.sort(key=_font_sort_key)
    return tuple(raw_specs)


def _option_label(display_name):
    """Rotulo da janela (guia de texto §8.2): 'ChessMerida' -> 'Fonte Merida'."""
    name = re.sub(r"^Chess(?=[A-Z])", "", display_name)
    return f"Fonte {name}"


def get_diagram_style_options():
    options = [("Imagem (padrão)", CLASSIC_DIAGRAM_STYLE)]
    options.extend(
        (spec["option_label"], spec["style"])
        for spec in get_diagram_font_specs()
    )
    return options


def get_diagram_font_spec(style):
    normalized_style = normalize_diagram_style(style)
    if normalized_style == CLASSIC_DIAGRAM_STYLE:
        return None
    for spec in get_diagram_font_specs():
        if spec["style"] == normalized_style:
            return spec
    raise RuntimeError(f"Nenhuma fonte compatível foi encontrada para o estilo '{style}'.")


def get_diagram_font_filename(style):
    spec = get_diagram_font_spec(style)
    return spec["font_filename"] if spec else None


def get_diagram_font_href(style, font_dir=FONT_OUTPUT_DIRNAME):
    file_name = get_diagram_font_filename(style)
    if not file_name:
        return None
    return "/".join(part.strip("/\\") for part in (font_dir, file_name) if part)


# extensão -> (tipo de mídia, formato do @font-face); o resto é TrueType.
_FONT_FILE_TYPES = {".otf": ("font/otf", "opentype")}
_DEFAULT_FONT_FILE_TYPE = ("font/ttf", "truetype")


def _font_file_type(file_name):
    return _FONT_FILE_TYPES.get(os.path.splitext(file_name)[1].lower(), _DEFAULT_FONT_FILE_TYPE)


def get_support_file_media_type(file_name):
    return _font_file_type(file_name)[0]


def get_support_file_css_format(file_name):
    return _font_file_type(file_name)[1]


def _get_default_font_style():
    specs = get_diagram_font_specs()
    for spec in specs:
        if spec["font_filename"].lower() == DEFAULT_FONT_FILENAME.lower():
            return spec["style"]
    return specs[0]["style"] if specs else None


def normalize_diagram_style(style):
    normalized_input = (style or "").strip().lower()
    aliases = {
        "": CLASSIC_DIAGRAM_STYLE,
        CLASSIC_DIAGRAM_STYLE: CLASSIC_DIAGRAM_STYLE,
        "svg": CLASSIC_DIAGRAM_STYLE,
        "image": CLASSIC_DIAGRAM_STYLE,
        "images": CLASSIC_DIAGRAM_STYLE,
        FONT_DIAGRAM_STYLE: _get_default_font_style(),
        "font": _get_default_font_style(),
        MERIDA_DIAGRAM_STYLE: _get_default_font_style(),
        "chessmerida": _get_default_font_style(),
        "chess_merida": _get_default_font_style(),
        "chess-merida": _get_default_font_style(),
    }

    if style is None:
        return CLASSIC_DIAGRAM_STYLE

    if normalized_input in aliases and aliases[normalized_input]:
        return aliases[normalized_input]

    styles = {spec["style"] for spec in get_diagram_font_specs()}
    if normalized_input in styles:
        return normalized_input

    replaced = REPLACED_FONT_FILENAMES.get(normalized_input[len(FONT_DIAGRAM_STYLE_PREFIX):])         if normalized_input.startswith(FONT_DIAGRAM_STYLE_PREFIX) else None
    if replaced and FONT_DIAGRAM_STYLE_PREFIX + replaced in styles:
        return FONT_DIAGRAM_STYLE_PREFIX + replaced

    raise ValueError(f"Estilo de diagrama desconhecido: {style}")


def uses_merida_style(style):
    return normalize_diagram_style(style) != CLASSIC_DIAGRAM_STYLE


def ensure_dir(path):
    os.makedirs(path, exist_ok=True)


# Orientacao dos diagramas (opcao do livro): brancas sempre embaixo, ou o tabuleiro do lado
# de quem joga (pretas embaixo quando as pretas jogam). O marcador [%diag flip] inverte um
# diagrama so, em qualquer das duas (ADR 0007, revista em 2026-12-04).
DIAGRAM_SIDE_WHITE = "white"
DIAGRAM_SIDE_TO_MOVE = "side_to_move"
DIAGRAM_SIDES = (DIAGRAM_SIDE_WHITE, DIAGRAM_SIDE_TO_MOVE)


def diagram_flipped(fen, side=DIAGRAM_SIDE_WHITE, marker=False):
    """Se o diagrama sai com as pretas embaixo: pedido pelo marcador, ou pela opcao do livro
    quando as pretas jogam."""
    if marker:
        return True
    fields = (fen or "").split()
    return side == DIAGRAM_SIDE_TO_MOVE and len(fields) > 1 and fields[1] == "b"


def diagram_cache_key(fen, style=CLASSIC_DIAGRAM_STYLE, size=360, flipped=False):
    normalized_style = normalize_diagram_style(style)
    # O invertido ganha sufixo; o normal mantem a chave de sempre (o cache antigo continua valendo).
    payload = f"{fen}|{normalized_style}|{int(size)}" + ("|flipped" if flipped else "")
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:12]


def generate_svg(fen, svg_path, size=360, flipped=False):
    board = chess.Board(fen)
    svg_code = chess.svg.board(board, size=size, flipped=flipped)
    with open(svg_path, "w", encoding="utf-8") as file_obj:
        file_obj.write(svg_code)
    return svg_code


def generate_png(svg_code, png_path, size=360):
    """PNG do diagrama (o DOCX nao aceita SVG), desenhado pelo QtSvg.

    O Qt ja e dependencia do programa; o Cairo (cairosvg) pedia uma DLL nativa
    que o pip nao instala. Nao precisa de QApplication.
    """
    from PySide6.QtCore import QByteArray, Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    renderer = QSvgRenderer(QByteArray(svg_code.encode("utf-8")))
    if not renderer.isValid():
        raise RuntimeError("Não foi possível ler o SVG do diagrama.")
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(Qt.white)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    if not image.save(png_path, "PNG"):
        raise RuntimeError(f"Não foi possível gravar o PNG do diagrama: {png_path}")


def generate_complete_diagram(
    fen,
    output_dir="Diagrams",
    base_name="diagram",
    idx=1,
    size=360,
    cache_key=None,
    flipped=False,
):
    ensure_dir(output_dir)

    if cache_key:
        file_stem = f"diagram_{cache_key}"
    else:
        file_stem = f"{base_name}_{idx}"

    svg_path = os.path.join(output_dir, f"{file_stem}.svg")
    png_path = os.path.join(output_dir, f"{file_stem}.png")

    if os.path.exists(svg_path):
        with open(svg_path, "r", encoding="utf-8") as file_obj:
            svg_code = file_obj.read()
    else:
        svg_code = generate_svg(fen, svg_path, size=size, flipped=flipped)

    if not os.path.exists(png_path):
        generate_png(svg_code, png_path, size=size)

    return svg_path, png_path


def clear_diagram_cache(output_dir="Diagrams", keep=()):
    """Apaga os diagramas da pasta, menos os nomes em `keep` (os do livro aberto)."""
    if not os.path.isdir(output_dir):
        return 0

    removed = 0
    for entry in os.scandir(output_dir):
        if not entry.is_file():
            continue
        name = entry.name.lower()
        if entry.name in keep or not re.fullmatch(r"diagram_[0-9a-f]{12}\.(svg|png)", name):
            continue
        os.remove(entry.path)
        removed += 1
    return removed


def get_merida_font_source_path():
    default_style = _get_default_font_style()
    if not default_style:
        return None
    return get_diagram_font_spec(default_style)["font_path"]


def require_merida_font_source_path():
    font_path = get_merida_font_source_path()
    if font_path is None:
        raise RuntimeError(
            f"A fonte {DEFAULT_FONT_FILENAME} não foi encontrada. Coloque-a em '{FONT_OUTPUT_DIRNAME}/{DEFAULT_FONT_FILENAME}'."
        )
    return font_path


def get_figurine_font_paths():
    """Fontes de figurinos presentes no pacote, na ordem de preferencia."""
    paths = (os.path.join(font_dir(), name) for name in figurines.FIGURINE_FONT_FILENAMES)
    return [path for path in paths if os.path.isfile(path)]


def get_figurine_font_path():
    """Fonte dos figurinos dos lances (a preferida presente), ou None."""
    paths = get_figurine_font_paths()
    return paths[0] if paths else None


def get_figurine_font_href(font_dir_name=FONT_OUTPUT_DIRNAME):
    path = get_figurine_font_path()
    return f"{font_dir_name}/{os.path.basename(path)}" if path else None


def get_figurine_css():
    """@font-face e regra .fig dos lances; vazio se a fonte faltar (a letra fica)."""
    return figurines.figurine_css(get_figurine_font_href()) if get_figurine_font_path() else ""


def copy_support_files(style, output_dir, font_filename=None, target_subdir=FONT_OUTPUT_DIRNAME):
    """Copia para output_dir/Fonts a fonte dos figurinos e, em estilo de fonte, a do diagrama."""
    normalized_style = normalize_diagram_style(style)
    copied_files = []
    target_dir = os.path.join(output_dir, target_subdir)

    # Todas as presentes: CSS salvo antes pode apontar para a outra.
    for figurine_path in get_figurine_font_paths():
        ensure_dir(target_dir)
        target_path = os.path.join(target_dir, os.path.basename(figurine_path))
        shutil.copyfile(figurine_path, target_path)
        copied_files.append(target_path)

    if normalized_style != CLASSIC_DIAGRAM_STYLE:
        ensure_dir(target_dir)
        spec = get_diagram_font_spec(normalized_style)
        source_path = spec["font_path"]
        target_name = font_filename or spec["font_filename"]
        target_path = os.path.join(target_dir, target_name)
        shutil.copyfile(source_path, target_path)
        copied_files.append(target_path)

    return copied_files


def get_support_file_bytes(style):
    normalized_style = normalize_diagram_style(style)
    files = {}

    for figurine_path in get_figurine_font_paths():
        with open(figurine_path, "rb") as file_obj:
            files[os.path.basename(figurine_path)] = file_obj.read()

    if normalized_style != CLASSIC_DIAGRAM_STYLE:
        spec = get_diagram_font_spec(normalized_style)
        font_path = spec["font_path"]
        with open(font_path, "rb") as file_obj:
            files[spec["font_filename"]] = file_obj.read()

    return files


def get_additional_css(style, font_href=None):
    normalized_style = normalize_diagram_style(style)
    figurine_css = get_figurine_css()
    if normalized_style == CLASSIC_DIAGRAM_STYLE:
        return figurine_css
    return figurine_css + get_diagram_font_css(normalized_style, font_href)


def get_diagram_font_css(normalized_style, font_href=None):
    """@font-face e regras do diagrama em fonte (sem os figurinos)."""

    spec = get_diagram_font_spec(normalized_style)
    escaped_href = html.escape(font_href or spec["font_filename"])
    font_family = html.escape(spec["css_font_family"])
    font_format = get_support_file_css_format(spec["font_filename"])
    return f"""
@font-face {{
    font-family: "{font_family}";
    src: url("{escaped_href}") format("{font_format}");
    font-style: normal;
    font-weight: normal;
    font-display: block;
}}

.diagram--merida {{
    max-width: 100%;
    container-type: inline-size;
}}

.diagram--merida .chess-merida-diagram {{
    display: inline-block;
    max-width: 100%;
    box-sizing: border-box;
    margin: 0;
    padding: 0.18em 0.22em;
    font-family: "{font_family}", monospace;
    font-size: 2.25em;
    /* O tabuleiro tem 10 caracteres (8 casas e 2 bordas) mais o padding:
       cerca de 10.5em. Em tela estreita, a fonte encolhe para caber. */
    font-size: min(2.25em, 9cqi);
    line-height: 1em;
    letter-spacing: 0;
    white-space: pre;
    background: #fff;
    border: 1px solid #444;
    box-shadow: 1px 1px 6px rgba(0,0,0,0.18);
}}
"""


def parse_fen_board(fen):
    board_part = fen.strip().split()[0]
    rows = board_part.split("/")
    if len(rows) != 8:
        raise ValueError("FEN invalido: o tabuleiro deve ter 8 ranks.")

    parsed_rows = []
    for row in rows:
        expanded = []
        for char in row:
            if char.isdigit():
                expanded.extend([""] * int(char))
            elif char in VALID_PIECES:
                expanded.append(char)
            else:
                raise ValueError(f"FEN invalido: peca inesperada '{char}'.")
        if len(expanded) != 8:
            raise ValueError("FEN invalido: rank com largura diferente de 8.")
        parsed_rows.append(expanded)
    return parsed_rows


def merida_square_char(piece, is_dark_square):
    if not piece:
        return "+" if is_dark_square else " "
    dark_char, light_char = MERIDA_PIECES[piece]
    return dark_char if is_dark_square else light_char


def build_merida_board_chars(board_rows):
    rows = []
    rows.append(
        MERIDA_BORDER["top_left"]
        + (MERIDA_BORDER["top"] * 8)
        + MERIDA_BORDER["top_right"]
    )

    for row_index, row in enumerate(board_rows):
        line = [MERIDA_BORDER["left"]]
        for col_index, piece in enumerate(row):
            is_dark_square = (row_index + col_index) % 2 == 1
            line.append(merida_square_char(piece, is_dark_square))
        line.append(MERIDA_BORDER["right"])
        rows.append("".join(line))

    rows.append(
        MERIDA_BORDER["bottom_left"]
        + (MERIDA_BORDER["bottom"] * 8)
        + MERIDA_BORDER["bottom_right"]
    )
    return rows


def build_merida_diagram_text(fen, flipped=False):
    """Diagrama em texto na codificacao Merida. Invertido: o tabuleiro gira 180 graus (linhas e
    colunas ao contrario); cada casa mantem a cor, porque a1 e h8 sao escuras."""
    rows = parse_fen_board(fen)
    if flipped:
        rows = [list(reversed(row)) for row in reversed(rows)]
    return "\n".join(build_merida_board_chars(rows))


def build_font_diagram_text(fen, style, flipped=False):
    """Todas as fontes de diagrama do pacote seguem a codificacao Merida."""
    get_diagram_font_spec(style)  # estilo sem fonte: erro claro aqui
    return build_merida_diagram_text(fen, flipped)


def load_merida_font_data(font_path):
    """(glyphset, cmap Apple Roman, metricas) da fonte de diagrama, ou (None, None, None) sem Qt."""
    if TTFont is None or QtPen is None or QPainterPath is None:
        return None, None, None

    tt_font = TTFont(font_path)
    glyphset = tt_font.getGlyphSet()
    mac_cmap = {}
    for table in tt_font["cmap"].tables:
        if table.platformID == 1:
            mac_cmap.update(table.cmap)
    # A casa e o em da fonte, com o topo na ascendente: e assim que o navegador e o Word
    # poem o caractere na linha. A Merida vai de 0 a 2048; as fontes de Sam Trenholme,
    # de -500 a 500.
    metrics = (tt_font["head"].unitsPerEm, tt_font["hhea"].ascent)
    return glyphset, mac_cmap, metrics


def render_merida_glyph(painter, glyphset, mac_cmap, merida_char, x, y, square, metrics):
    """Desenha o caractere na casa (x, y). A escala vem do em da fonte, nao do glifo:
    escalar pelo glifo esticava os cantos da moldura (um quinto da casa) ate a casa
    inteira."""
    glyph_name = mac_cmap.get(ord(merida_char))
    if not glyph_name:
        return

    path = QPainterPath()
    pen = QtPen(glyphset, path)
    glyphset[glyph_name].draw(pen)
    if path.isEmpty():
        return

    units_per_em, ascent = metrics
    scale = square / units_per_em
    transform = QTransform()
    transform.translate(x, y + ascent * scale)
    transform.scale(scale, -scale)
    painter.drawPath(transform.map(path))


def render_merida_diagram_png_qt(
    diagram_text,
    png_path,
    font_path=None,
    square=62,
    margin=10,
):
    if None in (TTFont, QtPen, QByteArray, QBuffer, QIODevice, QColor, QImage, QPainter, QPainterPath, QTransform):
        raise RuntimeError("Dependencias Qt/fontTools indisponiveis para renderizar com Merida.")

    font_path = font_path or require_merida_font_source_path()
    glyphset, mac_cmap, metrics = load_merida_font_data(font_path)
    if glyphset is None or not mac_cmap:
        raise RuntimeError("Nao foi possivel carregar os glyphs da fonte de diagrama.")

    rows = [row for row in diagram_text.splitlines() if row]
    if not rows:
        raise RuntimeError("Diagrama Merida vazio.")

    cols = max(len(row) for row in rows)
    image_width = cols * square + margin * 2
    image_height = len(rows) * square + margin * 2

    image = QImage(image_width, image_height, QImage.Format_ARGB32)
    image.fill(QColor(255, 255, 255))

    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(QColor(0, 0, 0))
    painter.setPen(QColor(0, 0, 0))

    for row_index, row_text in enumerate(rows):
        padded_row = row_text.ljust(cols)
        for col_index, merida_char in enumerate(padded_row):
            x = margin + col_index * square
            y = margin + row_index * square
            render_merida_glyph(painter, glyphset, mac_cmap, merida_char, x, y, square, metrics)
    painter.end()

    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "PNG")
    buffer.close()
    with open(png_path, "wb") as file_obj:
        file_obj.write(bytes(data))
    return png_path


def render_merida_diagram_png(
    diagram_text,
    png_path,
    font_path=None,
    font_size=64,
    padding=18,
):
    font_path = font_path or require_merida_font_source_path()

    try:
        return render_merida_diagram_png_qt(
            diagram_text,
            png_path,
            font_path=font_path,
        )
    except Exception as exc:
        # Segue para o Pillow, mas guarda a causa: se o Pillow tambem faltar, o
        # usuario precisa saber por que o Qt falhou.
        qt_error = exc

    if Image is None or ImageDraw is None or ImageFont is None:
        raise RuntimeError(
            "Nao foi possivel renderizar a fonte de diagrama em PNG: "
            f"Qt falhou ({qt_error}) e o Pillow nao esta instalado."
        ) from qt_error

    try:
        # As fontes de diagrama (Merida, Leipzig...) so tem os glifos no cmap
        # Apple Roman, o mesmo que o caminho Qt usa. No cmap padrao o Pillow
        # desenha caixas vazias e o PNG sai em branco.
        font = ImageFont.truetype(font_path, size=font_size, encoding="armn")
    except OSError:
        font = ImageFont.truetype(font_path, size=font_size)

    scratch = Image.new("RGB", (32, 32), (255, 255, 255))
    scratch_draw = ImageDraw.Draw(scratch)
    bbox = scratch_draw.multiline_textbbox(
        (0, 0),
        diagram_text,
        font=font,
        spacing=0,
    )
    width = max(1, bbox[2] - bbox[0] + padding * 2)
    height = max(1, bbox[3] - bbox[1] + padding * 2)

    image = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(image)
    draw.multiline_text(
        (padding - bbox[0], padding - bbox[1]),
        diagram_text,
        font=font,
        fill=(0, 0, 0),
        spacing=0,
    )
    image.save(png_path, format="PNG")
    return png_path


def position_caption(fen):
    """Estado da posicao para o leitor: quem joga, xeque, xeque-mate ou afogamento."""
    try:
        board = chess.Board(fen)
    except ValueError:
        fields = (fen or "").split()
        return "Pretas jogam" if len(fields) > 1 and fields[1] == "b" else "Brancas jogam"
    if board.is_checkmate():
        return "Xeque-mate"
    if board.is_stalemate():
        return "Afogamento"
    side = "Brancas" if board.turn == chess.WHITE else "Pretas"
    return f"{side} jogam, em xeque" if board.is_check() else f"{side} jogam"


FLIPPED_LABEL = "Tabuleiro com as pretas embaixo."


def diagram_label(fen, caption=None, move=None, flipped=False):
    """RNF-09 e UI-RF-24: texto para leitor de tela, o mesmo no HTML (alt/aria-label) e no
    DOCX (descr). Diz o lance (na notacao do livro) e o estado da posicao; o FEN, que o
    leitor de tela soletraria, fica fora. A legenda de quem joga nao se repete. Invertido,
    avisa: quem le a descricao das casas precisa saber de que lado o tabuleiro esta."""
    state = position_caption(fen)
    label = (f"Diagrama após {move}. " if move else "Diagrama da posição. ") + state + "."
    if caption and caption != state:
        label += f" {caption}"
    if flipped:
        label += f" {FLIPPED_LABEL}"
    return label


PIECE_NAMES = (  # ordem da descricao (UI-RF-24): rei, dama, torres, bispos, cavalos, peoes
    (chess.KING, "rei", "reis"),
    (chess.QUEEN, "dama", "damas"),
    (chess.ROOK, "torre", "torres"),
    (chess.BISHOP, "bispo", "bispos"),
    (chess.KNIGHT, "cavalo", "cavalos"),
    (chess.PAWN, "peão", "peões"),
)


def _join_pt(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " e " + items[-1]


def position_text(fen):
    """As pecas da posicao em texto, por cor (R2-12): "Brancas: rei e1; peao e2. Pretas: rei e5."

    Casas em minusculas, por coluna e depois por fileira. E a descricao longa do diagrama: o
    "Posicao em texto" do HTML e o fim do descr do DOCX."""
    try:
        board = chess.Board(fen)
    except ValueError:
        return ""
    sides = []
    for color, side in ((chess.WHITE, "Brancas"), (chess.BLACK, "Pretas")):
        groups = []
        for piece_type, singular, plural in PIECE_NAMES:
            squares = sorted(board.pieces(piece_type, color), key=lambda sq: (chess.square_file(sq), chess.square_rank(sq)))
            if squares:
                name = singular if len(squares) == 1 else plural
                groups.append(f"{name} {_join_pt([chess.square_name(square) for square in squares])}")
        sides.append(f"{side}: {'; '.join(groups)}." if groups else f"{side}: nenhuma peça.")
    return " ".join(sides)


def diagram_long_label(fen, caption=None, move=None, flipped=False):
    """Texto alternativo curto seguido das pecas (descr do DOCX, UI-RF-24)."""
    text = position_text(fen)
    label = diagram_label(fen, caption, move, flipped)
    return f"{label} {text}" if text else label


def _position_details_html(fen):
    text = position_text(fen)
    if not text:
        return ""
    return (f'<details class="diagram-text"><summary>Posição em texto</summary>'
            f"<p>{html.escape(text)}</p></details>")


def render_diagram_html(
    fen,
    output_dir="Diagrams",
    base_name="diagram",
    idx=1,
    size=360,
    style=CLASSIC_DIAGRAM_STYLE,
    web_root=".",
    use_cache=True,
    caption=None,
    move=None,
    flipped=False,
):
    normalized_style = normalize_diagram_style(style)
    # Legenda dentro do bloco do diagrama: na impressao nao se separa do tabuleiro.
    caption_html = f'<figcaption class="diagram-caption">{html.escape(caption)}</figcaption>' if caption else ""
    # A posicao em texto vem logo depois da figura: dentro dela, depois da legenda, o HTML e o
    # EPUB ficam invalidos (a legenda tem de ser o primeiro ou o ultimo filho; epubcheck RSC-005).
    details_html = _position_details_html(fen)
    label = html.escape(diagram_label(fen, caption, move, flipped))
    fen_attr = html.escape(fen)
    # data-flipped: quem le o HTML (a janela, outro programa) sabe a orientacao sem recalcular.
    flip_attr = ' data-flipped="true"' if flipped else ""

    if normalized_style == CLASSIC_DIAGRAM_STYLE:
        cache_key = diagram_cache_key(fen, normalized_style, size, flipped) if use_cache else None
        svg_path, png_path = generate_complete_diagram(
            fen,
            output_dir=output_dir,
            base_name=base_name,
            idx=idx,
            size=size,
            cache_key=cache_key,
            flipped=flipped,
        )
        rel_path = os.path.relpath(svg_path, web_root).replace("\\", "/")
        return {
            "style": normalized_style,
            "html": (
                f'<figure class="diagram"><img src="{html.escape(rel_path)}" '
                f'alt="{label}" data-fen="{fen_attr}"{flip_attr}>{caption_html}</figure>{details_html}'
            ),
            "asset": {
                "fen": fen,
                "svg_path": svg_path,
                "png_path": png_path,
                "web_path": rel_path,
            },
        }

    spec = get_diagram_font_spec(normalized_style)
    font_family = html.escape(spec["css_font_family"])
    font_file = html.escape(spec["font_filename"])
    diagram_text = html.escape(build_font_diagram_text(fen, normalized_style, flipped), quote=False)
    return {
        "style": normalized_style,
        "html": (
            '<figure class="diagram diagram--merida">'
            f'<pre class="chess-merida-diagram" role="img" aria-label="{label}" data-fen="{fen_attr}"{flip_attr} '
            f'style="font-family: &quot;{font_family}&quot;, monospace;" '
            f'data-font-family="{font_family}" data-font-file="{font_file}">{diagram_text}</pre>'
            f"{caption_html}</figure>{details_html}"
        ),
        "asset": None,
    }
