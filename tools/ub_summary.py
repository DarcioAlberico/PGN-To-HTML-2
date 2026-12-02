# -*- coding: utf-8 -*-
"""Resume as metricas que crapper e mutator gravam em .metrics/.

Uso (na raiz do repositorio, depois de rodar as ferramentas):
    python tools/ub_summary.py

Separa as funcoes de interface (janela Qt), que dependem de widgets, das funcoes de
nucleo. O portao de qualidade do roadmap (docs/engenharia/03-roadmap.md) vale
para o nucleo.
"""
import glob
import re
import sys

UI_MARKERS = ("pgn_qt_window", "PGN_To_HTML_2.ui.", "archive.")  # ui/: a janela desde a 2.7
CRAP_LIMIT = 10.0

ENTRY_RE = re.compile(
    r':name "(?P<name>[^"]+)", :namespace "(?P<ns>[^"]+)", :complexity (?P<cc>\d+), '
    r':coverage (?P<cov>[\d.]+|nil), :crap (?P<crap>[\d.]+|nil)'
)


def is_ui(namespace):
    return any(marker in namespace for marker in UI_MARKERS)


def crap_rows(path=".metrics/crap.edn"):
    with open(path, encoding="utf-8") as file_obj:
        text = file_obj.read()
    rows = []
    for match in ENTRY_RE.finditer(text):
        if match["crap"] == "nil":
            continue
        rows.append((float(match["crap"]), int(match["cc"]), float(match["cov"]), match["ns"], match["name"]))
    return sorted(rows, reverse=True)


def mutation_totals(pattern=".metrics/mutate/*.edn"):
    killed = survived = uncovered = 0
    for path in glob.glob(pattern):
        with open(path, encoding="utf-8") as file_obj:
            text = file_obj.read()
        killed += sum(int(n) for n in re.findall(r":killed (\d+)", text))
        survived += sum(int(n) for n in re.findall(r":survived (\d+)", text))
        uncovered += sum(int(n) for n in re.findall(r":uncovered (\d+)", text))
    return killed, survived, uncovered


def main():
    rows = crap_rows()
    core = [row for row in rows if not is_ui(row[3])]
    print(f"Funcoes medidas: {len(rows)} (nucleo {len(core)}, interface {len(rows) - len(core)})")
    print(f"CRAP >= {CRAP_LIMIT:.0f}: total {sum(r[0] >= CRAP_LIMIT for r in rows)}, "
          f"nucleo {sum(r[0] >= CRAP_LIMIT for r in core)}")
    for crap, cc, cov, namespace, name in core:
        if crap >= CRAP_LIMIT:
            print(f"  {crap:7.1f}  CC {cc:2d}  cov {cov:5.1f}%  {namespace.split('.')[-1]}.{name}")
    killed, survived, uncovered = mutation_totals()
    if killed + survived:
        print(f"Mutacao: {killed} mortos, {survived} sobreviventes, {uncovered} nao cobertos, "
              f"escore {killed / (killed + survived):.0%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
