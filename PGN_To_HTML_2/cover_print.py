# -*- coding: utf-8 -*-
"""Capa para grafica: PDF/X-1a com sangria e marcas de corte, pelo DesignCraft.

Opcional, como o Stockfish: so aparece quando o designcraft-cli existe
(variavel DESIGNCRAFT_CLI, a pasta padrao de instalacao ou o PATH). O PDF da
capa (cover_raster.write_cover_pdf, RGB) e colocado num documento do
formato do livro (A4 ou 17 x 24 cm) com 3 mm de sangria, ampliado para cobrir a sangria, e exportado em
PDF/X-1a:2003 (o DesignCraft converte para CMYK). Depois o proprio
designcraft-cli valida o arquivo. A capa completa (cover_spread: contracapa,
lombada e capa) vai pelo mesmo caminho, com o tamanho de corte dela.

O PDF/X-4 foi descartado: com intencao de saida CMYK ele recusa o RGB sem
perfil ICC que o Qt grava.
"""
import json
import os
import shutil
import subprocess
import tempfile

try:
    from . import page_size as page_sizes
    from .cover_raster import write_cover_pdf
except ImportError:
    import page_size as page_sizes
    from cover_raster import write_cover_pdf

DEFAULT_CLI = r"C:\Program Files\DesignCraft\designcraft-cli.exe"
PAGE_W, PAGE_H = 595.28, 841.89  # A4 em pontos
BLEED = 8.5  # 3 mm em pontos
POINTS_PER_MM = 72 / 25.4
TIMEOUT_S = 180


def find_designcraft(environ=None):
    """Caminho do designcraft-cli ou "" se nao estiver instalado."""
    environ = os.environ if environ is None else environ
    for candidate in (environ.get("DESIGNCRAFT_CLI", ""), DEFAULT_CLI, shutil.which("designcraft-cli") or ""):
        if candidate and os.path.isfile(candidate):
            return candidate
    return ""


def build_commands(cover_pdf, out_pdf, title="", author="", page=(PAGE_W, PAGE_H), placed_width=None):
    """Argumentos do designcraft-cli run: documento com sangria, capa sobre ela, PDF/X-1a.

    page: tamanho de corte em pontos (A4; a capa completa e mais larga). O PDF colocado cobre o
    corte mais a sangria: a capa so da frente e ampliada; a capa completa ja vem com a sangria, e placed_width
    e a largura dela (a sangria da direita pode ter um pouco mais que 3 mm)."""
    page_w, page_h = page
    new = {"width": round(page_w, 2), "height": round(page_h, 2), "units": "points", "bleed": BLEED,
           "margins": 0, "intent": "print", "pages": 1, "title": title or "Capa"}
    place = {"path": cover_pdf.replace("\\", "/"), "x": -BLEED, "y": -BLEED,
             "width": round(placed_width or page_w + 2 * BLEED, 2), "embed": True}
    export = {"path": out_pdf.replace("\\", "/"), "standard": "x1a", "bleed": True,
              "marks": {"crop": True, "bleed": True}, "title": title, "author": author}
    args = ["run"]
    for command, params in (("file.new", new), ("file.place", place), ("file.exportPdf", export)):
        args += ["--cmd", f"{command}={json.dumps(params, ensure_ascii=False)}"]
    return args


def _run(cli, args):
    completed = subprocess.run([cli, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=TIMEOUT_S, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return completed.returncode, (completed.stdout or "") + (completed.stderr or "")


def write_print_pdf(svg_text, out_pdf, title="", author="", cli=None, runner=_run, spread=None,
                    page_size=page_sizes.A4):
    """Grava out_pdf em PDF/X-1a validado. RuntimeError se o DesignCraft faltar ou recusar.

    spread: a capa completa (cover_spread.Spread; svg_text e o dela); sem ela, so a frente, no formato
    page_size (page_size.PAGE_SIZES)."""
    cli = cli or find_designcraft()
    if not cli:
        raise RuntimeError("PDF para gráfica exige o DesignCraft (designcraft-cli.exe) instalado.")
    out_pdf = os.path.abspath(out_pdf)
    with tempfile.TemporaryDirectory(prefix="pgn_capa_") as folder:
        cover_pdf = os.path.join(folder, "capa.pdf")
        if spread:
            pdf_mm, trim_mm = (spread.width_mm, spread.height_mm), spread.trim_mm
            placed_width = spread.width_mm * POINTS_PER_MM
        else:
            pdf_mm = trim_mm = page_sizes.PAGE_SIZES[page_size].size_mm
            placed_width = None
        write_cover_pdf(svg_text, cover_pdf, title, pdf_mm)
        page = tuple(size * POINTS_PER_MM for size in trim_mm)
        code, output = runner(cli, build_commands(cover_pdf, out_pdf, title, author, page, placed_width))
        if code != 0 or not os.path.isfile(out_pdf):
            raise RuntimeError("O DesignCraft não gerou o PDF da capa:\n" + output.strip()[-800:])
    code, output = runner(cli, ["validate-pdf", out_pdf])
    if code != 0:
        raise RuntimeError("O PDF da capa não passou na validação PDF/X-1a:\n" + output.strip()[-800:])
    return out_pdf
