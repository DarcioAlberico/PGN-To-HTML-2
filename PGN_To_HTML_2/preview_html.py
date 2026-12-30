# -*- coding: utf-8 -*-
"""Texto do HTML para o editor e para a previa da janela (Interface Grafica 2.1).

Sem Qt: a janela passa o que antes lia dos widgets (modo da previa, posicao do
cursor, tamanho do documento, pasta das fontes, diagramas gerados). Saiu de
pgn_qt_window sem mudar o comportamento; os testes de caracterizacao do G0
continuam valendo pela janela, e tests/test_preview_html.py testa aqui.
"""
import base64
import os
import re
from pathlib import Path

try:
    from . import page_size
except ImportError:
    import page_size

# M25: acima disto a previa carrega so a secao do cursor.
LARGE_CHARS = 45000
LARGE_LINES = 900
PARTIAL_TARGET_CHARS = 6000
HELPER_STYLE_ID = "codex-viewer-helper-style"
SKIPPED_TAGS = {"html", "head", "body", "meta", "link", "style", "script", "title"}

_STYLE_BLOCK = re.compile(r"<style\b[^>]*>.*?</style>", re.IGNORECASE | re.DOTALL)
_HEAD_END = re.compile(r"</head>", re.IGNORECASE)


def is_large(text, line_count):
    return len(text) > LARGE_CHARS or line_count > LARGE_LINES


def extract_css(html_text):
    match = re.search(r"<style\b[^>]*>(.*?)</style>", html_text, re.IGNORECASE | re.DOTALL)
    return match.group(1).strip() if match else ""


def merge_css(html_text, css_text):
    style_block = f"<style>{css_text or ''}</style>"
    if _STYLE_BLOCK.search(html_text):
        return _STYLE_BLOCK.sub(lambda _match: style_block, html_text, count=1)
    if _HEAD_END.search(html_text):
        return _HEAD_END.sub(lambda _match: style_block + "</head>", html_text, count=1)
    return style_block + html_text


def format_for_editor(html_text):
    """Uma linha em branco entre tags de bloco (fora do <style>); brancos seguidos viram um."""
    if not html_text.strip():
        return html_text
    formatted_lines = []
    previous_nonempty = ""
    in_style_block = False
    for line in html_text.splitlines():
        stripped = line.strip()
        last_is_text = bool(formatted_lines) and formatted_lines[-1] != ""
        if not stripped:
            if last_is_text:
                formatted_lines.append("")
            continue
        if last_is_text and not in_style_block and _tag_follows_tag(previous_nonempty, stripped):
            formatted_lines.append("")
        formatted_lines.append(line)
        in_style_block = _inside_style_after(stripped.lower(), in_style_block)
        previous_nonempty = stripped
    return "\n".join(formatted_lines)


def _tag_follows_tag(previous_line, line):
    """A linha abre uma tag logo depois de uma linha que fechou outra: ganha linha em branco."""
    return line.startswith("<") and previous_line.endswith(">")


def _inside_style_after(lower_line, in_style_block):
    """Se a linha deixa o editor dentro de um bloco <style> (abre sem fechar na mesma linha)."""
    starts_style = "<style" in lower_line
    ends_style = "</style>" in lower_line
    if starts_style and not ends_style:
        return True
    if in_style_block and ends_style:
        return False
    return in_style_block


_MODE_CSS = {
    "a4": (
        "html{background:@DESK@;}"
        "body{background:#fff;max-width:794px;min-height:1123px;"
        "margin:28px auto;padding:56px;box-shadow:0 3px 18px rgba(0,0,0,.24);}"
    ),
    "ereader": (
        "body{max-width:620px;margin:28px auto;padding:0 18px;"
        "font-size:20px;line-height:1.9;background:#fffdf7;}"
        "p.mainline{text-align:left;}"
    ),
}


# Modelos de editora: a folha A4 simulada mostra as colunas e a letra da impressao (publisher.css).
_COLUMNS_VARIABLE = "--book-columns"
_COLUMNS_CSS = (
    f".game{{columns:var({_COLUMNS_VARIABLE});column-gap:var(--book-column-gap);}}"
    "body{font-size:var(--book-print-size);}.diagram,.headers{break-inside:avoid;}"
)


# Livro em outro formato que nao o A4: a folha simulada tem o tamanho, a margem e a letra dele.
_PAGE_VARIABLE = "--book-page-width"
_PAGE_CSS = (
    f"body{{box-sizing:border-box;max-width:var({_PAGE_VARIABLE});min-height:var(--book-page-height);"
    f"padding:var(--book-page-margin);{page_size.FONT_CSS}}}{page_size.DIAGRAM_CSS}"
)


def _mode_css(mode, html_text, desk):
    css = _MODE_CSS.get(mode, "").replace("@DESK@", desk)
    if mode == "a4":
        css += _COLUMNS_CSS if _COLUMNS_VARIABLE in html_text else ""
        css += _PAGE_CSS if _PAGE_VARIABLE in html_text else ""
    return css


def inject_helper_style(html_text, mode="normal", desk="#9AA5B1", outline="#B7791F"):
    """Destaque da linha sincronizada e moldura do modo simulado (Folha impressa, Tela estreita).
    desk e outline: tokens preview.desk e preview.sync.outline do modo de cor (G4); o livro
    em si nao escurece."""
    if HELPER_STYLE_ID in html_text:
        return html_text
    helper_style = (
        f'<style id="{HELPER_STYLE_ID}">'
        f'[data-source-selected="1"]{{outline:2px solid {outline};'
        'background:rgba(255,243,163,0.25);}'
        f'{_mode_css(mode, html_text, desk)}'
        '</style>'
    )
    if _HEAD_END.search(html_text):
        return _HEAD_END.sub(lambda _match: helper_style + "</head>", html_text, count=1)
    return helper_style + html_text


def inject_source_line_markers(html_text):
    """data-source-line em cada tag: o clique na previa acha a linha do editor."""
    marked_lines = []
    tag_pattern = re.compile(r"<([A-Za-z][\w:-]*)(?=[\s>/])")
    for line_number, line in enumerate(html_text.splitlines(), start=1):
        def add_marker(match, number=line_number):
            if match.group(1).lower() in SKIPPED_TAGS:
                return match.group(0)
            return f'<{match.group(1)} data-source-line="{number}"'

        marked_lines.append(tag_pattern.sub(add_marker, line))
    return "\n".join(marked_lines)


def find_line_for_anchor(text, anchor):
    """Linha (1...) do elemento com id=anchor, ou None."""
    if not anchor:
        return None
    pattern = re.compile(rf'\bid=(["\']){re.escape(anchor)}\1')
    for line_number, line in enumerate(text.splitlines(), start=1):
        if pattern.search(line):
            return line_number
    return None


def _data_url(path, media_type):
    with open(path, "rb") as file_obj:
        return f"data:{media_type};base64," + base64.b64encode(file_obj.read()).decode("ascii")


def rewrite_font_urls(html_text, font_dir, media_type_for):
    """url(Fonts/X) -> fonte embutida (data:), ou file:// se nao der para ler."""

    def replace_font_url(match):
        quote = match.group(1) or '"'
        file_name = match.group(2)
        font_path = os.path.join(font_dir, file_name)
        font_format = "opentype" if os.path.splitext(file_name)[1].lower() == ".otf" else "truetype"
        if os.path.isfile(font_path):
            try:
                url = _data_url(font_path, media_type_for(file_name))
                return f'url({quote}{url}{quote}) format("{font_format}")'
            except OSError:
                pass
        return f'url({quote}{Path(font_path).as_uri()}{quote}) format("{font_format}")'

    # O format(...) que ja vier depois da url e consumido: a troca escreve o seu, e
    # dois format seguidos invalidam a declaracao src do @font-face.
    return re.sub(
        r'url\((["\']?)Fonts/([^"\')]+)\1\)(?:\s*format\([^)]*\))?',
        replace_font_url,
        html_text,
        flags=re.IGNORECASE,
    )


def _asset_paths(assets):
    paths = {}
    for asset in assets or ():
        for asset_path in (asset.svg_path, asset.png_path):
            if not asset_path or not os.path.isfile(asset_path):
                continue
            file_name = os.path.basename(asset_path)
            paths[f"Diagrams/{file_name}"] = asset_path
            paths[file_name] = asset_path
        if asset.web_path and asset.svg_path and os.path.isfile(asset.svg_path):
            paths[asset.web_path.replace("\\", "/")] = asset.svg_path
    return paths


def rewrite_diagram_urls(html_text, assets):
    """src=Diagrams/X -> imagem embutida, para a previa nao depender da pasta de saida."""
    paths = _asset_paths(assets)
    if not paths:
        return html_text

    def replace_src(match):
        quote = match.group(1)
        src = match.group(2).replace("\\", "/")
        asset_path = paths.get(src) or paths.get(os.path.basename(src))
        if not asset_path:
            return match.group(0)
        media_type = "image/svg+xml" if asset_path.lower().endswith(".svg") else "image/png"
        try:
            return f"src={quote}{_data_url(asset_path, media_type)}{quote}"
        except OSError:
            return match.group(0)

    return re.sub(r'src=(["\'])(Diagrams/[^"\']+\.(?:svg|png))\1', replace_src, html_text, flags=re.IGNORECASE)


def split_body(html_text):
    """Partes do <body> separadas por <hr> (uma por partida), com as posicoes de inicio."""
    body_match = re.search(r"(<body\b[^>]*>)(.*?)(</body>)", html_text, re.IGNORECASE | re.DOTALL)
    if not body_match:
        return None
    body_content = body_match.group(2)
    parts, separators, part_starts = [], [], []
    last_end = 0
    for match in re.finditer(r"<hr\b[^>]*>", body_content, re.IGNORECASE):
        part_starts.append(last_end)
        parts.append(body_content[last_end:match.start()])
        separators.append(match.group(0))
        last_end = match.end()
    part_starts.append(last_end)
    parts.append(body_content[last_end:])
    return {
        "prefix": html_text[:body_match.start(2)],
        "suffix": html_text[body_match.end(2):],
        "parts": parts,
        "separators": separators,
        "part_starts": part_starts,
        "body_start": body_match.start(2),
    }


def _part_at(part_starts, offset):
    index = 0
    for position, start in enumerate(part_starts):
        if start > offset:
            break
        index = position
    return index


def _partial_range(original, current, target_chars=PARTIAL_TARGET_CHARS):
    """Partes vizinhas da atual, de cada lado, ate chegar perto de target_chars."""
    parts, separators = original["parts"], original["separators"]
    start = end = current
    size = len(parts[current].strip())
    while size < target_chars and (start > 0 or end < len(parts) - 1):
        candidates = []
        if start > 0:
            added = len(separators[start - 1]) + len(parts[start - 1].strip())
            candidates.append((abs(target_chars - (size + added)), added, "left"))
        if end < len(parts) - 1:
            added = len(separators[end]) + len(parts[end + 1].strip())
            candidates.append((abs(target_chars - (size + added)), added, "right"))
        _, added, side = min(candidates, key=lambda item: (item[0], item[1]))
        size += added
        if side == "left":
            start -= 1
        else:
            end += 1
    return start, end


def build_viewer_html(html_text, *, mode="normal", large=False, cursor=0, force_full=False,
                      font_dir="", media_type_for=lambda name: "font/ttf", assets=()):
    """HTML que vai para a previa e se ela e 'completo' ou 'parcial' (M25)."""
    marked = rewrite_diagram_urls(inject_helper_style(inject_source_line_markers(html_text), mode), assets)

    def done(text, kind):
        return rewrite_font_urls(text, font_dir, media_type_for), kind

    if force_full or not large:
        return done(marked, "completo")
    original, marked_split = split_body(html_text), split_body(marked)
    if not original or not marked_split or len(original["parts"]) != len(marked_split["parts"]):
        return done(marked, "completo")
    current = _part_at(original["part_starts"], max(0, cursor - original["body_start"]))
    start, end = _partial_range(original, current)
    selected = []
    for index in range(start, end + 1):
        if selected:
            selected.append(marked_split["separators"][index - 1])
        selected.append(marked_split["parts"][index])
    body = "".join(selected).strip() or marked_split["parts"][current]
    return done(marked_split["prefix"] + body + marked_split["suffix"], "parcial")
