# -*- coding: utf-8 -*-
"""Gera o instalador Windows (setup) com o Inno Setup 6.

    python tools/build_installer.py [--skip-exe] [--iscc CAMINHO]

Sem --skip-exe, gera o executavel antes (tools/build_exe.py), para o instalador nunca
levar um dist/ velho. O instalador sai em dist/instalador/PGN-To-HTML-<versao>-instalador.exe.
O ISCC e procurado em INNO_SETUP (pasta ou ISCC.exe), no PATH e nas pastas de instalacao
do Inno Setup 6 (por usuario e para todos).
"""
import argparse
import os
import shutil
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(REPO, "packaging", "pgn_to_html.iss")
APP_DIR = os.path.join(REPO, "dist", "PGN-To-HTML")
OUTPUT_DIR = os.path.join(REPO, "dist", "instalador")


def iscc_candidates(environ=os.environ):
    """Onde o ISCC.exe pode estar, na ordem de preferencia."""
    configured = environ.get("INNO_SETUP", "")
    if configured:
        yield configured if configured.lower().endswith(".exe") else os.path.join(configured, "ISCC.exe")
    on_path = shutil.which("ISCC")
    if on_path:
        yield on_path
    for base in (environ.get("LOCALAPPDATA", ""), environ.get("ProgramFiles(x86)", ""), environ.get("ProgramFiles", "")):
        if base:
            programs = os.path.join(base, "Programs") if base == environ.get("LOCALAPPDATA") else base
            yield os.path.join(programs, "Inno Setup 6", "ISCC.exe")


def find_iscc(environ=os.environ, exists=os.path.isfile):
    for candidate in iscc_candidates(environ):
        if exists(candidate):
            return candidate
    raise FileNotFoundError("Inno Setup 6 nao encontrado: instale-o (jrsoftware.org) ou defina INNO_SETUP.")


PYPROJECT = os.path.join(REPO, "pyproject.toml")


def project_version(pyproject=PYPROJECT):
    import tomllib

    with open(pyproject, "rb") as source:
        return tomllib.load(source)["project"]["version"]


def installer_path(version, output_dir=OUTPUT_DIR):
    return os.path.join(output_dir, f"PGN-To-HTML-{version}-instalador.exe")


def iscc_command(iscc, version, app_dir=APP_DIR, output_dir=OUTPUT_DIR, script=SCRIPT, defines=None):
    """Linha do ISCC. `defines` troca outros #define do .iss (os testes de instalacao usam
    outro AppIdGuid, AppName e ProgId)."""
    extra = [f"/D{name}={value}" for name, value in (defines or {}).items()]
    return [iscc, "/Q", f"/DAppVersion={version}", f"/DSourceDir={app_dir}", f"/DOutputDir={output_dir}", *extra, script]


def build(skip_exe=False, iscc=None, run=subprocess.run, build_exe=None):
    """Gera o instalador e devolve o caminho dele."""
    if not skip_exe:
        if build_exe is None:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from build_exe import build as build_exe
        build_exe(os.path.join(REPO, "dist"), os.path.join(REPO, "build"))
    if not os.path.isfile(os.path.join(APP_DIR, "PGN-To-HTML.exe")):
        raise FileNotFoundError(f"executavel ausente em {APP_DIR}: rode sem --skip-exe")
    version = project_version()
    run(iscc_command(iscc or find_iscc(), version), check=True)
    return installer_path(version)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--skip-exe", action="store_true", help="usa o dist/PGN-To-HTML que ja existe")
    parser.add_argument("--iscc", help="caminho do ISCC.exe")
    options = parser.parse_args(argv)
    try:
        print(build(skip_exe=options.skip_exe, iscc=options.iscc))
    except (FileNotFoundError, RuntimeError, subprocess.CalledProcessError) as exc:  # RuntimeError: AppInUseError
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
