# -*- coding: utf-8 -*-
"""Gera o executavel Windows (F8.3) em dist/PGN-To-HTML.

    python tools/build_exe.py [--dist PASTA] [--work PASTA]

Precisa do extra dev (pip install -e .[dev]), que traz o PyInstaller.
"""
import argparse
import os
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def build(dist, work):
    spec = os.path.join(REPO, "packaging", "pgn_to_html.spec")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN",
                    "--distpath", dist, "--workpath", work, spec], check=True)
    return os.path.join(dist, "PGN-To-HTML")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dist", default=os.path.join(REPO, "dist"))
    parser.add_argument("--work", default=os.path.join(REPO, "build"))
    options = parser.parse_args(argv)
    print(build(options.dist, options.work))
    return 0


if __name__ == "__main__":
    sys.exit(main())
