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


PYPROJECT = os.path.join(REPO, "pyproject.toml")


def distributable_fonts(pyproject=PYPROJECT):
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


# Partes do PySide6 que o programa nao usa (so widgets e WebEngine, sem QML nem DevTools).
QT_PACKAGE = "PySide6"
# Variantes de depuracao do WebEngine (a versao de distribuicao carrega as normais) e o
# DevTools, que o programa nao abre: ~90 MB.
UNUSED_QT_DATA_SUFFIXES = (".debug.pak", ".debug.bin")
UNUSED_QT_DATA_NAMES = ("qtwebengine_devtools_resources.pak",)
# DLLs que o Qt carrega pelo nome em tempo de execucao (LoadLibrary), sem aparecer na tabela
# de importacao de ninguem: nunca sao podadas.
QT_RUNTIME_LOADED = ("opengl32sw", "d3dcompiler", "libegl", "libglesv2", "dxcompiler", "dxil", "vulkan")


def _toc_parts(dest):
    return [part.lower() for part in dest.replace("\\", "/").split("/") if part]


def _is_unused_qt_data(dest):
    parts = _toc_parts(dest)
    if not parts or parts[0] != QT_PACKAGE.lower():
        return False
    name = parts[-1]
    qml_debugger = parts[1:3] == ["plugins", "qmltooling"]  # depurador de QML
    return parts[1:2] == ["qml"] or qml_debugger or name.endswith(UNUSED_QT_DATA_SUFFIXES) or name in UNUSED_QT_DATA_NAMES


def pe_imports(path):
    """Nomes (minusculas) das DLLs que o binario importa, inclusive com importacao adiada."""
    import pefile

    try:
        pe = pefile.PE(path, fast_load=True)
    except (pefile.PEFormatError, OSError):
        return set()
    try:
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY[d] for d in (
            "IMAGE_DIRECTORY_ENTRY_IMPORT", "IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT")])
        entries = getattr(pe, "DIRECTORY_ENTRY_IMPORT", []) + getattr(pe, "DIRECTORY_ENTRY_DELAY_IMPORT", [])
        return {entry.dll.decode("ascii", "replace").lower() for entry in entries}
    finally:
        pe.close()


def prune_unused_qt(binaries, datas, imports_of=pe_imports):
    """Tira do executavel o que o programa nunca carrega: a pasta qml/ do PySide6, as
    variantes de depuracao e o DevTools do WebEngine, e as DLLs do Qt que sobram depois
    disso (Qt3D, Quick3D, Charts...), que so os plugins QML importavam.

    Uma DLL do PySide6 fica se for alcancavel, pela tabela de importacao, a partir de um
    modulo Python (.pyd), de um executavel, de um plugin do Qt (plugins/, carregados pelo
    nome) ou de qualquer binario fora do PySide6; as de QT_RUNTIME_LOADED ficam sempre.
    Entradas no formato do PyInstaller: (destino, origem, tipo). Devolve
    (binaries, datas, removidos)."""
    removed = [entry for entry in binaries + datas if _is_unused_qt_data(entry[0])]
    binaries = [entry for entry in binaries if not _is_unused_qt_data(entry[0])]
    datas = [entry for entry in datas if not _is_unused_qt_data(entry[0])]

    by_name = {}
    for entry in binaries:
        by_name.setdefault(_toc_parts(entry[0])[-1], []).append(entry)

    def prunable(entry):
        parts = _toc_parts(entry[0])
        return (len(parts) == 2 and parts[0] == QT_PACKAGE.lower() and parts[1].endswith(".dll")
                and not parts[1].startswith(QT_RUNTIME_LOADED))

    pending = [entry for entry in binaries if not prunable(entry)]
    reached = set()
    while pending:
        entry = pending.pop()
        for dll in imports_of(entry[1]):
            if dll not in reached:
                reached.add(dll)
                pending.extend(by_name.get(dll, []))
    kept = []
    for entry in binaries:
        if prunable(entry) and _toc_parts(entry[0])[-1] not in reached:
            removed.append(entry)
        else:
            kept.append(entry)
    return kept, datas, removed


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
    try:
        os.rename(staged, target)
    except OSError as exc:  # antivirus lendo os arquivos novos, por exemplo
        if os.path.exists(backup):
            os.rename(backup, target)
        raise AppInUseError(f"A versão nova está em uso por outro programa e não pôde entrar em {target}, "
                            f"que ficou como estava. A nova está em {staged}.", staged=staged) from exc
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
