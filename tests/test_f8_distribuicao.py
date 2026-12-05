# -*- coding: utf-8 -*-
"""F8: distribuição (fontes como recurso do pacote, leitura do nome das fontes)."""
import os
import sys
import tempfile
import unittest
from unittest import mock

import chess_diagrams

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def font_with_names(directory, filename, records):
    """Cópia da fonte de diagrama padrão com a tabela name trocada por `records` [(nameID, texto)]."""
    from fontTools.ttLib import TTFont

    font = TTFont(chess_diagrams.get_merida_font_source_path())
    table = font["name"]
    table.names = []
    # Um idioma por registro: setName substitui registro com os mesmos IDs, e
    # ao gravar a tabela fica em ordem de idioma, a mesma ordem da lista.
    for language, (name_id, text) in enumerate(records, start=0x401):
        table.setName(text, name_id, 3, 1, language)
    path = os.path.join(directory, filename)
    font.save(path)
    return path


class FontFamilyTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = folder.name

    def test_family_is_the_first_family_record(self):
        # O primeiro registro 1 vale, mesmo quando é igual ao nome do arquivo.
        path = font_with_names(self.dir, "Abc.ttf", [(4, "Abc Completo"), (1, "Abc"), (1, "Outra")])
        self.assertEqual(chess_diagrams._read_font_family(path), "Abc")

    def test_blank_family_records_are_skipped(self):
        path = font_with_names(self.dir, "Abc.ttf", [(1, "   "), (1, "Xadrez Fino")])
        self.assertEqual(chess_diagrams._read_font_family(path), "Xadrez Fino")

    def test_font_without_family_record_uses_the_file_name(self):
        path = font_with_names(self.dir, "Sem Nome.ttf", [(4, "Nome Completo")])
        self.assertEqual(chess_diagrams._read_font_family(path), "Sem Nome")

    def test_unreadable_font_uses_the_file_name(self):
        path = os.path.join(self.dir, "Quebrada.ttf")
        with open(path, "wb") as out:
            out.write(b"isto nao e uma fonte")
        self.assertEqual(chess_diagrams._read_font_family(path), "Quebrada")

    def test_without_fonttools_the_file_name_is_used(self):
        with mock.patch.object(chess_diagrams, "TTFont", None):
            self.assertEqual(chess_diagrams._read_font_family("C:/x/ChessMerida.ttf"), "ChessMerida")

    def test_real_fonts_keep_their_families(self):
        families = {os.path.basename(spec["font_path"]): spec["font_family"]
                    for spec in chess_diagrams.get_diagram_font_specs()}
        self.assertEqual(families.get("ChessCuernavaca.ttf"), "ChessCuernavaca")
        self.assertEqual(families.get("ChessTepoztlan.ttf"), "ChessTepoztlan")
        self.assertEqual(families.get("ChessJiutepec.ttf"), "ChessJiutepec")


class PackagedFontTests(unittest.TestCase):
    """RNF-06: as fontes vêm do próprio pacote, achadas com importlib.resources."""

    def test_fonts_are_package_resources(self):
        package_fonts = os.path.join(os.path.dirname(os.path.abspath(chess_diagrams.__file__)), "Fonts")
        self.assertEqual(list(chess_diagrams._iter_font_search_dirs()), [package_fonts])
        self.assertEqual(os.path.dirname(chess_diagrams.get_merida_font_source_path()), package_fonts)


@unittest.skipUnless(os.environ.get("PGN_TESTES_LENTOS"), "defina PGN_TESTES_LENTOS=1 para rodar")
class InstalledPackageTests(unittest.TestCase):
    """Wheel instalado numa venv fora do repositório, comandos rodando de outra pasta.

    A venv usa os pacotes já instalados no Python (--system-site-packages) para
    não baixar PySide6 de novo; o próprio programa entra só pelo wheel.
    """

    @classmethod
    def setUpClass(cls):
        import subprocess

        cls._folder = tempfile.TemporaryDirectory()
        root = cls._folder.name
        run = lambda *args: subprocess.run(args, check=True, capture_output=True, text=True, timeout=600)  # noqa: E731
        run(sys.executable, "-m", "pip", "wheel", REPO_DIR, "--no-deps", "--no-build-isolation", "-w", root)
        wheel = next(os.path.join(root, n) for n in os.listdir(root) if n.endswith(".whl"))
        run(sys.executable, "-m", "venv", "--system-site-packages", os.path.join(root, "venv"))
        cls.scripts = os.path.join(root, "venv", "Scripts")
        run(os.path.join(cls.scripts, "python.exe"), "-m", "pip", "install", "--no-deps", "--no-index", wheel)
        cls.work = os.path.join(root, "trabalho")
        os.makedirs(cls.work)

    @classmethod
    def tearDownClass(cls):
        cls._folder.cleanup()

    def command(self, *args):
        import subprocess

        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        return subprocess.run(args, cwd=self.work, env=env, capture_output=True, text=True, timeout=300)

    def test_package_and_fonts_come_from_the_venv(self):
        probe = self.command(os.path.join(self.scripts, "python.exe"), "-c",
                             "import PGN_To_HTML_2.chess_diagrams as c; print(c.__file__); "
                             "print(c.get_merida_font_source_path())")
        package_file, font = probe.stdout.split()
        self.assertTrue(package_file.startswith(self.scripts.rsplit(os.sep, 1)[0]), package_file)
        self.assertTrue(font.startswith(os.path.dirname(package_file)), font)

    def test_command_line_writes_every_format(self):
        from docx import Document

        source = os.path.join(REPO_DIR, "tests", "corpus", "10_marcadores_diagrama.pgn")
        cli = os.path.join(self.scripts, "pgn-to-html.exe")
        for name, style in (("livro.html", "merida"), ("livro.epub", "merida"), ("livro.docx", "classic"),
                            ("livro.pdf", "classic")):
            with self.subTest(saida=name):
                result = self.command(cli, source, "-o", name, "--style", style)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertGreater(os.path.getsize(os.path.join(self.work, name)), 1000)
        self.assertTrue(os.path.isfile(os.path.join(self.work, "Fonts", "ChessCuernavaca.ttf")))
        pictures = Document(os.path.join(self.work, "livro.docx")).inline_shapes
        self.assertGreater(len(pictures), 0)

    def test_window_entry_point_imports_as_a_package(self):
        probe = self.command(os.path.join(self.scripts, "python.exe"), "-c",
                             "from PGN_To_HTML_2.PGN_para_Livro_PERFEITO8 import main; print(callable(main))")
        self.assertEqual(probe.stdout.strip(), "True", probe.stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.scripts, "pgn-to-html-gui.exe")))


# DLLs que ficam no System32 so porque algo as instalou (Visual C++, Python, pywin32): numa
# maquina limpa nao existem, entao o executavel tem de leva-las.
REDISTRIBUTABLE_DLLS = ("vcruntime", "msvcp", "vcomp", "concrt", "vccorlib", "mfc", "ucrtbased",
                        "python", "pythoncom", "pywintypes")


# Pacotes que registram a propria pasta com os.add_dll_directory ao serem importados
# (PySide6/__init__.py, _additional_dll_directories); os plugins do Qt acham Qt6Core la.
REGISTERED_DLL_PACKAGES = ("PySide6", "shiboken6")


def dlls_from_outside(app_dir):
    """{dll: [binarios que a importam]} para as DLLs que o pacote nao fornece a quem as importa.

    Le a tabela de importacao (e a de importacao adiada) de cada .exe, .dll e .pyd. Uma DLL
    vale se estiver onde o Windows a procura dentro do pacote: a pasta do proprio binario,
    `_internal` (o PyInstaller a registra com SetDllDirectory), a pasta do executavel e, para
    os binarios desses pacotes, as pastas de REGISTERED_DLL_PACKAGES. Uma copia em outra pasta
    do pacote nao conta. Os conjuntos de API (api-ms-win-*, ext-ms-*)
    sao resolvidos pelo proprio Windows."""
    import pefile

    app_dir = os.path.normcase(os.path.abspath(app_dir))

    def names_in(folder):
        try:
            return {name.lower() for name in os.listdir(folder)}
        except OSError:
            return set()

    internal = os.path.join(app_dir, "_internal")
    shared = names_in(app_dir) | names_in(internal)
    packages = [os.path.join(internal, package) for package in REGISTERED_DLL_PACKAGES]
    registered = shared.union(*(names_in(folder) for folder in packages))
    binaries = [os.path.join(folder, name) for folder, _, names in os.walk(app_dir) for name in names
                if name.lower().endswith((".exe", ".dll", ".pyd"))]
    directories = [pefile.DIRECTORY_ENTRY[d] for d in ("IMAGE_DIRECTORY_ENTRY_IMPORT", "IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT")]
    folders = {}
    outside = {}
    for path in binaries:
        try:
            pe = pefile.PE(path, fast_load=True)
        except pefile.PEFormatError:
            continue
        try:
            pe.parse_data_directories(directories=directories)
            entries = getattr(pe, "DIRECTORY_ENTRY_IMPORT", []) + getattr(pe, "DIRECTORY_ENTRY_DELAY_IMPORT", [])
            imported = {entry.dll.decode("ascii", "replace").lower() for entry in entries}
        finally:
            pe.close()
        folder = os.path.dirname(path)
        local = folders.setdefault(folder, names_in(folder))
        # As pastas registradas so valem depois do import do PySide6: para os binarios dele,
        # nao para o python313.dll e os .pyd que carregam antes.
        inside_package = any(os.path.commonpath([folder, package]) == package for package in packages)
        visible = registered if inside_package else shared
        for dll in sorted(imported):
            if dll not in local and dll not in visible and not dll.startswith(("api-ms-win-", "ext-ms-")):
                outside.setdefault(dll, []).append(os.path.relpath(path, app_dir))
    return outside


@unittest.skipUnless(os.environ.get("PGN_TESTES_EXE"), "defina PGN_TESTES_EXE=1 (gera o executavel, alguns minutos)")
class ExecutableTests(unittest.TestCase):
    """F8.3: o executável converte o corpus sem Python no ambiente.

    PGN_EXE_DIR aponta para um executável já gerado (pasta PGN-To-HTML);
    sem ela, o teste gera um com tools/build_exe.py numa pasta temporária.
    """

    @classmethod
    def setUpClass(cls):
        cls._folder = tempfile.TemporaryDirectory()
        root = cls._folder.name
        cls.app_dir = os.environ.get("PGN_EXE_DIR")
        if not cls.app_dir:
            sys.path.insert(0, os.path.join(REPO_DIR, "tools"))
            import build_exe

            cls.app_dir = build_exe.build(os.path.join(root, "dist"), os.path.join(root, "build"))
        cls.work = os.path.join(root, "trabalho")
        os.makedirs(cls.work)
        windows = os.environ.get("SystemRoot", r"C:\Windows")
        cls.env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHON") and k.upper() != "PATH"}
        cls.env["PATH"] = os.pathsep.join([os.path.join(windows, "System32"), windows])

    @classmethod
    def tearDownClass(cls):
        cls._folder.cleanup()

    def run_program(self, *args, timeout=300):
        import subprocess

        return subprocess.run(args, cwd=self.work, env=self.env, capture_output=True, text=True, timeout=timeout)

    def test_console_program_converts_the_corpus_to_every_format(self):
        import shutil

        from docx import Document

        cli = os.path.join(self.app_dir, "pgn-to-html-cli.exe")
        corpus = os.path.join(REPO_DIR, "tests", "corpus")
        import PGN_para_Livro_PERFEITO8 as app

        text = "".join(app.read_pgn_file(os.path.join(corpus, n))[0] + "\n\n"  # o corpus tem um arquivo cp1252
                       for n in sorted(os.listdir(corpus)) if n.endswith(".pgn"))
        with open(os.path.join(self.work, "corpus.pgn"), "w", encoding="utf-8") as out:
            out.write(text)
        for name, style in (("livro.html", "merida"), ("livro.epub", "merida"), ("livro.docx", "classic"),
                            ("livro.pdf", "classic")):
            with self.subTest(saida=name):
                result = self.run_program(cli, "corpus.pgn", "-o", name, "--style", style)
                self.assertIn(result.returncode, (0, 2), result.stdout + result.stderr)  # 2: com avisos (partidas invalidas do corpus)
                self.assertGreater(os.path.getsize(os.path.join(self.work, name)), 1000)
        self.assertTrue(os.path.isfile(os.path.join(self.work, "Fonts", "ChessCuernavaca.ttf")))
        self.assertGreater(len(Document(os.path.join(self.work, "livro.docx")).inline_shapes), 0)
        shutil.rmtree(os.path.join(self.work, "Diagrams"), ignore_errors=True)

    def test_every_dll_is_bundled_or_part_of_windows(self):
        """Pendencia "maquina sem Python": tirar o Python do PATH nao prova que o executavel roda
        numa maquina limpa, porque o System32 daqui tem o que o Visual C++ e o Python
        instalaram. Cada DLL importada tem de vir do pacote ou ser do proprio Windows."""
        try:
            import pefile  # noqa: F401 (vem com o PyInstaller)
        except ImportError:
            self.skipTest("pefile indisponivel")
        system32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
        outside = dlls_from_outside(self.app_dir)
        self.assertGreater(len(outside), 10)  # kernel32, user32... a varredura leu as tabelas
        missing = {dll: users[:3] for dll, users in outside.items() if not os.path.isfile(os.path.join(system32, dll))}
        redistributable = {dll: users[:3] for dll, users in outside.items() if dll.startswith(REDISTRIBUTABLE_DLLS)}
        self.assertEqual(missing, {}, "DLLs que nem o pacote nem o Windows tem")
        self.assertEqual(redistributable, {}, "DLLs do Visual C++ ou do Python vindas de fora do pacote")

    def test_only_fonts_with_a_known_license_are_bundled(self):
        """SemFign.TTF (so local, sem licenca) e as fontes que sairam nao vao no executavel,
        mesmo quando estao na pasta Fonts/ de quem gera."""
        sys.path.insert(0, os.path.join(REPO_DIR, "tools"))
        import build_exe

        fonts = os.path.join(self.app_dir, "_internal", "PGN_To_HTML_2", "Fonts")
        bundled = {name.lower() for name in os.listdir(fonts) if name.lower().endswith(build_exe.FONT_EXTENSIONS)}
        self.assertEqual(bundled, build_exe.distributable_fonts())
        self.assertTrue(os.path.isfile(os.path.join(fonts, "ChessGraphics-COPYING.md")))

    def test_unused_qt_parts_are_left_out(self):
        """O build tira o que o programa nao carrega (build_exe.prune_unused_qt): 560 MB -> 384 MB."""
        qt = os.path.join(self.app_dir, "_internal", "PySide6")
        self.assertFalse(os.path.exists(os.path.join(qt, "qml")))
        resources = os.listdir(os.path.join(qt, "resources"))
        self.assertFalse([name for name in resources if ".debug." in name or "devtools" in name])
        self.assertIn("qtwebengine_resources.pak", resources)
        self.assertFalse([name for name in os.listdir(qt) if name.lower().startswith(("qt63d", "qt6quick3d", "qt6charts"))])
        size = sum(os.path.getsize(os.path.join(folder, name))
                   for folder, _, names in os.walk(self.app_dir) for name in names)
        self.assertLess(size, 450 * 2**20)

    def test_icons_license_and_svg_plugin_are_bundled(self):
        """G4 (4.5): os icones Lucide, a licenca deles e o plugin que desenha SVG vao no executavel."""
        import glob

        icons = glob.glob(os.path.join(self.app_dir, "**", "icons", "folder-open.svg"), recursive=True)
        self.assertEqual(len(icons), 1, icons)
        folder = os.path.dirname(icons[0])
        self.assertTrue(os.path.isfile(os.path.join(folder, "LICENSE-lucide.txt")))
        self.assertEqual(len(glob.glob(os.path.join(folder, "*.svg"))), 9)
        self.assertTrue(glob.glob(os.path.join(self.app_dir, "**", "imageformats", "qsvg*.dll"), recursive=True))
        # Icone da janela (.ico, lido pelo plugin qico) e o dos .pgn, que o instalador registra.
        for name in ("programa.ico", "arquivo-pgn.ico"):
            self.assertTrue(os.path.isfile(os.path.join(folder, name)), name)
        self.assertTrue(glob.glob(os.path.join(self.app_dir, "**", "imageformats", "qico*.dll"), recursive=True))

    def test_both_programs_carry_the_program_icon(self):
        """O icone dentro do .exe e o que o Explorer, os atalhos e a desinstalacao mostram."""
        import ctypes
        import io
        from ctypes import wintypes

        from PIL import Image, ImageChops, ImageStat
        from PySide6.QtCore import QBuffer, QIODevice
        from PySide6.QtGui import QImage

        user32 = ctypes.windll.user32
        user32.PrivateExtractIconsW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                                ctypes.POINTER(wintypes.HICON), ctypes.POINTER(wintypes.UINT),
                                                wintypes.UINT, wintypes.UINT]
        user32.DestroyIcon.argtypes = [wintypes.HICON]

        def icon_from(path, size):
            handle, ident = wintypes.HICON(), wintypes.UINT()
            self.assertEqual(user32.PrivateExtractIconsW(path, 0, size, size, ctypes.byref(handle),
                                                         ctypes.byref(ident), 1, 0), 1)
            try:
                buffer = QBuffer()
                buffer.open(QIODevice.OpenModeFlag.WriteOnly)
                QImage.fromHICON(handle.value).save(buffer, "PNG")
            finally:
                user32.DestroyIcon(handle)
            return Image.open(io.BytesIO(bytes(buffer.data()))).convert("RGBA")

        expected = Image.open(os.path.join(REPO_DIR, "PGN_To_HTML_2", "icons", "programa.ico"))
        expected.size = (48, 48)
        expected = expected.copy().convert("RGBA")
        for name in ("PGN-To-HTML.exe", "pgn-to-html-cli.exe"):
            with self.subTest(name):
                # Contar icones nao basta: sem o nosso, o PyInstaller poe o dele.
                actual = icon_from(os.path.join(self.app_dir, name), 48)
                difference = sum(ImageStat.Stat(ImageChops.difference(actual, expected)).mean) / 4
                self.assertLess(difference, 2, name)

    def test_window_program_starts_and_stays_open(self):
        import subprocess
        import time

        env = dict(self.env, QT_QPA_PLATFORM="offscreen")
        window = subprocess.Popen([os.path.join(self.app_dir, "PGN-To-HTML.exe")], cwd=self.work, env=env)
        try:
            time.sleep(10)
            self.assertIsNone(window.poll(), "a janela fechou sozinha")
        finally:
            window.kill()
            window.wait(30)


class FrozenPrintingTests(unittest.TestCase):
    """No executável não há .py nem Python: o filho da impressão é o próprio programa de console."""

    def test_child_is_the_python_script_outside_the_executable(self):
        import qt_pdf

        with mock.patch.object(sys, "frozen", False, create=True):
            self.assertEqual(qt_pdf.child_command("a.html", "a.pdf"),
                             [sys.executable, os.path.abspath(qt_pdf.__file__), "a.html", "a.pdf"])

    def test_child_is_the_console_program_inside_the_executable(self):
        import qt_pdf

        app_dir = os.path.join("C:", os.sep, "Programas", "PGN-To-HTML")
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "executable", os.path.join(app_dir, "PGN-To-HTML.exe")):
            self.assertEqual(qt_pdf.child_command("a.html", "a.pdf"),
                             [os.path.join(app_dir, "pgn-to-html-cli.exe"), "--imprimir-pdf", "a.html", "a.pdf"])

    def test_launcher_prints_when_asked_and_runs_the_program_otherwise(self):
        import qt_pdf

        program = mock.Mock(return_value=0)
        with mock.patch.object(qt_pdf, "print_html_to_pdf") as printer:
            self.assertEqual(qt_pdf.dispatch(["exe", "--imprimir-pdf", "a.html", "a.pdf"], program), 0)
            printer.assert_called_once_with("a.html", "a.pdf")
            program.assert_not_called()
            self.assertEqual(qt_pdf.dispatch(["exe", "livro.pgn"], program), 0)
            program.assert_called_once_with()
        with mock.patch.object(qt_pdf, "print_html_to_pdf", side_effect=RuntimeError("sem pagina")), \
                mock.patch("sys.stderr") as stderr:
            self.assertEqual(qt_pdf.dispatch(["exe", "--imprimir-pdf", "a.html", "a.pdf"], program), 1)
        stderr.buffer.write.assert_any_call("sem pagina".encode("utf-8"))  # em UTF-8, como o pai le
        import io

        text_only = io.StringIO()  # stderr sem buffer de bytes: escreve o texto mesmo
        with mock.patch.object(qt_pdf, "print_html_to_pdf", side_effect=RuntimeError("sem pagina")), \
                mock.patch("sys.stderr", text_only):
            self.assertEqual(qt_pdf.dispatch(["exe", "--imprimir-pdf", "a.html", "a.pdf"], program), 1)
        self.assertEqual(text_only.getvalue(), "sem pagina")

    def test_child_never_opens_a_console_window(self):
        import subprocess

        import qt_pdf

        child = mock.Mock(returncode=0)  # G3 (3.7): Popen, para poder cancelar
        child.communicate.return_value = ("", "")
        with mock.patch.object(qt_pdf.subprocess, "Popen", return_value=child) as popen:
            qt_pdf.render_pdf_with_qt("a.html", "a.pdf")
        self.assertEqual(popen.call_args.kwargs.get("creationflags"), getattr(subprocess, "CREATE_NO_WINDOW", 0))


class PackagedThemeTests(unittest.TestCase):
    """Os temas CSS também são recursos do pacote, como as fontes."""

    def test_themes_come_from_the_package(self):
        import html_export

        package_styles = os.path.join(os.path.dirname(os.path.abspath(html_export.__file__)), "styles")
        self.assertEqual(html_export._find_style_path("modern.css"), os.path.join(package_styles, "modern.css"))
        with self.assertRaisesRegex(FileNotFoundError, "Tema CSS não encontrado: nao_existe.css"):
            html_export._find_style_path("nao_existe.css")
        with tempfile.TemporaryDirectory() as elsewhere:  # nada de procurar fora do pacote
            os.makedirs(os.path.join(elsewhere, "styles"))
            open(os.path.join(elsewhere, "styles", "modern.css"), "w").close()
            with mock.patch.object(sys, "_MEIPASS", elsewhere, create=True):
                self.assertEqual(html_export._find_style_path("modern.css"),
                                 os.path.join(package_styles, "modern.css"))


class LicenseTests(unittest.TestCase):
    """Licença MIT do código, e o aviso de terceiros que diz o que ela não cobre."""

    def test_project_is_mit_and_names_what_mit_does_not_cover(self):
        try:
            import tomllib
        except ImportError:  # Python 3.10
            self.skipTest("tomllib indisponivel")
        with open(os.path.join(REPO_DIR, "pyproject.toml"), "rb") as source:
            project = tomllib.load(source)["project"]
        self.assertEqual(project["license"], "MIT")
        self.assertEqual(sorted(project["license-files"]), ["LICENSE", "THIRD_PARTY_NOTICES.md"])
        with open(os.path.join(REPO_DIR, "LICENSE"), encoding="utf-8") as source:
            self.assertTrue(source.read().startswith("MIT License"))
        with open(os.path.join(REPO_DIR, "THIRD_PARTY_NOTICES.md"), encoding="utf-8") as source:
            notices = source.read()
        for name in ("python-chess", "PySide6", "EbookLib", "python-docx", "Pillow", "fontTools",
                     "ChessCuernavaca.ttf", "ChessTepoztlan.ttf", "ChessJiutepec.ttf", "SkakNew.otf"):
            self.assertIn(name, notices)

    def test_executable_carries_the_license_files(self):
        with open(os.path.join(REPO_DIR, "packaging", "pgn_to_html.spec"), encoding="utf-8") as source:
            spec = source.read()
        self.assertIn('"LICENSE"', spec)
        self.assertIn('"THIRD_PARTY_NOTICES.md"', spec)


class OutputFolderTests(unittest.TestCase):
    """convert_pgn grava diagramas: a pasta tem de ser escolhida por quem chama."""

    def test_conversion_without_a_folder_is_refused(self):
        import converter

        before = set(os.listdir(os.getcwd()))
        with self.assertRaisesRegex(TypeError, "output_dir"):
            converter.convert_pgn('[Event "D"]\n\n1. e4 {#diagram} e5 *')
        self.assertEqual(set(os.listdir(os.getcwd())), before)


class ClassicPngTests(unittest.TestCase):
    """O PNG do diagrama clássico (usado no DOCX) sai sem Cairo, que é uma DLL nativa."""

    def test_png_without_cairo(self):
        import chess
        import chess.svg
        from PIL import Image

        svg = chess.svg.board(chess.Board(), size=360)
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "tabuleiro.png")
            with mock.patch.dict(sys.modules, {"cairosvg": None, "cairocffi": None}):  # maquina sem Cairo
                chess_diagrams.generate_png(svg, path, size=360)
            with Image.open(path) as image:
                pixels = image.convert("RGB")
                size = image.size
                # a1 é casa escura e h1 é clara (cores do chess.svg); as peças ficam no meio da casa.
                a1 = pixels.getpixel((22, 338))
                h1 = pixels.getpixel((338, 338))
        self.assertEqual(size, (360, 360))
        self.assertLess(sum(a1), sum(h1))



@unittest.skipUnless(os.environ.get("PGN_INSTALADOR"), "defina PGN_INSTALADOR=<setup.exe> (instala e desinstala)")
class InstallerTests(unittest.TestCase):
    """O instalador de verdade: instala em silencio numa pasta temporaria, so para o usuario e
    sem "Abrir com", usa o programa instalado e desinstala, sem deixar nada."""

    APP_ID = "{FEC907B7-AD74-4294-A27C-77783601759C}_is1"
    UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall" + "\\" + APP_ID

    @staticmethod
    def shortcuts(log):
        """Atalhos que o instalador criou, lidos do log dele. O APPDATA destes testes e
        temporario (conftest); o instalador usa a pasta do menu Iniciar de verdade."""
        with open(log, encoding="utf-8-sig", errors="replace") as source:
            return [line.split("Dest filename:", 1)[1].strip() for line in source
                    if "Dest filename:" in line and line.rstrip().lower().endswith(".lnk")]

    def uninstall_entry(self):
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.UNINSTALL_KEY) as key:
                return winreg.QueryValueEx(key, "InstallLocation")[0]
        except FileNotFoundError:
            return None

    def test_instala_usa_e_desinstala(self):
        import subprocess
        import time

        if self.uninstall_entry() is not None:
            self.skipTest("o programa ja esta instalado para este usuario; o teste nao mexe nessa instalacao")
        setup = os.environ["PGN_INSTALADOR"]
        with tempfile.TemporaryDirectory() as root:
            target = os.path.join(root, "PGN-To-HTML")
            log = os.path.join(root, "setup.log")
            done = subprocess.run([setup, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER",
                                   f"/DIR={target}", "/TASKS=", f"/LOG={log}"], timeout=600)
            try:
                self.assertEqual(done.returncode, 0, log)
                for name in ("PGN-To-HTML.exe", "pgn-to-html-cli.exe", "unins000.exe",
                             os.path.join("_internal", "LICENSE"), os.path.join("_internal", "THIRD_PARTY_NOTICES.md")):
                    self.assertTrue(os.path.isfile(os.path.join(target, name)), name)
                self.assertEqual(os.path.normcase(self.uninstall_entry().rstrip("\\")), os.path.normcase(target))
                shortcuts = self.shortcuts(log)
                self.assertEqual([os.path.basename(path) for path in shortcuts], ["PGN → Livro de Xadrez.lnk"])
                self.assertTrue(os.path.isfile(shortcuts[0]))
                # O programa instalado converte um PGN (com o tabuleiro invertido, a ultima funcao nova).
                pgn = os.path.join(root, "p.pgn")
                with open(pgn, "w", encoding="utf-8") as out:
                    out.write('[Event "I"]\n\n1. e4 {[%diag flip]} e5 *\n')
                html = os.path.join(root, "livro.html")
                run = subprocess.run([os.path.join(target, "pgn-to-html-cli.exe"), pgn, "-o", html, "--no-timestamp"],
                                     capture_output=True, text=True, timeout=300)
                self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
                with open(html, encoding="utf-8") as source:
                    self.assertIn('data-flipped="true"', source.read())
            finally:
                uninstaller = os.path.join(target, "unins000.exe")
                if os.path.isfile(uninstaller):
                    subprocess.run([uninstaller, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], timeout=600)
                # O desinstalador se copia para a pasta temporaria e termina sozinho: espera o fim.
                deadline = time.monotonic() + 120
                while time.monotonic() < deadline and (os.path.exists(os.path.join(target, "PGN-To-HTML.exe"))
                                                       or self.uninstall_entry() is not None):
                    time.sleep(1)
            self.assertFalse(os.path.exists(os.path.join(target, "PGN-To-HTML.exe")))
            self.assertFalse(os.path.exists(os.path.join(target, "_internal")))
            self.assertIsNone(self.uninstall_entry())
            self.assertFalse([path for path in self.shortcuts(log) if os.path.exists(path)])

if __name__ == "__main__":
    unittest.main()
