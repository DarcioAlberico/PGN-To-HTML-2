# -*- coding: utf-8 -*-
"""Desempenho da janela (UI-RNF-03): linha de base do G0, remedida em todo portão.

    python tools/ui_perf.py            # as três medidas, cada uma num processo novo

- abrir: do início do processo até a janela visível e ociosa (meta: <= 1,5 s).
- tema: trocar o tema com 50 partidas processadas até a prévia terminar de
  carregar (meta: <= 500 ms).
- pulsacao: maior intervalo de um QTimer de 10 ms enquanto 300 partidas são
  processadas e mostradas (meta: nenhum bloqueio > 100 ms).

Imprime JSON na última linha. Mede; não reprova (o teste lento de
tests/test_g6_desempenho.py reprova a pulsação acima de 100 ms).
"""
import json
import os
import subprocess
import sys
import tempfile
import time

STARTED = time.perf_counter()
REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_DIR, "PGN_To_HTML_2"))
sys.path.insert(0, os.path.join(REPO_DIR, "tools"))
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="ui_perf_appdata_")

GAME = ('[Event "Desempenho {n}"]\n[White "Ana"]\n[Black "Bia"]\n[ECO "C60"]\n\n'
        "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 {{Ruy Lopez, comentario curto}} 4. Ba4 Nf6 5. O-O Be7 "
        "6. Re1 b5 7. Bb3 d6 8. c3 O-O {{#diagram}} 9. h3 Na5 10. Bc2 c5 1-0\n\n")


def games(count):
    return "".join(GAME.format(n=i) for i in range(count))


def _window():
    from unittest import mock

    import ui_snapshot  # ambiente offscreen, fontes e GPU, e o QApplication com a fonte fixa
    import PGN_para_Livro_PERFEITO8 as backend
    import pgn_qt_window

    ui_snapshot._qt_app()
    patcher = mock.patch.object(pgn_qt_window.App, "show_result")
    patcher.start()
    window = pgn_qt_window.App(backend)
    window.window.show()
    return window


def _process(window, count):
    window.txt_pgn.setPlainText(games(count))
    window.iniciar_processamento()
    while not window.worker.wait(0.01):
        window.qt_app.processEvents()
    window.check_queue()


def measure_open():
    window = _window()
    window.qt_app.processEvents()
    return {"abrir_s": round(time.perf_counter() - STARTED, 3)}


def measure_theme():
    import ui_snapshot

    window = _window()
    _process(window, 50)
    window.focus_preview()  # previa ao lado da fonte (G2 2.3)
    window.refresh_html_viewer_now()
    ui_snapshot._wait(signal=window.html_view.loadFinished, timeout_ms=15000)
    combo = window.css_preset_combo
    target = next(i for i in range(combo.count()) if combo.itemData(i) == "modern")
    automatic = window.should_auto_refresh_viewer()
    started = time.perf_counter()
    combo.setCurrentIndex(target)
    if not automatic:  # documento "grande" (> 45 mil caracteres): a prévia só muda com Atualizar Viewer
        window.refresh_html_viewer_now()
    ui_snapshot._wait(signal=window.html_view.loadFinished, timeout_ms=15000)
    return {"tema_50_partidas_ms": round(1000 * (time.perf_counter() - started)),
            "tema_atualiza_sozinho": automatic, "html_50_partidas_caracteres": len(window.txt_html.toPlainText())}


def measure_heartbeat():
    from PySide6.QtCore import QTimer

    window = _window()
    ticks = []
    timer = QTimer()
    timer.setInterval(10)
    timer.timeout.connect(lambda: ticks.append(time.perf_counter()))
    timer.start()
    _process(window, 300)
    # O realce do HTML anda em lotes (UI-RNF-03): a medida cobre até ele acabar, e mais 1 s
    # para a prévia agendada carregar.
    limit = time.perf_counter() + 30
    while window.html_highlighter.progressive and time.perf_counter() < limit:
        window.qt_app.processEvents()
    highlighted = not window.html_highlighter.progressive
    end = time.perf_counter() + 1.0
    while time.perf_counter() < end:
        window.qt_app.processEvents()
    timer.stop()
    gaps = [b - a for a, b in zip(ticks, ticks[1:], strict=False)]
    return {"pulsacao_300_partidas_max_ms": round(1000 * max(gaps)), "pulsacoes": len(ticks),
            "realce_completo": highlighted}


MEASURES = {"abrir": measure_open, "tema": measure_theme, "pulsacao": measure_heartbeat}


def main(argv):
    if argv and argv[0] in MEASURES:
        print(json.dumps(MEASURES[argv[0]]()))
        return 0
    report = {}
    for name in MEASURES:
        done = subprocess.run([sys.executable, os.path.abspath(__file__), name], capture_output=True, text=True,
                              timeout=600)
        lines = done.stdout.strip().splitlines()
        report.update(json.loads(lines[-1]) if lines else {name: "falhou: " + done.stderr[-300:]})
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
