# -*- coding: utf-8 -*-
"""tools/build_installer.py e packaging/pgn_to_html.iss: o instalador Windows (Inno Setup 6).

Os testes que instalam de verdade ficam em test_f8_distribuicao e test_instalador_real (PGN_INSTALADOR)."""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import build_installer  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class IsccTests(unittest.TestCase):
    def test_inno_setup_configurado_vem_primeiro(self):
        env = {"INNO_SETUP": r"D:\Inno", "LOCALAPPDATA": r"C:\Users\x\AppData\Local"}
        with mock.patch.object(build_installer.shutil, "which", return_value=None):
            candidates = list(build_installer.iscc_candidates(env))
        self.assertEqual(candidates[0], os.path.join(r"D:\Inno", "ISCC.exe"))
        self.assertIn(os.path.join(r"C:\Users\x\AppData\Local", "Programs", "Inno Setup 6", "ISCC.exe"), candidates)
        with mock.patch.object(build_installer.shutil, "which", return_value=None):
            self.assertEqual(next(build_installer.iscc_candidates({"INNO_SETUP": r"D:\x\ISCC.exe"})), r"D:\x\ISCC.exe")

    def test_pastas_de_instalacao_e_path(self):
        env = {"ProgramFiles(x86)": r"C:\PF86", "ProgramFiles": r"C:\PF"}
        with mock.patch.object(build_installer.shutil, "which", return_value=r"C:\bin\ISCC.exe"):
            candidates = list(build_installer.iscc_candidates(env))
        self.assertEqual(candidates, [r"C:\bin\ISCC.exe", os.path.join(r"C:\PF86", "Inno Setup 6", "ISCC.exe"),
                                      os.path.join(r"C:\PF", "Inno Setup 6", "ISCC.exe")])

    def test_acha_o_primeiro_que_existe_ou_explica(self):
        env = {"INNO_SETUP": r"D:\a", "ProgramFiles": r"C:\PF"}
        wanted = os.path.join(r"C:\PF", "Inno Setup 6", "ISCC.exe")
        with mock.patch.object(build_installer.shutil, "which", return_value=None):
            self.assertEqual(build_installer.find_iscc(env, exists=lambda path: path == wanted), wanted)
            with self.assertRaisesRegex(FileNotFoundError, "INNO_SETUP"):
                build_installer.find_iscc(env, exists=lambda path: False)


class BuildTests(unittest.TestCase):
    def test_comando_do_iscc(self):
        command = build_installer.iscc_command("ISCC.exe", "2.0.0", app_dir="A", output_dir="O", script="s.iss")
        self.assertEqual(command, ["ISCC.exe", "/Q", "/DAppVersion=2.0.0", "/DSourceDir=A", "/DOutputDir=O", "s.iss"])
        self.assertTrue(build_installer.installer_path("2.0.0", "O").endswith("PGN-To-HTML-2.0.0-instalador.exe"))
        command = build_installer.iscc_command("ISCC.exe", "1.0", app_dir="A", output_dir="O", script="s.iss",
                                               defines={"ProgId": "X.teste", "Compression": "none"})
        self.assertEqual(command[-3:], ["/DProgId=X.teste", "/DCompression=none", "s.iss"])

    def test_versao_vem_do_pyproject(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "pyproject.toml")
            with open(path, "w", encoding="utf-8") as out:
                out.write('[project]\nname = "x"\nversion = "9.8.7"\n')
            self.assertEqual(build_installer.project_version(path), "9.8.7")

    def test_gera_o_executavel_antes_e_chama_o_iscc(self):
        calls = []
        with mock.patch.object(build_installer.os.path, "isfile", return_value=True):
            path = build_installer.build(iscc="ISCC.exe", run=lambda command, check: calls.append((command, check)),
                                         build_exe=lambda dist, work: calls.append(("exe", dist, work)))
        self.assertEqual(calls[0][0], "exe")
        command, check = calls[1]
        self.assertEqual((command[0], check), ("ISCC.exe", True))
        self.assertIn(f"/DAppVersion={build_installer.project_version()}", command)
        self.assertEqual(path, build_installer.installer_path(build_installer.project_version()))

    def test_sem_executavel_nao_compila(self):
        run = mock.Mock()
        with mock.patch.object(build_installer.os.path, "isfile", return_value=False), \
                self.assertRaisesRegex(FileNotFoundError, "sem --skip-exe"):
            build_installer.build(skip_exe=True, iscc="ISCC.exe", run=run)
        run.assert_not_called()

    def test_linha_de_comando(self):
        with mock.patch.object(build_installer, "build", return_value="setup.exe") as build, \
                mock.patch("sys.stdout") as stdout:
            self.assertEqual(build_installer.main(["--skip-exe", "--iscc", "I.exe"]), 0)
        build.assert_called_once_with(skip_exe=True, iscc="I.exe")
        self.assertIn("setup.exe", "".join(call.args[0] for call in stdout.write.call_args_list))
        failure = subprocess.CalledProcessError(2, ["ISCC"])
        with mock.patch.object(build_installer, "build", side_effect=failure), mock.patch("sys.stderr") as stderr:
            self.assertEqual(build_installer.main([]), 1)
        self.assertIn("erro:", "".join(call.args[0] for call in stderr.write.call_args_list))


class ScriptTests(unittest.TestCase):
    """O que o .iss promete: por usuario, sem trocar o programa padrao, atualizacao limpa."""

    @classmethod
    def setUpClass(cls):
        with open(build_installer.SCRIPT, "rb") as source:
            cls.raw = source.read()
        cls.text = cls.raw.decode("utf-8-sig")

    def test_utf8_com_bom(self):
        # Sem BOM o ISCC le o arquivo como ANSI, e o "→" e os acentos saem errados.
        self.assertTrue(self.raw.startswith(b"\xef\xbb\xbf"))

    def test_por_usuario_sem_administrador(self):
        self.assertIn("PrivilegesRequired=lowest", self.text)
        self.assertIn("{autopf}", self.text)

    def test_identidade_fixa_para_atualizar(self):
        # O GUID padrao e o do programa; so os testes de instalacao trocam (outro AppIdGuid).
        self.assertIn('#define AppIdGuid "FEC907B7-AD74-4294-A27C-77783601759C"', self.text)
        self.assertIn("AppId={{{#AppIdGuid}}", self.text)
        self.assertIn('Type: filesandordirs; Name: "{app}\\_internal"', self.text)  # versao anterior sai

    def test_abrir_com_sem_virar_padrao(self):
        registry = [line for line in self.text.splitlines() if line.startswith("Root:")]
        self.assertTrue(registry)
        self.assertTrue(all("Tasks: openwith" in line for line in registry))
        self.assertFalse([line for line in registry if re.search(r'Subkey: "Software\\Classes\\\.pgn"; ', line)])
        self.assertIn(r'Subkey: "Software\Classes\.pgn\OpenWithProgids"', self.text)

    def test_portugues_e_licenca(self):
        self.assertIn("BrazilianPortuguese.isl", self.text)
        self.assertIn(r"LicenseFile={#SourceDir}\_internal\LICENSE", self.text)


class ArgumentoTests(unittest.TestCase):
    """A janela abre o PGN passado na linha de comando ("Abrir com" do Windows)."""

    def test_primeiro_pgn_existente(self):
        from ui.main_window import pgn_argument

        with tempfile.TemporaryDirectory() as directory:
            pgn = os.path.join(directory, "Partidas.PGN")
            txt = os.path.join(directory, "b.txt")
            for path in (pgn, txt):
                with open(path, "w", encoding="utf-8") as out:
                    out.write("*")
            self.assertEqual(pgn_argument(["prog.exe", pgn]), pgn)
            self.assertEqual(pgn_argument(["prog.exe", "--x", txt, pgn]), txt)
            self.assertIsNone(pgn_argument(["prog.exe", os.path.join(directory, "falta.pgn")]))
            self.assertIsNone(pgn_argument(["prog.exe", directory]))
            self.assertIsNone(pgn_argument(["prog.exe"]))
            self.assertIsNone(pgn_argument([pgn]))  # o argv[0] e o programa


if __name__ == "__main__":
    unittest.main()
