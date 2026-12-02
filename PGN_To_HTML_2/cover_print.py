# -*- coding: utf-8 -*-
"""Capa para grafica: PDF/X-1a com sangria e marcas de corte, pelo DesignCraft.

Opcional, como o Stockfish: so aparece quando o designcraft-cli existe
(variavel DESIGNCRAFT_CLI, a pasta padrao de instalacao ou o PATH). O PDF da
capa (cover_raster.write_cover_pdf, RGB) e colocado num documento 6 x 9 pol.
com 3 mm de sangria, ampliado para cobrir a sangria, e exportado em
PDF/X-1a:2003 (o DesignCraft converte para CMYK). Depois o proprio
designcraft-cli valida o arquivo.

O PDF/X-4 foi descartado: com intencao de saida CMYK ele recusa o RGB sem
perfil ICC que o Qt grava.
"""
import json
import os
import shutil
import subprocess
import tempfile

try:
    from .cover_raster import write_cover_pdf
except ImportError:
    from cover_raster import write_cover_pdf

DEFAULT_CLI = r"C:\Program Files\DesignCraft\designcraft-cli.exe"
PAGE_W, PAGE_H = 432, 648  # 6 x 9 pol. em pontos
BLEED = 8.5  # 3 mm em pontos
TIMEOUT_S = 180


def find_designcraft(environ=None):
    """Caminho do designcraft-cli ou "" se nao estiver instalado."""
    environ = os.environ if environ is None else environ
    for candidate in (environ.get("DESIGNCRAFT_CLI", ""), DEFAULT_CLI, shutil.which("designcraft-cli") or ""):
        if candidate and os.path.isfile(candidate):
            return candidate
    return ""


def build_commands(cover_pdf, out_pdf, title="", author=""):
    """Argumentos do designcraft-cli run: documento com sangria, capa ampliada sobre ela, PDF/X-1a."""
    new = {"width": PAGE_W, "height": PAGE_H, "units": "points", "bleed": BLEED, "margins": 0,
           "intent": "print", "pages": 1, "title": title or "Capa"}
    place = {"path": cover_pdf.replace("\\", "/"), "x": -BLEED, "y": -BLEED, "width": PAGE_W + 2 * BLEED,
             "embed": True}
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


def write_print_pdf(svg_text, out_pdf, title="", author="", cli=None, runner=_run):
    """Grava out_pdf em PDF/X-1a validado. RuntimeError se o DesignCraft faltar ou recusar."""
    cli = cli or find_designcraft()
    if not cli:
        raise RuntimeError("PDF para gráfica exige o DesignCraft (designcraft-cli.exe) instalado.")
    out_pdf = os.path.abspath(out_pdf)
    with tempfile.TemporaryDirectory(prefix="pgn_capa_") as folder:
        cover_pdf = os.path.join(folder, "capa.pdf")
        write_cover_pdf(svg_text, cover_pdf, title)
        code, output = runner(cli, build_commands(cover_pdf, out_pdf, title, author))
        if code != 0 or not os.path.isfile(out_pdf):
            raise RuntimeError("O DesignCraft não gerou o PDF da capa:\n" + output.strip()[-800:])
    code, output = runner(cli, ["validate-pdf", out_pdf])
    if code != 0:
        raise RuntimeError("O PDF da capa não passou na validação PDF/X-1a:\n" + output.strip()[-800:])
    return out_pdf
