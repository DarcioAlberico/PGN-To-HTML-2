# -*- coding: utf-8 -*-
"""tools/build_exe.py: o executavel em uso nunca fica pela metade.

O PyInstaller apagava dist/PGN-To-HTML antes de gerar o novo. Com o programa
aberto, parava no meio ("Acesso negado") e deixava a pasta sem 75 arquivos;
o programa passou a falhar ao exportar PDF ("Cannot load native module
'Crypto.Util._cpuid_c'"). Agora o build gera numa pasta a parte e so troca no
fim, por renomeacao, que o Windows recusa com o programa aberto.
"""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import build_exe  # noqa: E402


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as file_obj:
        file_obj.write(text)


def read(path):
    with open(path, encoding="utf-8") as file_obj:
        return file_obj.read()


class FakePyInstaller:
    """Grava a versao nova onde o build mandou (--distpath)."""

    def __init__(self):
        self.calls = []

    def __call__(self, command, check):
        self.calls.append(command)
        self.check = check  # True: PyInstaller com erro interrompe o build
        dist = command[command.index("--distpath") + 1]
        write(os.path.join(dist, build_exe.APP_NAME, "PGN-To-HTML.exe"), "novo")


class SafeBuildTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dist = os.path.join(folder.name, "dist")
        self.work = os.path.join(folder.name, "build")
        self.target = os.path.join(self.dist, build_exe.APP_NAME)
        write(os.path.join(self.target, "PGN-To-HTML.exe"), "antigo")
        write(os.path.join(self.target, "_internal", "so_no_antigo.pyd"), "x")

    def test_new_build_replaces_the_old_one_whole(self):
        fake = FakePyInstaller()
        self.assertEqual(build_exe.build(self.dist, self.work, run=fake), self.target)
        self.assertEqual(read(os.path.join(self.target, "PGN-To-HTML.exe")), "novo")
        self.assertFalse(os.path.exists(os.path.join(self.target, "_internal", "so_no_antigo.pyd")))
        self.assertEqual(os.listdir(self.dist), [build_exe.APP_NAME])  # sem pastas de trabalho sobrando
        self.assertNotEqual(fake.calls[0][fake.calls[0].index("--distpath") + 1], self.dist)
        self.assertIs(fake.check, True)

    def test_open_program_stops_the_build_before_anything_changes(self):
        fake = FakePyInstaller()
        real_rename = os.rename

        def locked(source, destination):
            if os.path.normpath(source) == os.path.normpath(self.target):
                raise PermissionError(5, "Acesso negado", source)
            return real_rename(source, destination)

        with mock.patch.object(build_exe.os, "rename", side_effect=locked), \
                self.assertRaisesRegex(build_exe.AppInUseError, "Feche o PGN-To-HTML"):
            build_exe.build(self.dist, self.work, run=fake)
        self.assertEqual(fake.calls, [])  # nem chegou a gerar
        self.assertEqual(read(os.path.join(self.target, "PGN-To-HTML.exe")), "antigo")
        self.assertTrue(os.path.isfile(os.path.join(self.target, "_internal", "so_no_antigo.pyd")))

    def test_program_opened_during_the_build_keeps_both_versions_whole(self):
        fake = FakePyInstaller()
        real_rename = os.rename
        renames = []

        def opened_midway(source, destination):
            renames.append(source)
            if os.path.normpath(source) == os.path.normpath(self.target) and len(renames) > 2:
                raise PermissionError(5, "Acesso negado", source)  # aberto depois da verificacao
            return real_rename(source, destination)

        with mock.patch.object(build_exe.os, "rename", side_effect=opened_midway), \
                self.assertRaises(build_exe.AppInUseError) as caught:
            build_exe.build(self.dist, self.work, run=fake)
        self.assertEqual(read(os.path.join(self.target, "PGN-To-HTML.exe")), "antigo")
        self.assertTrue(os.path.isfile(os.path.join(self.target, "_internal", "so_no_antigo.pyd")))
        staged = caught.exception.staged
        self.assertEqual(read(os.path.join(staged, "PGN-To-HTML.exe")), "novo")
        self.assertIn(staged, str(caught.exception))

    def test_first_build_without_an_old_folder(self):
        build_exe.shutil.rmtree(self.target)
        build_exe.build(self.dist, self.work, run=FakePyInstaller())
        self.assertEqual(read(os.path.join(self.target, "PGN-To-HTML.exe")), "novo")

    def test_command_line_prints_the_folder_and_exits_zero(self):
        with mock.patch.object(build_exe, "build", return_value=self.target),                 mock.patch("sys.stdout") as stdout:
            code = build_exe.main(["--dist", self.dist])
        self.assertEqual(code, 0)
        self.assertIn(self.target, "".join(call.args[0] for call in stdout.write.call_args_list))

    def test_help_starts_with_the_module_summary(self):
        with mock.patch("sys.stdout") as stdout, self.assertRaises(SystemExit):
            build_exe.main(["--help"])
        self.assertIn("Gera o executavel Windows", "".join(call.args[0] for call in stdout.write.call_args_list))

    def test_command_line_reports_the_open_program_without_traceback(self):
        error = build_exe.AppInUseError("Feche o PGN-To-HTML e rode de novo.")
        with mock.patch.object(build_exe, "build", side_effect=error), \
                mock.patch("sys.stdout") as stdout, mock.patch("sys.stderr") as stderr:
            code = build_exe.main(["--dist", self.dist])
        self.assertEqual(code, 1)
        printed = "".join(call.args[0] for call in stderr.write.call_args_list)
        self.assertIn("Feche o PGN-To-HTML", printed)
        stdout.write.assert_not_called()


class DistributableFontTests(unittest.TestCase):
    """So fontes de licenca conhecida vao no executavel e no wheel. O PyInstaller copia a
    pasta Fonts/ inteira, e nela pode haver fontes so locais (SemFign.TTF)."""

    REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def test_fonts_outside_the_list_are_dropped_and_reported(self):
        sep = os.sep  # o PyInstaller usa a barra do sistema; a outra tambem tem de valer
        fonts = sep.join(["PGN_To_HTML_2", "Fonts"])
        datas = [(sep.join(["C:", "r", "Fonts", "ChessCuernavaca.ttf"]), fonts),
                 (sep.join(["C:", "r", "Fonts", "SemFign.TTF"]), fonts),
                 ("C:/r/Fonts/ChessMerida.ttf", "PGN_To_HTML_2/Fonts"),
                 (sep.join(["C:", "r", "Fonts", "ChessGraphics-COPYING.md"]), fonts),
                 ("C:/r/styles/a.css", "PGN_To_HTML_2/styles"),
                 ("C:/r/outra/Livre.ttf", "PGN_To_HTML_2/outra")]
        warnings = []
        kept = build_exe.keep_distributable_fonts(datas, allowed={"chesscuernavaca.ttf"}, warn=warnings.append)
        self.assertEqual([os.path.basename(source) for source, _ in kept],
                         ["ChessCuernavaca.ttf", "ChessGraphics-COPYING.md", "a.css", "Livre.ttf"])
        self.assertEqual(len(warnings), 2)
        self.assertIn("SemFign.TTF", warnings[0])
        self.assertIn("ChessMerida.ttf", warnings[1])

    def test_wildcard_font_list_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "pyproject.toml")
            write(path, '[tool.setuptools.package-data]\nPGN_To_HTML_2 = ["Fonts/*.ttf"]\n')
            with self.assertRaises(ValueError):
                build_exe.distributable_fonts(path)

    def test_listed_fonts_exist_and_have_their_license_noted(self):
        fonts_dir = os.path.join(self.REPO, "PGN_To_HTML_2", "Fonts")
        on_disk = {name.lower(): name for name in os.listdir(fonts_dir)}
        notices = read(os.path.join(self.REPO, "THIRD_PARTY_NOTICES.md"))
        allowed = build_exe.distributable_fonts()
        self.assertEqual(allowed, {"chesscuernavaca.ttf", "chesstepoztlan.ttf", "chessjiutepec.ttf", "skaknew.otf"})
        for name in allowed:
            with self.subTest(fonte=name):
                self.assertIn(name, on_disk)
                self.assertIn(on_disk[name], notices)

    def test_every_font_in_the_repository_is_listed(self):
        """Uma fonte nova commitada sem entrar na lista sumiria do executavel sem aviso."""
        import subprocess

        def git(*args):
            return subprocess.run(["git", *args], cwd=self.REPO, capture_output=True, text=True,
                                  check=True).stdout.strip()

        try:
            top = git("rev-parse", "--show-toplevel")
            tracked = git("ls-files", "PGN_To_HTML_2/Fonts").split()
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("git indisponivel")
        if os.path.normcase(os.path.abspath(top)) != os.path.normcase(os.path.abspath(self.REPO)):
            self.skipTest("fora do checkout do repositorio (copia do mutator, pacote)")
        fonts = {os.path.basename(p).lower() for p in tracked if p.lower().endswith(build_exe.FONT_EXTENSIONS)}
        self.assertEqual(fonts, build_exe.distributable_fonts())


class PruneUnusedQtTests(unittest.TestCase):
    """O executavel tinha 536 MB; 170 eram QML, Qt3D, Charts e as variantes de depuracao do
    WebEngine, que o programa (widgets e WebEngine) nunca carrega. As origens tem nomes
    diferentes dos destinos: a busca e pelo nome dentro do pacote."""

    IMPORTS = {
        "origem/00": {"qt6webenginewidgets.dll"},
        "origem/01": {"qt6webenginecore.dll", "qt6widgets.dll"},
        "origem/02": {"qt6quick.dll", "kernel32.dll"},
        "origem/03": {"qt6gui.dll"},
        "origem/04": {"qt6quick.dll"},
        "origem/05": {"qt63drender.dll"},
        "origem/06": {"qt6quick3dutils.dll"},
    }

    def binaries(self):
        names = [("PySide6/QtWebEngineWidgets.pyd", "origem/00"),
                 ("PySide6/Qt6WebEngineWidgets.dll", "origem/01"),
                 ("PySide6/Qt6WebEngineCore.dll", "origem/02"),
                 ("PySide6/Qt6Widgets.dll", "origem/07"),
                 ("PySide6/Qt6Quick.dll", "origem/08"),
                 ("PySide6/Qt6Gui.dll", "origem/09"),
                 ("PySide6/Qt63DRender.dll", "origem/04"),
                 ("PySide6/opengl32sw.dll", "origem/10"),
                 ("PySide6/plugins/platforms/qwindows.dll", "origem/03"),
                 ("PySide6/qml/Qt3D/Render/qml3d.dll", "origem/05"),
                 ("PySide6/Qt6Quick3DUtils.dll", "origem/11"),
                 ("PySide6/plugins/qmltooling/qmldbg_quick3dprofiler.dll", "origem/06")]
        return [(dest.replace("/", os.sep), src, "BINARY") for dest, src in names]

    def test_only_what_the_program_reaches_stays(self):
        datas = [("PySide6/resources/qtwebengine_resources.pak", "a", "DATA"),
                 ("PySide6/resources/qtwebengine_resources.debug.pak", "b", "DATA"),
                 ("PySide6/resources/qtwebengine_devtools_resources.pak", "c", "DATA"),
                 ("PySide6/resources/v8_context_snapshot.debug.bin", "d", "DATA"),
                 ("PySide6/qml/Qt3D/qmldir", "e", "DATA"),
                 ("PGN_To_HTML_2/Fonts/x.debug.pak", "f", "DATA")]
        binaries, kept_datas, removed = build_exe.prune_unused_qt(
            self.binaries(), datas, imports_of=lambda src: self.IMPORTS.get(src, set()))
        kept = {os.path.basename(dest) for dest, _src, _kind in binaries}
        self.assertEqual(kept, {"QtWebEngineWidgets.pyd", "Qt6WebEngineWidgets.dll", "Qt6WebEngineCore.dll",
                                "Qt6Widgets.dll", "Qt6Quick.dll", "Qt6Gui.dll", "opengl32sw.dll", "qwindows.dll"})
        self.assertEqual([d[0] for d in kept_datas],
                         ["PySide6/resources/qtwebengine_resources.pak", "PGN_To_HTML_2/Fonts/x.debug.pak"])
        self.assertEqual({os.path.basename(entry[0]) for entry in removed},
                         {"Qt63DRender.dll", "qml3d.dll", "Qt6Quick3DUtils.dll", "qmldbg_quick3dprofiler.dll",
                          "qtwebengine_resources.debug.pak",
                          "qtwebengine_devtools_resources.pak", "v8_context_snapshot.debug.bin", "qmldir"})

    def test_real_imports_are_read_from_the_file(self):
        try:
            import pefile  # noqa: F401
        except ImportError:
            self.skipTest("pefile indisponivel")
        self.assertIn("kernel32.dll", build_exe.pe_imports(sys.executable))
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "nada.dll")
            write(path, "isto nao e um binario")
            self.assertEqual(build_exe.pe_imports(path), set())


if __name__ == "__main__":
    unittest.main()
