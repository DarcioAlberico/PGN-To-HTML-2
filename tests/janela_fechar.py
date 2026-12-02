# -*- coding: utf-8 -*-
"""Processo filho de test_g0_base: abre uma janela, fecha a sessão e relata.

Fechar destrói estado do Qt; no processo da suíte isso derrubaria a janela
compartilhada (UI-RNF-09). Imprime JSON: pastas de sessão que sobraram e se o
worker ainda está vivo.
"""
import json
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "PGN_To_HTML_2"))

import PGN_para_Livro_PERFEITO8 as backend  # noqa: E402
import pgn_qt_window  # noqa: E402

app = pgn_qt_window.App(backend)
app.worker.submit(lambda progress, cancel: None)
app.worker.wait(10)
folders = [app.session_dir, app.manual_diagram_root]
app.close_session()
print(json.dumps({"folders_left": [os.path.exists(f) for f in folders], "worker_alive": app.worker._thread.is_alive()}))
