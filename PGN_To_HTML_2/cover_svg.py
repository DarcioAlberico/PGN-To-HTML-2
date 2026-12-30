# -*- coding: utf-8 -*-
"""Capa desenhada pelo usuario (ou por uma IA) em SVG, no lugar de um modelo do catalogo.

O desenho usa a folha da capa (viewBox 0 0 1200 1697, A4) e so o que o QtSvg e os navegadores
desenham igual. Quatro atalhos poupam o que e dificil de acertar a mao:

    {title} {subtitle} {author} {publisher}      os textos do livro, dentro de <text> e <text-box>
    <text-box x y width size ...>texto</text-box>  quebra linhas e encolhe a letra ate caber
    <chess-piece piece="N" x y size fill detail/>  peca do diagrama; com fill, recolorida
    <chess-board fen x y size light dark/>         diagrama com a posicao
    <image href="@image" x y width height/>        a imagem do projeto (cover.image), recortada

A capa vai dentro do HTML do livro: so passam elementos e atributos conhecidos (nada de script,
de evento nem de endereco externo).
"""
import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

import chess

try:
    from . import cover, plain_text
except ImportError:
    import cover
    import plain_text

TAGS = {"g", "defs", "rect", "circle", "ellipse", "line", "polyline", "polygon", "path", "text", "image", "use",
        "linearGradient", "radialGradient", "stop"}
HELPERS = {"text-box", "chess-piece", "chess-board"}
IGNORED = {"title", "desc", "metadata"}  # a capa ganha o titulo e a descricao do livro
ALTERNATIVES = {
    "tspan": "use um <text> por linha ou <text-box>",
    "style": "ponha as cores e fontes como atributos de cada elemento",
    "filter": "desenhe a sombra com formas semitransparentes (fill-opacity)",
    "clipPath": "cubra as sobras com formas por cima",
    "mask": "cubra as sobras com formas por cima",
    "foreignObject": "use <text-box> para texto corrido",
}
TEXT_ATTRIBUTES = ("font-family", "font-size", "font-weight", "fill", "text-anchor", "font-style", "letter-spacing")
TEXT_DEFAULTS = {"font-family": "Georgia, serif", "font-size": "40", "fill": "#000000", "text-anchor": "start"}
DATA_IMAGE = re.compile(r"data:image/(?:png|jpeg);base64,[A-Za-z0-9+/=\s]+")
ANCHORS = {"left": "start", "center": "middle", "right": "end"}


class CoverSvgError(ValueError):
    """O SVG da capa tem algo que o programa nao aceita."""

    def __init__(self, message):
        super().__init__(f"cover.svg: {message}")


@dataclass
class Composed:
    svg: str
    notes: list = field(default_factory=list)  # o que provavelmente ficou errado, sem impedir a capa


def compose(svg_text, text, image_path="", focus=(0.5, 0.5)):
    """Composed com o SVG final (atalhos resolvidos) de um desenho do usuario. text: cover.CoverText."""
    root = _parse(svg_text)
    composer = _Composer(text, image_path, focus)
    body = "".join(composer.element(child, {}, False) for child in root)
    label = html.escape(cover.alt_text(text), quote=True)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" version="1.1" '
           f'viewBox="0 0 {cover.WIDTH} {cover.HEIGHT}" role="img" aria-label="{label}"><title>{label}</title>{body}</svg>')
    return Composed(svg, composer.notes + composer.missing_texts())


def _parse(svg_text):
    if re.search(r"<!(?:DOCTYPE|ENTITY)", svg_text, re.IGNORECASE):
        raise CoverSvgError("tire o <!DOCTYPE> do começo do arquivo.")
    # href="@image" sem declarar o prefixo e comum em SVG escrito a mao.
    if "xlink:" in svg_text and "xmlns:xlink" not in svg_text:
        svg_text = svg_text.replace("<svg", '<svg xmlns:xlink="http://www.w3.org/1999/xlink"', 1)
    try:
        root = ET.fromstring(svg_text.lstrip("\ufeff \t\r\n").encode("utf-8"))
    except (ET.ParseError, ValueError, LookupError) as exc:
        raise CoverSvgError(f"o XML está malformado ({exc}).") from exc
    if _local(root.tag) != "svg":
        raise CoverSvgError("o elemento de fora precisa ser <svg>.")
    box = [_number(value, "viewBox") for value in re.split(r"[\s,]+", root.get("viewBox", "").strip()) if value]
    if box != [0, 0, cover.WIDTH, cover.HEIGHT]:
        raise CoverSvgError(f'use viewBox="0 0 {cover.WIDTH} {cover.HEIGHT}" (a folha A4 da capa).')
    return root


def _local(tag):
    return tag.rpartition("}")[2] if isinstance(tag, str) else ""


def _number(value, name):
    try:
        return float(re.sub(r"px$", "", str(value).strip()))
    except ValueError:
        raise CoverSvgError(f"{name}: número inválido: {value!r}.") from None


def _attributes(element):
    """{nome: valor}, com as declaracoes de style como atributos; recusa o que nao pode ir no livro."""
    values = {_local(name): value for name, value in element.attrib.items()}
    for declaration in values.pop("style", "").split(";"):
        name, separator, value = declaration.partition(":")
        if separator:
            values[name.strip()] = value.strip()
    values.pop("class", None)
    for name, value in values.items():
        if not re.fullmatch(r"[A-Za-z][\w.-]*", name) or name.lower().startswith("on"):
            raise CoverSvgError(f"atributo não aceito: {name}.")
        if re.search(r"url\((?!['\"]?#)", value.replace(" ", ""), re.IGNORECASE):
            raise CoverSvgError(f"{name}: só vale url(#id) de algo do próprio desenho.")
    return values


def _tag(name, attributes, content=""):
    values = "".join(f' {key}="{html.escape(str(value), quote=True)}"' for key, value in attributes.items())
    return f"<{name}{values}>{content}</{name}>" if content else f"<{name}{values}/>"


class _Composer:
    def __init__(self, text, image_path, focus):
        self.texts = {name: plain_text.clean(getattr(text, name)).strip()
                      for name in ("title", "subtitle", "author", "publisher")}
        self.image_path, self.focus = image_path, focus
        self.notes, self.written = [], []

    # -- estrutura
    def element(self, element, inherited, transformed):
        tag = _local(element.tag)
        if not tag or tag in IGNORED:  # comentario XML ou metadado
            return ""
        if tag not in TAGS | HELPERS:
            hint = f" ({ALTERNATIVES[tag]})" if tag in ALTERNATIVES else ""
            raise CoverSvgError(f"elemento não aceito: <{tag}>{hint}.")
        attributes = _attributes(element)
        inherited = {**inherited, **{key: attributes[key] for key in TEXT_ATTRIBUTES if key in attributes}}
        transformed = transformed or "transform" in attributes
        special = {"text": self._text, "text-box": self._text_box}.get(tag)
        if special:
            if len(element):
                raise CoverSvgError(f"<{tag}> só pode ter texto dentro ({ALTERNATIVES['tspan']}).")
            return special(attributes, inherited, self._fill_in(element.text or ""), transformed)
        special = {"image": self._image, "use": self._use, "chess-piece": self._piece,
                   "chess-board": self._board}.get(tag)
        if special:
            return special(attributes)
        return _tag(tag, attributes, "".join(self.element(child, inherited, transformed) for child in element))

    def _fill_in(self, content):
        """Troca {title}, {author}... pelos textos do livro, numa passada so."""
        filled = re.sub(r"\{(title|subtitle|author|publisher)\}", lambda match: self.texts[match.group(1)], content)
        return " ".join(plain_text.clean(filled).split())

    # -- texto
    def _write(self, attributes, content, transformed):
        """<text> com os atributos na ordem que cover_raster.text_contrasts le; girado ou movido, a posicao
        no papel e outra, e a ordem diferente (transform antes) o deixa fora dessa medida."""
        self.written.append(content)
        values = {**TEXT_DEFAULTS, **attributes}
        values["font-size"] = _format(_number(values["font-size"], "font-size"))
        x, y = _number(values.get("x", 0), "x"), _number(values.get("y", 0), "y")
        first = {"x": _format(x), "y": _format(y)}
        if transformed:
            first = {"transform": values.get("transform", "translate(0,0)"), **first}
        else:
            self._check_bounds(x, y, values, content)
        order = [key for key in TEXT_ATTRIBUTES if key in values]
        rest = {key: value for key, value in values.items() if key not in (*order, "x", "y", "transform")}
        return _tag("text", {**first, **{key: values[key] for key in order}, **rest}, html.escape(content))

    def _check_bounds(self, x, y, values, content):
        size = float(values["font-size"])
        spacing = _number(values.get("letter-spacing", 0), "letter-spacing") / size if size else 0
        width = cover.text_measure(values["font-family"], values.get("font-weight", "400"),
                                   values.get("font-style") == "italic", letter_spacing=spacing)(content, size)
        left = {"middle": x - width / 2, "end": x - width}.get(values["text-anchor"], x)
        if left < 0 or left + width > cover.WIDTH or y - size * 0.7 < 0 or y > cover.HEIGHT:
            self.notes.append(f'O texto "{content[:60]}" sai da folha.')

    def _text(self, attributes, inherited, content, transformed):
        return self._write({**inherited, **attributes}, content, transformed) if content else ""

    def _text_box(self, attributes, inherited, content, transformed):
        if not content:
            return ""
        box = _TextBox({**inherited, **attributes})
        return "".join(self._write(line, line_text, transformed) for line, line_text in box.lines(content))

    def missing_texts(self):
        shown = " ".join(self.written).casefold()
        names = {"title": "título", "author": "autor"}
        return [f"A capa não mostra o {label} do livro." for name, label in names.items()
                if not all(word in shown for word in self.texts[name].casefold().split())]

    # -- figuras
    def _image(self, attributes):
        width, height = (_number(attributes.get(name, 0), name) for name in ("width", "height"))
        href = attributes.pop("href", "")
        if href == "@image":
            if not self.image_path:
                raise CoverSvgError('href="@image" precisa de cover.image no projeto.')
            href = cover.image_data_uri(self.image_path, max(1, width), max(1, height), self.focus)
        if not DATA_IMAGE.fullmatch(href):
            raise CoverSvgError('<image>: use href="@image" (a imagem de cover.image) ou data:image/png ou jpeg em base64.')
        return _tag("image", {**attributes, "xlink:href": href})

    def _use(self, attributes):
        href = attributes.pop("href", "")
        if not href.startswith("#"):
            raise CoverSvgError("<use>: só vale href=\"#id\" de algo do próprio desenho.")
        return _tag("use", {**attributes, "xlink:href": href})

    def _piece(self, attributes):
        symbol = attributes.get("piece", "")
        if symbol not in tuple("KQRBNPkqrbnp"):
            raise CoverSvgError(f"<chess-piece>: piece deve ser uma letra de KQRBNP (minúscula: preta), não {symbol!r}.")
        x, y, size = (_number(attributes.get(name, default), name) for name, default in (("x", 0), ("y", 0), ("size", 200)))
        if "fill" in attributes:
            markup = cover.piece(symbol, x, y, size, html.escape(attributes["fill"]),
                                 html.escape(attributes.get("detail", "#FFFFFF")))
        else:
            markup = cover.classic_piece(symbol, x, y, size)
        return self._wrapped(attributes, markup)

    def _board(self, attributes):
        board = cover.read_position(attributes.get("fen", chess.STARTING_FEN))
        if board is None:
            raise CoverSvgError(f"<chess-board>: FEN inválido: {attributes['fen']!r}.")
        x, y, size = (_number(attributes.get(name, default), name) for name, default in (("x", 0), ("y", 0), ("size", 800)))
        colors = (attributes.get("light", "#F0D9B5"), attributes.get("dark", "#B58863"))
        square = size / 8
        parts = [_tag("rect", {"x": _format(x + col * square), "y": _format(y + row * square), "width": _format(square),
                               "height": _format(square), "fill": colors[(row + col) % 2]})
                 for row in range(8) for col in range(8)]
        for index, man in board.piece_map().items():
            col, row = chess.square_file(index), 7 - chess.square_rank(index)
            parts.append(cover.classic_piece(man.symbol(), x + (col + 0.045) * square, y + (row + 0.045) * square,
                                             square * 0.91))
        return self._wrapped(attributes, "".join(parts))

    @staticmethod
    def _wrapped(attributes, markup):
        kept = {name: attributes[name] for name in ("transform", "opacity", "id") if name in attributes}
        return _tag("g", kept, markup)


def _format(value):
    return f"{value:.1f}"


class _TextBox:
    """Caixa de texto: quebra as linhas em width e diminui a letra ate caber em max-lines e height."""

    MIN_SIZE = 20
    OWN = ("width", "height", "size", "min-size", "align", "valign", "max-lines", "line-height", "uppercase")

    def __init__(self, attributes):
        def number(name, default):
            return _number(attributes.get(name, default), name)

        self.x, self.y, self.width = number("x", 0), number("y", 0), number("width", cover.WIDTH)
        self.size = number("size", attributes.get("font-size", 60))
        self.min_size = min(self.size, number("min-size", self.MIN_SIZE))
        self.height, self.spacing = number("height", 0), number("line-height", 1.12)
        self.max_lines = max(1, int(number("max-lines", 4)))
        if min(self.width, self.size, self.min_size, self.spacing) <= 0:
            raise CoverSvgError("<text-box>: width, size, min-size e line-height precisam ser maiores que zero.")
        self.align, self.valign = attributes.get("align", "left"), attributes.get("valign", "top")
        if self.align not in ANCHORS or self.valign not in ("top", "middle", "bottom"):
            raise CoverSvgError("<text-box>: align é left, center ou right; valign é top, middle ou bottom.")
        self.uppercase = attributes.get("uppercase", "").lower() in ("true", "1", "yes")
        self.letter = number("letter-spacing", 0) / self.size
        self.style = {key: value for key, value in attributes.items()
                      if key not in (*self.OWN, "x", "y", "font-size", "text-anchor", "letter-spacing")}

    def _block_height(self, size, count):
        return size * self.spacing * count - size * (self.spacing - 1)

    def _fit(self, content):
        family = self.style.get("font-family", TEXT_DEFAULTS["font-family"])
        measure = cover.text_measure(family, self.style.get("font-weight", "400"),
                                     self.style.get("font-style") == "italic", letter_spacing=self.letter)
        size = self.size
        while True:
            size, lines = cover.fit_text(content, self.width, size, 0.56, self.max_lines, self.min_size, measure)
            if not self.height or self._block_height(size, len(lines)) <= self.height or size <= self.min_size:
                return size, lines
            size = max(self.min_size, size * 0.94)

    def lines(self, content):
        """[(atributos do <text>, texto)] de cada linha."""
        size, lines = self._fit(content.upper() if self.uppercase else content)
        spare = max(0, self.height - self._block_height(size, len(lines)))
        top = self.y + spare * {"top": 0, "middle": 0.5, "bottom": 1}[self.valign]
        x = self.x + self.width * {"left": 0, "center": 0.5, "right": 1}[self.align]
        style = {**self.style, "font-size": _format(size), "text-anchor": ANCHORS[self.align]}
        if self.letter:
            style["letter-spacing"] = _format(size * self.letter)
        return [({**style, "x": x, "y": top + size * 0.82 + index * size * self.spacing}, line)
                for index, line in enumerate(lines)]
