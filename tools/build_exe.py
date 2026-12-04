# -*- coding: utf-8 -*-
"""Gera o executavel Windows (F8.3) em dist/PGN-To-HTML.

    python tools/build_exe.py [--dist PASTA] [--work PASTA]

Precisa do extra dev (pip install -e .[dev]), que traz o PyInstaller.

O PyInstaller gera numa pasta a parte (dist/.novo) e a versao nova so
substitui dist/PGN-To-HTML no fim, por renomeacao. Antes, o PyInstaller
apagava dist/PGN-To-HTML direto: com o programa aberto, parava no meio
("Acesso negado") e deixava a pasta sem parte dos arquivos, e o programa
passava a falhar (por exemplo, "Cannot load native module
'Crypto.Util._cpuid_c'" ao exportar PDF). O Windows recusa renomear a pasta
de um programa aberto: o build verifica isso antes de comecar e, se o
programa for aberto durante o build, mantem as duas versoes inteiras.
"""
import argparse
import os
import shutil
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_NAME = "PGN-To-HTML"
STAGING = ".novo"
BACKUP_SUFFIX = ".antigo"


FONT_EXTENSIONS = (".ttf", ".otf")


def distributable_fonts(pyproject=os.path.join(REPO, "pyproject.toml")):
    """Nomes (em minusculas) das fontes que podem ir no executavel: as que o pyproject
    lista uma a uma no package-data. A lista e a mesma do wheel."""
    import tomllib

    with open(pyproject, "rb") as source:
        patterns = tomllib.load(source)["tool"]["setuptools"]["package-data"]["PGN_To_HTML_2"]
    fonts = {os.path.basename(p).lower() for p in patterns
             if p.lower().endswith(FONT_EXTENSIONS) and p.startswith("Fonts/")}
    if any("*" in name for name in fonts):
        raise ValueError("pyproject.toml: liste as fontes uma a uma, sem curinga")
    return fonts


def keep_distributable_fonts(datas, allowed=None, warn=print):
    """Tira de datas (lista do PyInstaller: (origem, destino)) as fontes de Fonts/ que nao
    estao em allowed. Uma fonte so local (SemFign.TTF, sem licenca conhecida) iria junto,
    porque o PyInstaller copia a pasta inteira."""
    allowed = distributable_fonts() if allowed is None else allowed
    kept = []
    for entry in datas:
        source, dest = entry[0], entry[1]
        name = os.path.basename(source).lower()
        in_fonts = os.path.basename(os.path.normpath(dest)).lower() == "fonts"
        if in_fonts and name.endswith(FONT_EXTENSIONS) and name not in allowed:
            warn(f"fonte fora do executavel (licenca nao conhecida): {os.path.basename(source)}")
            continue
        kept.append(entry)
    return kept


class AppInUseError(RuntimeError):
    """A pasta do executavel esta em uso (programa aberto). staged: versao nova, se ja gerada."""

    def __init__(self, message, staged=""):
        super().__init__(message)
        self.staged = staged


def ensure_replaceable(target):
    """Falha cedo se target existe e nao pode ser renomeada (programa aberto)."""
    if not os.path.exists(target):
        return
    probe = target + ".verificando"
    try:
        os.rename(target, probe)
    except OSError as exc:
        raise AppInUseError(f"Feche o {APP_NAME} (e a linha de comando dele) e rode de novo: "
                            f"a pasta {target} está em uso. Nada foi alterado.") from exc
    os.rename(probe, target)


def swap_in(staged, target):
    """target passa a ser staged; a versao antiga sai inteira ou fica inteira."""
    backup = target + BACKUP_SUFFIX
    shutil.rmtree(backup, ignore_errors=True)
    if os.path.exists(target):
        try:
            os.rename(target, backup)
        except OSError as exc:
            raise AppInUseError(f"Feche o {APP_NAME} e rode de novo: ele foi aberto durante o build. "
                                f"A versão antiga continua em {target} e a nova ficou em {staged}.",
                                staged=staged) from exc
    os.rename(staged, target)
    shutil.rmtree(backup, ignore_errors=True)


def build(dist, work, run=subprocess.run):
    """Gera o executavel e devolve a pasta dist/PGN-To-HTML. AppInUseError com o programa aberto."""
    target = os.path.join(dist, APP_NAME)
    ensure_replaceable(target)
    staging = os.path.join(dist, STAGING)
    shutil.rmtree(staging, ignore_errors=True)
    spec = os.path.join(REPO, "packaging", "pgn_to_html.spec")
    run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN",
         "--distpath", staging, "--workpath", work, spec], check=True)
    swap_in(os.path.join(staging, APP_NAME), target)
    shutil.rmtree(staging, ignore_errors=True)
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dist", default=os.path.join(REPO, "dist"))
    parser.add_argument("--work", default=os.path.join(REPO, "build"))
    options = parser.parse_args(argv)
    try:
        print(build(options.dist, options.work))
    except AppInUseError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
