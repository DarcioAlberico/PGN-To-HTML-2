# -*- coding: utf-8 -*-
import os
import re
import html
import importlib.resources
from datetime import datetime
from functools import lru_cache

try:
    from . import book_index, chapters, chess_diagrams, css_vars, exercise_solutions, figurines, page_size, theme_presets
    from .game_html import format_pgn_date
    from .models import BookInfo
    from .safe_write import write_text
except ImportError:
    import book_index
    import chapters
    import chess_diagrams
    import css_vars
    import exercise_solutions
    import figurines
    import page_size
    import theme_presets
    from game_html import format_pgn_date
    from models import BookInfo
    from safe_write import write_text


STYLE_PRESETS = {
    "classic": ("Clássico", None),
    "modern": ("Moderno limpo", "modern.css"),
    "print-a4": ("Impressão A4", "print-a4.css"),
    "ereader": ("E-reader", "ereader.css"),
    "tactics": ("Estudo tático", "tactics.css"),
    "manuscript": ("Manuscrito editorial", "manuscript.css"),
    "contrast": ("Alto contraste", "contrast.css"),
    "magazine": ("Revista enxadrista", "magazine.css"),
    "green-board": ("Tabuleiro verde", "green-board.css"),
    "minimal": ("Minimalista amplo", "minimal.css"),
    "manuscript-flat-comments": ("Manuscrito editorial - comentários limpos", ("manuscript.css", "comments-flat.css")),
    "contrast-flat-comments": ("Alto contraste - comentários limpos", ("contrast.css", "comments-flat.css")),
    "magazine-flat-comments": ("Revista enxadrista - comentários limpos", ("magazine.css", "comments-flat.css")),
    "green-board-flat-comments": ("Tabuleiro verde - comentários limpos", ("green-board.css", "comments-flat.css")),
    "minimal-flat-comments": ("Minimalista amplo - comentários limpos", ("minimal.css", "comments-flat.css")),
    "classic-plain": ("Clássico sem fundo", "comments-plain.css"),
    "modern-plain": ("Moderno limpo sem fundo", ("modern.css", "comments-plain.css")),
    "print-a4-plain": ("Impressão A4 sem fundo", ("print-a4.css", "comments-plain.css")),
    "ereader-plain": ("E-reader sem fundo", ("ereader.css", "comments-plain.css")),
    "tactics-plain": ("Estudo tático sem fundo", ("tactics.css", "comments-plain.css")),
}


CSS = """
/* Variaveis do livro (UI-RF-22): os temas so redefinem estas. */
:root {
    --book-bg: #fbf7ef;
    --book-ink: #222;
    --book-muted: #555;
    --book-caption: #555;
    --book-rule: #444;
    --book-rule-width: 2px;
    --book-toc-rule: #444;
    --book-accent: #222;
    --book-comment-bg: #f3efe3;
    --book-comment-border: #8c8c8c;
    --book-comment-border-width: 4px;
    --book-comment-indent: 20px;
    --book-comment-pad: 12px 18px;
    --book-comment-space: 22px;
    --book-comment-style: italic;
    --book-variant-bg: #f8f6ee;
    --book-variant-border: #d4c59a;
    --book-variant-border-width: 4px;
    --book-variant-indent: 35px;
    --book-variant-pad: 12px 16px;
    --book-variant-space: 18px;
    --book-variant-style: italic;
    --book-exercise-bg: #fffaf0;
    --book-exercise-border: #d6b656;
    --book-diagram-border: #444;
    --book-notice-warning-fg: #7f6436;
    --book-notice-warning-bg: #fcf8e3;
    --book-notice-warning-border: #d6b656;
    --book-notice-error-fg: #9a3e3c;
    --book-notice-error-bg: #f2dede;
    --book-notice-error-border: #d9534f;
    --book-notice-info-fg: #2d6682;
    --book-notice-info-bg: #d9edf7;
    --book-notice-info-border: #5bc0de;
    --book-font-body: "Georgia", "Palatino Linotype", serif;
    --book-font-ui: sans-serif;
    --book-measure: 720px;
    --book-space: 70px;
    --book-gutter: 30px;
    --book-size: 112.5%; /* 18px com o tamanho padrao; segue o tamanho escolhido pelo leitor */
    --book-leading: 1.75;
}

.diagram {
    margin: 25px 0 35px;
    text-align: center;
}

.diagram-caption {
    margin: 6px 0 0;
    font-style: italic;
    font-size: 0.9em;
    color: var(--book-caption);
}

.diagram-text {
    max-width: 30em;
    margin: 8px auto 0;
    font-size: 0.85em;
    text-align: left;
    color: var(--book-muted);
}

.diagram-text summary {
    cursor: pointer;
}

.diagram-text p {
    margin: 4px 0 0;
}

.diagram img {
    max-width: 100%;
    border: 1px solid var(--book-diagram-border);
    box-shadow: 1px 1px 6px rgba(0,0,0,0.25);
    margin-top: 10px;
}

body {
    font-family: var(--book-font-body);
    max-width: var(--book-measure);
    margin: var(--book-space) auto;
    padding: 0 var(--book-gutter);
    background: var(--book-bg);
    color: var(--book-ink);
    line-height: var(--book-leading);
    font-size: var(--book-size);
    hyphens: auto;
}

/* Folha de rosto (UI-RF-20) */
.book-title {
    text-align: center;
    margin: 40px 0 70px;
}

.book-title h1 {
    font-size: 2.4em;
    font-variant: small-caps;
    letter-spacing: 1px;
    line-height: 1.2;
    margin: 0 0 12px;
    text-wrap: balance;
}

.book-title p {
    margin: 6px 0;
}

.book-title .book-subtitle {
    font-style: italic;
    font-size: 1.2em;
}

.book-title .book-author {
    font-size: 1.25em;
    margin-top: 28px;
}

.book-title .book-meta,
.book-title .book-publisher {
    color: var(--book-muted);
    font-size: 0.95em;
}

.book-title .book-publisher {
    font-variant: small-caps;
    letter-spacing: 1px;
    margin-top: 28px;
}

@media print {
    .book-title { break-after: page; page-break-after: always; padding-top: 25vh; }
}

/* Cabeçalho */
.headers {
    margin: 60px 0 30px;
    padding-bottom: 12px;
    border-bottom: var(--book-rule-width) solid var(--book-rule);
    font-variant: small-caps;
    letter-spacing: 0.5px;
    font-size: 1.3em;
}

.headers .info {
    font-size: 0.85em;
    color: var(--book-muted);
    font-variant: normal;
    margin-top: 5px;
}

/* Mainline */
p.mainline {
    margin: 14px 0;
    text-align: justify;
    font-weight: bold;
}

/* Comentários (parágrafo fora de variantes) */
p.comment {
    margin: var(--book-comment-space) 0 var(--book-comment-space) var(--book-comment-indent);
    padding: var(--book-comment-pad);
    background: var(--book-comment-bg);
    border-left: var(--book-comment-border-width) solid var(--book-comment-border);
    font-style: var(--book-comment-style);
    text-align: justify;
}

/* Comentários inline dentro de variantes */
.cmt {
    font-style: italic;
    color: var(--book-muted);
}

/* Variantes */
p.variant {
    margin: var(--book-variant-space) 0 var(--book-variant-space) var(--book-variant-indent);
    padding: var(--book-variant-pad);
    background: var(--book-variant-bg);
    border-left: var(--book-variant-border-width) solid var(--book-variant-border);
    font-style: var(--book-variant-style);
    text-align: justify;
}


/* Separador entre partidas */
hr {
    border: none;
    border-top: 2px dotted #aaa;
    margin: 90px 0;
}

/* Rodapé */
footer {
    text-align: center;
    margin: 100px 0 40px;
    font-size: 0.85em;
    color: #666; /* AA sobre os fundos claros dos temas */
    font-style: italic;
}

footer p {
    margin: 0.3em 0;
}

/* Botões de Análise */
.analysis-links {
    text-align: center;
    margin-top: 10px;
    margin-bottom: 30px;
}

.analysis-links a {
    display: inline-block;
    margin: 0 8px;
    padding: 6px 14px;
    text-decoration: none;
    color: white;
    border-radius: 4px;
    font-size: 0.875rem;
    font-weight: bold;
    font-family: var(--book-font-ui);
    box-shadow: 1px 1px 3px rgba(0,0,0,0.3);
}
.analysis-links a:hover {
    filter: brightness(1.1);
    transform: translateY(-1px);
}

.lichess-btn { background-color: #363636; border-bottom: 2px solid #1b1b1b; }
.chesscom-btn { background-color: #4e7a2c; border-bottom: 2px solid #3a5c21; } /* AA: 5,07:1 com texto branco */

.engine-eval {
    display: inline-block;
    margin-left: 4px;
    padding: 1px 5px;
    border-radius: 6px;
    background: #eef3f8;
    color: #2c3e50;
    border: 1px solid #d5e0ea;
    font-size: 0.78em;
    font-family: Arial, sans-serif;
    vertical-align: baseline;
}

.toc {
    margin: 20px 0 60px;
    padding-bottom: 28px;
    border-bottom: 2px solid var(--book-toc-rule);
}

.toc h1, .toc h2 {
    font-size: 1.55em;
    font-variant: small-caps;
    margin: 0 0 18px;
}

.toc ol {
    margin: 0;
    padding-left: 24px;
}

.toc li {
    margin: 8px 0;
}

.toc a {
    color: #222;
    text-decoration: none;
    border-bottom: 1px dotted #777;
}

.toc .toc-meta {
    color: #666;
    font-size: 0.9em;
}

.exercise {
    margin: 42px 0;
    padding: 18px 20px;
    background: var(--book-exercise-bg);
    border: 1px solid var(--book-exercise-border);
}

.exercise h2, .exercise h3 {
    margin: 0 0 14px;
    font-size: 1.2em;
}

.exercise-question {
    font-weight: bold;
}

.exercise-solution {
    margin-top: 12px;
}

"""


def get_css_preset_options():
    return [(label, key) for key, (label, _filename) in STYLE_PRESETS.items()]


def _find_style_path(filename):
    """Temas sao recursos do pacote, como as fontes (RNF-06): <pacote>/styles."""
    path = importlib.resources.files(__package__ or __name__) / "styles" / filename
    if not path.is_file():
        raise FileNotFoundError(f"Tema CSS não encontrado: {filename}")
    return os.path.abspath(str(path))


@lru_cache(maxsize=None)
def _load_preset_override(preset):
    filenames = theme_presets.preset_files(*theme_presets.split_preset(normalize_css_preset(preset)))
    css_parts = []
    for filename in filenames:
        style_path = _find_style_path(filename)
        with open(style_path, "r", encoding="utf-8") as file_obj:
            css_parts.append(file_obj.read().strip())
    return "\n\n".join(part for part in css_parts if part)


def normalize_css_preset(preset):
    preset_key = (preset or "classic").strip().lower()
    aliases = {
        "": "classic",
        "classico": "classic",
        "clássico": "classic",
        "classic": "classic",
        "classic-plain": "classic-plain",
        "classico-sem-fundo": "classic-plain",
        "clássico-sem-fundo": "classic-plain",
        "modern": "modern",
        "moderno": "modern",
        "modern-plain": "modern-plain",
        "moderno-sem-fundo": "modern-plain",
        "print": "print-a4",
        "print-a4": "print-a4",
        "a4": "print-a4",
        "print-a4-plain": "print-a4-plain",
        "a4-sem-fundo": "print-a4-plain",
        "ereader": "ereader",
        "e-reader": "ereader",
        "kindle": "ereader",
        "ereader-plain": "ereader-plain",
        "e-reader-sem-fundo": "ereader-plain",
        "tactics": "tactics",
        "tatico": "tactics",
        "tático": "tactics",
        "manuscript": "manuscript",
        "manuscrito": "manuscript",
        "contrast": "contrast",
        "contraste": "contrast",
        "alto-contraste": "contrast",
        "magazine": "magazine",
        "revista": "magazine",
        "green-board": "green-board",
        "verde": "green-board",
        "tabuleiro-verde": "green-board",
        "minimal": "minimal",
        "minimalista": "minimal",
        "noturno": "night",
        "jornal": "newspaper",
        "coluna-de-jornal": "newspaper",
        "caderno": "notebook",
        "caderno-de-estudo": "notebook",
        "sepia": "vintage",
        "sépia": "vintage",
        "antigo": "vintage",
        "tecnico": "technical",
        "técnico": "technical",
        "relatorio-tecnico": "technical",
        "letra-grande": "large-print",
        "compacto": "compact",
        "quality-chess": "publisher-quality",
        "quality-chess-treino": "publisher-course",
        "everyman": "publisher-everyman",
        "everyman-chess": "publisher-everyman",
        "new-in-chess": "publisher-nic",
        "gambit": "publisher-gambit",
        "thinkers": "publisher-thinkers",
        "solis": "publisher-solis",
        "manuscript-flat-comments": "manuscript-flat-comments",
        "manuscrito-comentarios-limpos": "manuscript-flat-comments",
        "contrast-flat-comments": "contrast-flat-comments",
        "contraste-comentarios-limpos": "contrast-flat-comments",
        "magazine-flat-comments": "magazine-flat-comments",
        "revista-comentarios-limpos": "magazine-flat-comments",
        "green-board-flat-comments": "green-board-flat-comments",
        "tabuleiro-verde-comentarios-limpos": "green-board-flat-comments",
        "minimal-flat-comments": "minimal-flat-comments",
        "minimalista-comentarios-limpos": "minimal-flat-comments",
        "tactics-plain": "tactics-plain",
        "tatico-sem-fundo": "tactics-plain",
        "tático-sem-fundo": "tactics-plain",
    }
    normalized = aliases.get(preset_key, preset_key)
    if not theme_presets.is_preset(normalized):
        raise ValueError(f"Tema CSS desconhecido: {preset}")
    return normalized


NIGHT_THEME = "night"
DARK_ADAPT_START = "/* pgn-to-html: modo escuro do leitor */"
DARK_ADAPT_END = "/* fim do modo escuro do leitor */"
_DARK_ADAPT_BLOCK = re.compile(re.escape(DARK_ADAPT_START) + r".*?" + re.escape(DARK_ADAPT_END) + r"\n?", re.S)


def _night_css():
    with open(_find_style_path(NIGHT_THEME + ".css"), "r", encoding="utf-8") as file_obj:
        return file_obj.read().strip()


def _light_print_css():
    """Impressao do Noturno sempre clara (UI-RF-25): as variaveis do CSS base dentro de @media print."""
    declarations = "".join(f"\n        {name}: {value};" for name, value in css_vars.root_variables(CSS).items())
    return (
        "@media print {\n    :root {" + declarations + "\n    }\n"
        "    .toc a { color: #222; border-bottom-color: #777; }\n"
        "    .toc .toc-meta, footer { color: #666; }\n"
        "    .diagram img { box-shadow: 1px 1px 6px rgba(0,0,0,0.25); }\n}\n"
    )


def dark_adapt_css():
    """Cores do Noturno so quando o leitor usa modo escuro, na tela (impressao fica clara)."""
    return (f"{DARK_ADAPT_START}\n@media screen and (prefers-color-scheme: dark) {{\n"
            f"{_night_css()}\n}}\n{DARK_ADAPT_END}\n")


def strip_dark_adapt(css_text):
    """Tira o bloco do modo escuro do leitor (o EPUB recebe as variaveis resolvidas, so as claras)."""
    return _DARK_ADAPT_BLOCK.sub("", css_text or "")


def build_css(
    diagram_style=chess_diagrams.CLASSIC_DIAGRAM_STYLE,
    font_href=None,
    preset="classic",
    dark_adapt=False,
):
    """CSS do livro: base, tema e estilo de comentario. dark_adapt: o livro escurece quando
    o leitor usa modo escuro (opcao "Adaptar ao modo escuro do leitor", UI-RF-25)."""
    normalized_style = chess_diagrams.normalize_diagram_style(diagram_style)
    merida_font_href = font_href or chess_diagrams.get_diagram_font_href(normalized_style)
    preset_css = _load_preset_override(preset)
    theme = theme_presets.split_preset(normalize_css_preset(preset))[0]
    css_parts = [CSS]
    if preset_css:
        css_parts.append("\n/* Tema */\n" + preset_css + "\n")
    if theme == NIGHT_THEME:
        css_parts.append(_light_print_css())
    elif dark_adapt:
        css_parts.append(dark_adapt_css())
    css_parts.append(chess_diagrams.get_additional_css(
        normalized_style,
        font_href=merida_font_href,
    ))
    return "\n".join(part for part in css_parts if part)


def load_css_preset(
    preset,
    diagram_style=chess_diagrams.CLASSIC_DIAGRAM_STYLE,
    font_href=None,
    dark_adapt=False,
):
    return build_css(diagram_style=diagram_style, font_href=font_href, preset=preset, dark_adapt=dark_adapt)


def ensure_diagram_font_css(css_text, diagram_style):
    css_text = css_text or ""
    normalized_style = chess_diagrams.normalize_diagram_style(diagram_style)
    if not chess_diagrams.uses_merida_style(normalized_style):
        return css_text

    for spec in chess_diagrams.get_diagram_font_specs():
        font_filename = spec["font_filename"]
        font_href = chess_diagrams.get_diagram_font_href(spec["style"])
        font_format = chess_diagrams.get_support_file_css_format(font_filename)
        css_text = re.sub(
            rf'src\s*:\s*url\((["\']?)[^)"\']*{re.escape(font_filename)}\1\)\s*(?:format\((["\']).*?\2\))?\s*;',
            f'src: url("{font_href}") format("{font_format}");',
            css_text,
            flags=re.IGNORECASE,
        )

    has_font_face = "@font-face" in css_text
    has_merida_rules = ".chess-merida-diagram" in css_text
    if has_font_face and has_merida_rules:
        return css_text

    support_css = chess_diagrams.get_diagram_font_css(
        normalized_style,
        font_href=chess_diagrams.get_diagram_font_href(normalized_style),
    ).strip()
    if not support_css:
        return css_text

    if not css_text.strip():
        return build_css(diagram_style=normalized_style)

    return css_text.rstrip() + "\n\n" + support_css + "\n"


# Regras que valem para qualquer tema ou CSS do usuario. Sem elas, um <pre> com
# linha longa (texto original de partida invalida) alarga a pagina no celular,
# e no PDF o titulo de um exercicio fica no pe de uma pagina e o diagrama na outra.
# Na impressao, os botoes Lichess/Chess.com nao servem (decisao do usuario).
# v2: foco, texto so para leitor de tela e tela estreita. CSS salvo com o guarda
# antigo recebe o novo no fim (as regras antigas ficam e sao sobrepostas).
# v6: a posicao em texto saiu de dentro da figura (EPUB valido); a margem volta a ser a de antes.
# v7: botoes de analise numa linha, centralizados, so com o nome do site.
# v8: a regra de tela estreita so na tela; a pagina de 17 x 24 cm tem menos de 600 px de texto. No papel, o
# cabecalho nao se separa da partida, nem a legenda do diagrama.
LAYOUT_GUARD_MARKER = "/* pgn-to-html: robustez de layout v8 */"
LAYOUT_GUARD_CSS = LAYOUT_GUARD_MARKER + """
h2.game-title { font: inherit; letter-spacing: inherit; margin: 0; }
.headers p.info { margin-bottom: 0; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; }
.chess-merida-diagram { white-space: pre; overflow-wrap: normal; overflow-x: auto; max-width: 100%; }
a:focus-visible, summary:focus-visible { outline: 2px solid var(--book-accent, currentColor); outline-offset: 2px; }
.notice { margin: 14px 0 22px; padding: 10px 14px; border-left: 4px solid; font-size: 0.92em; }
.notice--warning { color: var(--book-notice-warning-fg, #7f6436); background: var(--book-notice-warning-bg, #fcf8e3); border-left-color: var(--book-notice-warning-border, #d6b656); }
.notice--error { color: var(--book-notice-error-fg, #9a3e3c); background: var(--book-notice-error-bg, #f2dede); border-left-color: var(--book-notice-error-border, #d9534f); }
.notice--info { color: var(--book-notice-info-fg, #2d6682); background: var(--book-notice-info-bg, #d9edf7); border-left-color: var(--book-notice-info-border, #5bc0de); }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0; }
img, svg { max-width: 100%; height: auto; }
.exercise { break-inside: avoid; }
.analysis-links { display: flex; flex-wrap: wrap; justify-content: center; gap: 10px 16px; text-align: center; }
.analysis-links a { margin: 0; white-space: nowrap; }
@media print {
    .analysis-links, .diagram-text { display: none; }
    .headers { break-inside: avoid; break-after: avoid; }
    .diagram { break-inside: avoid; }
}
.diagram + .diagram-text { margin-top: -27px; margin-bottom: 35px; } /* 8 px depois da figura (margem 35 - 27) */
@media screen and (max-width: 600px) {
    body { margin: 24px auto; padding: 0 clamp(16px, 5vw, 30px); }
    p.mainline, p.comment, p.variant { text-align: left; }
    p.comment, p.variant { margin-left: 12px; }
}
"""


# Guarda ate a v7, em CSS salvo: valeria tambem na pagina impressa estreita.
_OLD_NARROW_RULE = "@media (max-width: 600px) {\n    body { margin: 24px auto;"


def ensure_layout_css(css_text):
    css_text = css_text or ""
    if LAYOUT_GUARD_MARKER in css_text:
        return css_text
    css_text = css_text.replace(_OLD_NARROW_RULE, _OLD_NARROW_RULE.replace("@media ", "@media screen and "))
    return css_text.rstrip() + "\n\n" + LAYOUT_GUARD_CSS


def ensure_figurine_css(css_text):
    """Figurinos dos lances tambem em CSS do usuario ou salvo antes deles."""
    css_text = css_text or ""
    if figurines.FIGURINE_CSS_MARKER in css_text:
        return css_text
    figurine_css = chess_diagrams.get_figurine_css()
    return css_text.rstrip() + "\n\n" + figurine_css if figurine_css else css_text


def finalize_css(css_text, diagram_style):
    """CSS pronto para publicar: fontes de diagrama e de figurinos e regras de layout garantidas."""
    return ensure_layout_css(ensure_figurine_css(ensure_diagram_font_css(css_text, diagram_style)))


def _escape_html(value):
    return html.escape(value or "")


def toc_meta_parts(summary):
    """Evento, local, data legivel e resultado: o mesmo no sumario do HTML e do DOCX (5.2)."""
    return [
        part
        for part in (
            getattr(summary, "event", ""),
            getattr(summary, "site", ""),
            format_pgn_date(getattr(summary, "date", "")),
            getattr(summary, "result", ""),
        )
        if part
    ]


def _toc_item(summary, position):
    """O numero e o da partida, como no titulo dela e nos indices; <ol> conta sozinho enquanto coincide."""
    title = _escape_html(summary.title)
    anchor = _escape_html(summary.anchor)
    meta_parts = toc_meta_parts(summary)
    meta_html = (
        f' <span class="toc-meta">{" • ".join(_escape_html(part) for part in meta_parts)}</span>'
        if meta_parts
        else ""
    )
    value = "" if summary.index == position else f' value="{summary.index}"'
    return f'<li{value}><a href="#{anchor}">{title}</a>{meta_html}</li>'


def _toc_items(parts):
    """Partidas do sumario; as de um capitulo ficam dentro dele, e a numeracao segue pelo livro inteiro."""
    items, count = [], 0
    for part in parts:
        # Cada <ol> recomeca do 1: dentro de um capitulo, a posicao conta a partir dele.
        games = [_toc_item(summary, position) for position, summary in enumerate(part.games, 1 if part.anchor else count + 1)]
        if part.anchor:
            inner = "<ol>" + "\n".join(games) + "</ol>" if games else ""
            games = [f'<li class="toc-chapter"><a href="#{part.anchor}">{_escape_html(part.title)}</a>{inner}</li>']
        items += games
        count += len(part.games)
    return "\n".join(items)


def build_toc_html(summaries, indexes=(), solutions=False, blocks=()):
    summaries = [summary for summary in (summaries or []) if getattr(summary, "anchor", "")]
    if not summaries:
        return ""

    return ('<nav class="toc" aria-labelledby="toc-title"><h2 id="toc-title">Sumário</h2><ol>'
            + _toc_items(chapters.parts(blocks, summaries)) + f"</ol>{book_index.toc_links_html(indexes)}{_SOLUTIONS_LINK if solutions else ''}</nav>")


def game_count_text(count):
    return f"{count} partida" if count == 1 else f"{count} partidas"


def title_page_lines(info, game_count):
    """(classe, texto) da folha de rosto depois do titulo; os vazios saem (UI-RF-20, B01)."""
    lines = (
        ("book-subtitle", getattr(info, "subtitle", "")),
        ("book-author", info.author),
        ("book-meta", game_count_text(game_count) if game_count else ""),
        ("book-publisher", getattr(info, "publisher", "")),
    )
    return [(css_class, text.strip()) for css_class, text in lines if text and text.strip()]


def title_page_html(info, game_count):
    """Folha de rosto: titulo, subtitulo, autor, numero de partidas e editora."""
    body = "".join(f'<p class="{css_class}">{_escape_html(text)}</p>'
                   for css_class, text in title_page_lines(info, game_count))
    return f'<header class="book-title"><h1>{_escape_html(info.title)}</h1>{body}</header>'


_SOLUTIONS_LINK = (f'<p class="toc-indexes print-only"><a href="#{exercise_solutions.SECTION_ID}">'
                   f"{exercise_solutions.TITLE}</a></p>")

RUNNING_TITLE = "--book-running-title"


def _running_title_attribute(css_text, title):
    """Titulo do livro para o alto das paginas impressas, so nos temas que o usam (publisher.css).

    Vai na tag <html>, que o @page herda, e nao no CSS: o editor de CSS da janela nao muda com o titulo."""
    if RUNNING_TITLE not in css_text:
        return ""
    text = " ".join((title or "").split()).replace("\\", "\\5c ").replace('"', "\\22 ")
    declaration = _escape_html(f'{RUNNING_TITLE}: "{text}"')
    return f' style="{declaration}"'


def gerar_html_final(
    blocks,
    diagram_style=chess_diagrams.CLASSIC_DIAGRAM_STYLE,
    font_href=None,
    css_text=None,
    summaries=None,
    css_preset="classic",
    timestamp=True,
    info=None,
    page_numbers=None,
):
    """Documento HTML do livro. timestamp=False omite a data de geracao (RNF-05).

    page_numbers (ancora -> pagina, so no PDF) poe a pagina no lugar do numero da partida nos indices."""
    info = info or BookInfo()
    css_text = css_text if css_text is not None else build_css(
        diagram_style=diagram_style,
        font_href=font_href,
        preset=css_preset,
    )
    css_text = finalize_css(css_text, diagram_style)
    indexes = book_index.build_indexes(info.index, summaries)
    blocks, solutions = exercise_solutions.number_solutions(blocks)
    content = (cover_html(info.cover) + title_page_html(info, len(summaries or []))
               + build_toc_html(summaries, indexes, bool(solutions), blocks)
               + chapters.style_html(blocks) + chapters.join_blocks(blocks) + book_index.indexes_html(indexes, page_numbers, solutions))
    author = f'<meta name="author" content="{_escape_html(info.author)}">' if info.author else ""
    return (
        f'<!DOCTYPE html><html lang="pt-BR"{_running_title_attribute(css_text, info.title)}>'
        '<head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{_escape_html(info.title)}</title>{author}<style>{css_text}</style>'
        f'{page_size.style_html(info.page_size)}</head>'
        f'<body>{content}{_footer_html(info, timestamp)}</body></html>'
    )


COVER_CSS = (
    ".book-cover{margin:0 auto 2.5em;max-width:560px}"
    ".book-cover svg{display:block;width:100%;height:auto;box-shadow:0 4px 18px rgba(0,0,0,.25)}"
    "@media print{.book-cover{max-width:none;margin:0;break-after:page;page-break-after:always}"
    ".book-cover svg{width:auto;height:228mm;margin:0 auto;box-shadow:none}}"
)


def cover_html(cover):
    """Capa no inicio do livro, com o proprio CSS."""
    if cover is None:
        return ""
    # Textos em contornos (cover_raster.outline_text): a fonte do titulo nao muda em outro computador.
    svg = re.sub(r"^\s*<\?xml[^>]*>\s*", "", getattr(cover, "html_svg", "") or cover.svg)
    return f'<style>{COVER_CSS}</style><section class="book-cover">\n{svg}\n</section>\n'


_COVER_RE = re.compile(r'(<style>\.book-cover.*?</style>\s*)?<section class="book-cover">.*?</section>\s*', re.DOTALL)


def replace_cover_html(document, cover):
    """Troca, poe ou tira a capa de um HTML ja gerado, sem mexer no resto (edicoes preservadas)."""
    new_cover = cover_html(cover)
    if _COVER_RE.search(document):
        return _COVER_RE.sub(lambda _match: new_cover, document, count=1)
    if not new_cover:
        return document
    return re.sub(r"<body[^>]*>", lambda match: match.group(0) + new_cover, document, count=1)


def footer_lines(info, timestamp):
    """Linhas do fim do livro: o rodape do usuario e, se pedida, a data de geracao."""
    lines = [info.footer.strip()] if info.footer.strip() else []
    if timestamp:
        lines.append(f"Gerado em {datetime.now().strftime('%d/%m/%Y às %H:%M')}")
    return lines


def _footer_html(info, timestamp):
    lines = footer_lines(info, timestamp)
    return "<footer>" + "".join(f"<p>{_escape_html(line)}</p>" for line in lines) + "</footer>" if lines else ""


def write_html_bundle(html_path, conversion_result, timestamp=True, info=None, css_text=None):
    """HTML do livro com o CSS dentro, como na janela; ao lado, so Fonts/ e Diagrams/.

    Um style.css comum quebrava o livro anterior da mesma pasta e apagava o do usuario."""
    chess_diagrams.copy_support_files(conversion_result.diagram_style, os.path.dirname(html_path))
    write_text(
        html_path,
        gerar_html_final(
            conversion_result.blocks,
            timestamp=timestamp,
            info=info,
            css_text=css_text,
            diagram_style=conversion_result.diagram_style,
            font_href=chess_diagrams.get_diagram_font_href(conversion_result.diagram_style),
            summaries=conversion_result.summaries,
        ),
    )
