# -*- coding: utf-8 -*-
"""G4 (4.6, UI-RNF-02): nenhum texto cortado a 150% e 200% de escala nem com o Tamanho do texto
da interface em 150%. Cada medida e um processo proprio (QT_SCALE_FACTOR so vale na partida)."""
import json
import os
import subprocess
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication, QLabel, QPushButton
except ImportError:  # PySide6 ausente
    QApplication = None

import conftest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
import ui_clipping  # noqa: E402


@unittest.skipIf(QApplication is None, "PySide6 indisponivel")
class DetectorTests(unittest.TestCase):
    """O detector acha um corte de verdade (sem isso, "nenhum corte" nao prova nada)."""

    @classmethod
    def setUpClass(cls):
        conftest.shared_window()

    def test_rotulo_e_botao_estreitos_sao_cortes(self):
        label = QLabel("Um rótulo comprido demais para vinte pixels")
        label.resize(20, label.sizeHint().height())
        self.assertIn("largura", ui_clipping.clipped(label))
        button = QPushButton("Gerar livro")
        button.resize(button.sizeHint().width(), 8)
        self.assertIn("altura", ui_clipping.clipped(button))

    def test_texto_que_quebra_precisa_da_altura_toda(self):
        label = QLabel("palavra " * 40)
        label.setWordWrap(True)
        label.resize(120, 20)
        self.assertIn("altura", ui_clipping.clipped(label))
        label.resize(120, label.heightForWidth(120))
        self.assertIsNone(ui_clipping.clipped(label))

    def test_escondido_de_lado_numa_rolagem_e_corte(self):
        from PySide6.QtWidgets import QScrollArea

        area = QScrollArea()
        label = QLabel("Comentário curto na mesma linha até")
        area.setWidget(label)
        area.resize(60, 80)
        area.show()
        QApplication.processEvents()
        self.assertIn("visivel", ui_clipping.clipped(label))
        area.hide()

    def test_cabe_nao_e_corte(self):
        label = QLabel("Tema do livro")
        label.resize(label.sizeHint())
        self.assertIsNone(ui_clipping.clipped(label))
        self.assertIsNone(ui_clipping.clipped(QLabel("")))


class JanelaTests(unittest.TestCase):
    def run_check(self, *args, minimum=80):
        process = subprocess.run([sys.executable, os.path.join(REPO, "tools", "ui_clipping.py"), *args],
                                 capture_output=True, text=True, encoding="utf-8", timeout=180,
                                 env=conftest.child_env(), cwd=REPO)
        report = json.loads(process.stdout.strip().splitlines()[-1])
        self.assertGreater(report["verificados"], minimum, report)  # a janela inteira, nao uma tela vazia
        width = int(args[args.index("--tamanho") + 1].split("x")[0]) if "--tamanho" in args else 1280
        self.assertEqual(report["janela"][0], width, report)  # nada forcou a janela a crescer
        self.assertEqual(report["cortes"], [], report)
        self.assertEqual(process.returncode, 0)
        return report

    def test_escala_150(self):
        self.run_check("--escala", "1.5")

    def test_escala_200(self):
        self.run_check("--escala", "2.0")

    def test_texto_150_claro_e_escuro(self):
        # A 1280 px o painel do livro se recolhe (nao cabe com texto grande); a 1920, aberto.
        self.run_check("--texto", "150", minimum=40)
        self.run_check("--texto", "150", "--tamanho", "1920x1080")
        self.run_check("--texto", "150", "--tamanho", "1920x1080", "--modo", "dark")

    def test_texto_200_sem_janela_maior_que_a_tela(self):
        self.run_check("--texto", "200", minimum=30)  # a previa vira aba: so a fonte aparece
        self.run_check("--texto", "200", "--tamanho", "1920x1080", minimum=40)


if __name__ == "__main__":
    unittest.main()
