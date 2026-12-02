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

    def test_command_line_reports_the_open_program_without_traceback(self):
        error = build_exe.AppInUseError("Feche o PGN-To-HTML e rode de novo.")
        with mock.patch.object(build_exe, "build", side_effect=error), \
                mock.patch("sys.stdout") as stdout, mock.patch("sys.stderr") as stderr:
            code = build_exe.main(["--dist", self.dist])
        self.assertEqual(code, 1)
        printed = "".join(call.args[0] for call in stderr.write.call_args_list)
        self.assertIn("Feche o PGN-To-HTML", printed)
        stdout.write.assert_not_called()


if __name__ == "__main__":
    unittest.main()
