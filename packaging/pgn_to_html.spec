# -*- mode: python ; coding: utf-8 -*-
# PyInstaller: dois programas na mesma pasta, com as mesmas bibliotecas.
#   PGN-To-HTML.exe      janela (sem console)
#   pgn-to-html-cli.exe  linha de comando e filho da impressao em PDF
# Gerar: python tools/build_exe.py
import os
import sys

from PyInstaller.utils.hooks import collect_data_files

REPO = os.path.dirname(SPECPATH)
sys.path.insert(0, os.path.join(REPO, "tools"))
from build_exe import keep_distributable_fonts, prune_unused_qt  # noqa: E402

# Fonts/ e styles/*.css; das fontes, so as de licenca conhecida (lista do pyproject).
DATAS = keep_distributable_fonts(collect_data_files("PGN_To_HTML_2"))
# Licenca do projeto e avisos de terceiros (GPL/AGPL/LGPL das bibliotecas, fontes) vao junto.
DATAS += [(os.path.join(REPO, name), ".") for name in ("LICENSE", "THIRD_PARTY_NOTICES.md")]


def analysis(script):
    return Analysis(
        [os.path.join(SPECPATH, script)],
        pathex=[REPO],
        datas=DATAS,
        excludes=["playwright", "tkinter", "pytest", "hypothesis", "fitz", "numpy"],
    )


# Traducoes do Qt e do Chromium: so portugues do Brasil e ingles (53 MB -> menos de 2 MB).
KEEP_LANGUAGES = ("pt_br", "pt-br", "en-us", "en_us", "_en.", "-en.")


def without_other_languages(toc):
    def keep(dest):
        dest = dest.replace("\\", "/").lower()
        return "/translations/" not in dest or any(tag in dest for tag in KEEP_LANGUAGES)

    return [entry for entry in toc if keep(entry[0])]


janela = analysis("janela.py")
console = analysis("linha_de_comando.py")
for result in (janela, console):
    result.datas = without_other_languages(result.datas)
    # QML, Qt3D, Charts... e as variantes de depuracao do WebEngine: ~170 MB que o programa
    # nunca carrega (tools/build_exe.py, prune_unused_qt).
    result.binaries, result.datas, removed = prune_unused_qt(result.binaries, result.datas)
    print(f"prune_unused_qt: {len(removed)} arquivos do Qt fora do executavel")

# Icone dos dois executaveis (e dos atalhos, que usam o do executavel): tools/make_icons.py.
ICON = os.path.join(REPO, "PGN_To_HTML_2", "icons", "programa.ico")
exe_janela = EXE(PYZ(janela.pure), janela.scripts, [], exclude_binaries=True, name="PGN-To-HTML", console=False,
                 icon=ICON)
exe_console = EXE(PYZ(console.pure), console.scripts, [], exclude_binaries=True, name="pgn-to-html-cli", console=True,
                  icon=ICON)

COLLECT(
    exe_janela, janela.binaries, janela.datas,
    exe_console, console.binaries, console.datas,
    name="PGN-To-HTML",
)
