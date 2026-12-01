# -*- coding: utf-8 -*-
"""Gera os PGNs do corpus de teste (tests/corpus/*.pgn).

Os arquivos ficam versionados. Este script existe para recriá-los e para
documentar como os casos especiais foram feitos: o arquivo em Windows-1252 e
a partida longa sintética com semente fixa.

    python tests/corpus/gerar_corpus.py
"""
import os
import random

import chess
import chess.pgn

HERE = os.path.dirname(os.path.abspath(__file__))

CASES = {
    "01_simples.pgn": """[Event "Simples"]
[Site "Rio"]
[Date "2026.03.23"]
[White "Ana"]
[Black "Bia"]
[Result "1-0"]

1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 1-0
""",
    "02_sem_event_varias.pgn": """[White "Ana"]
[Black "Bia"]

1. e4 e5 *

[White "Caio"]
[Black "Duda"]

1. d4 d5 *

[White "Eva"]
[Black "Fabio"]

1. c4 e5 *
""",
    "03_variantes_aninhadas.pgn": """[Event "Variantes"]
[White "Ana"]
[Black "Bia"]

1. e4 (1. d4 d5 (1... Nf6 2. c4 (2. Nf3 g6) 2... e6) 2. c4) (1. c4) 1... e5 2. Nf3 *
""",
    "04_numeracao_pretas.pgn": """[Event "Numeracao"]

1. e4 (1. d4 d5 2. c4 (2. Nf3 Nf6) 2... e6) (1. d4 {ideia} d5) 1... e5 *
""",
    "05_comentarios.pgn": """[Event "Comentarios"]

{Comentario antes da partida.} 1. e4 {Abre o centro.} 1... e5 ({Alternativa:} 1... c5 {Siciliana.}) 2. Nf3 {Desenvolve.} *
""",
    "06_nags.pgn": """[Event "NAGs"]

1. e4 $1 e5 $2 2. Nf3 $3 Nc6 $4 3. Bb5 $5 a6 $6 4. Ba4 $13 Nf6 $10 5. O-O $14 Be7 $250 *
""",
    "07_comandos_engine.pgn": """[Event "Comandos"]

1. e4 { [%clk 0:05:00] [%eval 0.25] } 1... e5 { [%clk 0:04:58] Simetria. } 2. Nf3 { [%csl Ge4] [%cal Gf3e5] [%foo bar] Mantido. } *
""",
    "08_fen_setup.pgn": """[Event "Final"]
[SetUp "1"]
[FEN "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"]

1. Kd2 Kd4 2. e3+ Ke4 *
""",
    "09_fen_sem_setup.pgn": """[Event "FEN sem SetUp"]
[FEN "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"]

1. Kd2 Kd4 *
""",
    "10_marcadores_diagrama.pgn": """[Event "Marcadores"]

1. e4 {#diagram Centro} 1... e5 {[%diagram]} 2. Nf3 {[#]} 2... Nc6 *
""",
    "11_exercicio.pgn": """[Event "Exercicio"]

1. e4 e5 2. Qh5 {#exercise Como defender?} 2... Nc6 3. Bc4 Nf6 4. Qxf7# 1-0
""",
    "12_invalida_e_valida.pgn": """[Event "Invalida"]

1. e4 e5 2. Bh6 Nf6 3. d4 *

[Event "Valida"]

1. d4 d5 *
""",
    "13_texto_antes.pgn": """Arquivo exportado em 2026.
Texto livre antes da primeira partida.

[Event "Depois do texto"]

1. e4 *
""",
    "14_tags_extras.pgn": """[Event "Torneio"]
[Site "Sao Paulo"]
[Date "1999.??.??"]
[Round "3"]
[White "Ana"]
[Black "Bia"]
[WhiteElo "2400"]
[BlackElo "2350"]
[ECO "C20"]
[Opening "Abertura do Peao do Rei"]
[Annotator "Corpus"]
[Result "1/2-1/2"]

1. e4 e5 1/2-1/2
""",
    "16_escape.pgn": """[Event "<script>alert(1)</script>"]
[White "A & B"]
[Black "\\"C\\""]
[Result "<b>X</b>"]

1. e4 {<img src=x onerror=alert(1)> & "aspas"} 1... e5 *
""",
    "17_lance_nulo.pgn": """[Event "Nulo"]

1. e4 -- 2. d4 *
""",
    "18_resultado_sem_tag.pgn": """[Event "Sem Result"]

1. e4 e5 0-1
""",
    "19_opera_comentada.pgn": """[Event "Paris"]
[Site "Paris FRA"]
[Date "1858.??.??"]
[White "Morphy, Paul"]
[Black "Duke Karl / Count Isouard"]
[Result "1-0"]
[ECO "C41"]

{Comentarios do corpus de teste.} 1. e4 e5 2. Nf3 d6 3. d4 Bg4 $6 {Prende o cavalo cedo demais.}
(3... exd4 4. Nxd4 {e as pretas ficam solidas.}) 4. dxe5 Bxf3 5. Qxf3 dxe5 6. Bc4 Nf6 7. Qb3 Qe7
8. Nc3 c6 9. Bg5 b5 10. Nxb5 $1 {Sacrificio para abrir linhas.} 10... cxb5 11. Bxb5+ Nbd7
12. O-O-O Rd8 13. Rxd7 $1 Rxd7 14. Rd1 Qe6 15. Bxd7+ Nxd7 16. Qb8+ $3 {[%clk 0:01:00] Sacrificio da dama.}
16... Nxb8 17. Rd8# {#diagram Mate.} 1-0
""",
    "20_sem_lances.pgn": """[Event "So cabecalho"]
[White "Ana"]
[Black "Bia"]

{Partida sem lances, apenas um comentario.} *
""",
}


def write_cp1252_case():
    text = '[Event "Codificacao"]\n[White "Lópes"]\n[Black "Gonçalves"]\n\n1. e4 {Ótimo começo.} e5 *\n'
    with open(os.path.join(HERE, "15_cp1252.pgn"), "wb") as file_obj:
        file_obj.write(text.encode("cp1252"))


def write_long_game():
    rng = random.Random(1)
    board = chess.Board()
    game = chess.pgn.Game()
    game.headers["Event"] = "Longa sintetica (semente 1)"
    node = game
    for _ in range(160):
        moves = list(board.legal_moves)
        if not moves:
            break
        move = rng.choice(moves)
        node = node.add_variation(move)
        board.push(move)
    game.headers["Result"] = board.result(claim_draw=True)
    with open(os.path.join(HERE, "21_longa_sintetica.pgn"), "w", encoding="utf-8", newline="\n") as file_obj:
        file_obj.write(str(game) + "\n")


def main():
    for name, text in CASES.items():
        with open(os.path.join(HERE, name), "w", encoding="utf-8", newline="\n") as file_obj:
            file_obj.write(text)
    write_cp1252_case()
    write_long_game()


if __name__ == "__main__":
    main()
