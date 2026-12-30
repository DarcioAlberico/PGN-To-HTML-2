# -*- coding: utf-8 -*-
"""Instalador de verdade: "Abrir com" dos .pgn e atualizacao por cima de uma versao anterior.

Compila dois instaladores do executavel em dist/PGN-To-HTML com o packaging/pgn_to_html.iss,
trocando so o identificador, o nome, o ProgID e a compressao. Assim instalar e desinstalar aqui
nao mexe no programa que o usuario tenha instalado (outro AppId, outro atalho no menu Iniciar,
outro ProgID em "Abrir com").

Instala e desinstala de verdade no HKCU e no menu Iniciar: so com PGN_INSTALADOR definido, e
rodando do PowerShell (o Bash da ferramenta ve outro AppData).
"""
import ctypes
import os
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import build_installer  # noqa: E402

GUID = "3C1F6E2A-7B8D-4E5F-9A0B-1C2D3E4F5A6B"
PROG_ID = "PGNToHTML.teste"
APP_NAME = "PGN → Livro de Xadrez (teste)"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall" + "\\{" + GUID + "}_is1"
OLD_VERSION = "1.9.0"


def registry_values(path):
    """Valores de uma chave do HKCU como dicionario; None se a chave nao existe."""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            values, index = {}, 0
            while True:
                try:
                    name, value, _kind = winreg.EnumValue(key, index)
                except OSError:
                    return values
                values[name] = value
                index += 1
    except FileNotFoundError:
        return None


def pgn_association():
    """O que o usuario tem para .pgn: o programa padrao e a lista de "Abrir com"."""
    return registry_values(r"Software\Classes\.pgn"), registry_values(r"Software\Classes\.pgn\OpenWithProgids")


def visible_window_titles():
    """Titulos das janelas visiveis, por processo."""
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    titles = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def collect(hwnd, _param):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length:
                buffer = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buffer, length + 1)
                titles.append(buffer.value)
        return True

    user32.EnumWindows(callback_type(collect), 0)
    return titles


def wait_until(condition, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(1)
    return condition()


@unittest.skipUnless(os.environ.get("PGN_INSTALADOR"), "defina PGN_INSTALADOR (instala e desinstala de verdade)")
@unittest.skipUnless(sys.platform == "win32", "instalador do Windows")
class RealInstallerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(os.path.join(build_installer.APP_DIR, "PGN-To-HTML.exe")):
            raise unittest.SkipTest("gere o executavel antes (python tools/build_exe.py)")
        try:
            iscc = build_installer.find_iscc()
        except FileNotFoundError as exc:
            raise unittest.SkipTest(str(exc)) from exc
        if registry_values(UNINSTALL_KEY) is not None or registry_values(rf"Software\Classes\{PROG_ID}") is not None:
            raise unittest.SkipTest("sobrou instalacao de teste anterior: desinstale-a antes")
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.output = folder.name
        defines = {"AppIdGuid": GUID, "AppName": APP_NAME, "ProgId": PROG_ID, "Compression": "none"}
        cls.version = build_installer.project_version()
        cls.setups = {}
        for version in (OLD_VERSION, cls.version):
            subprocess.run(build_installer.iscc_command(iscc, version, output_dir=cls.output, defines=defines),
                           check=True, capture_output=True, timeout=900)
            cls.setups[version] = build_installer.installer_path(version, cls.output)

    def setUp(self):
        self.association = pgn_association()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        self.target = os.path.join(self.root, "PGN-To-HTML")
        self.addCleanup(self.uninstall)

    def install(self, version, *args):
        log = os.path.join(self.root, f"setup-{version}.log")
        done = subprocess.run([self.setups[version], "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                               "/CURRENTUSER", f"/LOG={log}", *args], timeout=900)
        self.assertEqual(done.returncode, 0, log)
        # A entrada de desinstalacao tem o nome do AppId: com chave a mais ou a menos no .iss,
        # ela sai com outro nome e a proxima versao nao acha esta para atualizar.
        self.assertIsNotNone(registry_values(UNINSTALL_KEY), "entrada de desinstalacao com outro nome")
        return log

    def uninstall(self):
        uninstaller = os.path.join(self.target, "unins000.exe")
        if os.path.isfile(uninstaller):
            subprocess.run([uninstaller, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], timeout=600)
        # O desinstalador se copia para a pasta temporaria e termina sozinho; a pasta do programa
        # e a ultima coisa que ele apaga. Antes disso, outra instalacao com o mesmo AppId pode
        # ter a entrada de desinstalacao apagada por ele.
        wait_until(lambda: registry_values(UNINSTALL_KEY) is None and not os.path.exists(self.target), 120)

    def assert_uninstalled(self):
        self.uninstall()
        self.assertIsNone(registry_values(UNINSTALL_KEY))
        self.assertFalse(os.path.exists(os.path.join(self.target, "_internal")))
        self.assertIsNone(registry_values(rf"Software\Classes\{PROG_ID}"))
        self.assertEqual(pgn_association(), self.association, "o .pgn do usuario mudou")

    def convert_with_installed_cli(self):
        pgn = os.path.join(self.root, "p.pgn")
        with open(pgn, "w", encoding="utf-8") as out:
            out.write('[Event "I"]\n\n1. e4 {[%diag flip]} e5 *\n')
        html = os.path.join(self.root, "livro.html")
        run = subprocess.run([os.path.join(self.target, "pgn-to-html-cli.exe"), pgn, "-o", html, "--no-timestamp"],
                             capture_output=True, text=True, timeout=300)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        with open(html, encoding="utf-8") as source:
            self.assertIn('data-flipped="true"', source.read())

    def open_with(self, pgn):
        """Roda o comando que "Abrir com" registrou, como o Windows roda, e devolve o titulo da
        janela que abriu o arquivo (None se nenhuma abriu)."""
        command = registry_values(rf"Software\Classes\{PROG_ID}\shell\open\command")[""]
        env = dict(os.environ)
        env.pop("QT_QPA_PLATFORM", None)  # janela de verdade, para achar pelo titulo
        program = subprocess.Popen(command.replace("%1", pgn), env=env)
        name = os.path.basename(pgn)
        try:
            wait_until(lambda: any(name in title for title in visible_window_titles()), 90)
            return next((title for title in visible_window_titles() if name in title), None)
        finally:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(program.pid)], capture_output=True)
            program.wait(60)

    def test_abrir_com_registra_abre_o_arquivo_e_sai_na_desinstalacao(self):
        self.install(self.version, f"/DIR={self.target}", "/TASKS=openwith")
        exe = os.path.join(self.target, "PGN-To-HTML.exe")
        command = registry_values(rf"Software\Classes\{PROG_ID}\shell\open\command")
        self.assertEqual(command, {"": f'"{exe}" "%1"'})
        # Os .pgn ganham o icone de documento (tools/make_icons.py), que vai junto do programa.
        file_icon = os.path.join(self.target, "_internal", "PGN_To_HTML_2", "icons", "arquivo-pgn.ico")
        self.assertTrue(os.path.isfile(file_icon))
        self.assertEqual(registry_values(rf"Software\Classes\{PROG_ID}\DefaultIcon"), {"": f'"{file_icon}",0'})
        default, open_with = pgn_association()
        self.assertEqual(open_with.get(PROG_ID), "")
        # So acrescenta o programa a lista: o padrao do .pgn e os outros programas ficam.
        self.assertEqual(default, self.association[0])
        self.assertEqual({k: v for k, v in open_with.items() if k != PROG_ID}, self.association[1] or {})

        pgn = os.path.join(self.root, "abrir-com teste.pgn")
        with open(pgn, "w", encoding="utf-8") as out:
            out.write('[White "A"]\n[Black "B"]\n\n1. e4 e5 *\n')
        title = self.open_with(pgn)
        self.assertIsNotNone(title, "a janela nao abriu o arquivo")
        self.assertTrue(title.startswith("abrir-com teste.pgn"), title)

        self.assert_uninstalled()

    def test_atualiza_por_cima_da_versao_anterior(self):
        self.install(OLD_VERSION, f"/DIR={self.target}", "/TASKS=openwith")
        self.assertEqual(registry_values(UNINSTALL_KEY)["DisplayVersion"], OLD_VERSION)
        # Arquivo que so a versao anterior tinha: a atualizacao nao pode deixa-lo.
        stale = os.path.join(self.target, "_internal", "so-da-versao-anterior.txt")
        with open(stale, "w", encoding="utf-8") as out:
            out.write("antigo")

        # Sem /DIR nem /TASKS: a atualizacao acha a pasta e as escolhas da instalacao anterior.
        log = self.install(self.version)
        entry = registry_values(UNINSTALL_KEY)
        self.assertEqual(entry["DisplayVersion"], self.version)
        self.assertEqual(os.path.normcase(entry["InstallLocation"].rstrip("\\")), os.path.normcase(self.target))
        self.assertIn("openwith", entry["Inno Setup: Selected Tasks"].split(","))
        self.assertFalse(os.path.exists(stale))
        self.assertEqual(sorted(name for name in os.listdir(self.target) if name.startswith("unins")),
                         ["unins000.dat", "unins000.exe"])
        self.assertIn(PROG_ID, pgn_association()[1])
        with open(log, encoding="utf-8-sig", errors="replace") as source:
            self.assertIn(os.path.normcase(self.target), os.path.normcase(source.read()))
        self.convert_with_installed_cli()

        self.assert_uninstalled()


if __name__ == "__main__":
    unittest.main()
