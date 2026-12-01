# Corpus de PGNs de teste

Cada arquivo cobre um caso do conversor. Os testes *golden* (`tests/test_golden.py`) convertem cada um e comparam o resultado com `tests/golden/`.

Para recriar os PGNs (os arquivos são versionados): `python tests/corpus/gerar_corpus.py`.

| Arquivo | Caso |
|---|---|
| `01_simples.pgn` | Partida curta com cabeçalho completo e resultado |
| `02_sem_event_varias.pgn` | Três partidas sem `[Event]` |
| `03_variantes_aninhadas.pgn` | Variantes em três níveis e duas alternativas para o mesmo lance |
| `04_numeracao_pretas.pgn` | `N...` das pretas depois de subvariante e de comentário (B6, B7) |
| `05_comentarios.pgn` | Comentário da partida, de lance e de início de variante |
| `06_nags.pgn` | NAGs com símbolo, $10/$13 e NAG desconhecido ($250) (B2) |
| `07_comandos_engine.pgn` | `[%clk]`, `[%eval]`, `[%csl]`, `[%cal]` e um comando desconhecido (B8) |
| `08_fen_setup.pgn` | Posição inicial por FEN com `SetUp "1"` |
| `09_fen_sem_setup.pgn` | FEN sem `SetUp` (B11, aberto) |
| `10_marcadores_diagrama.pgn` | `#diagram`, `[%diagram]` e `[#]` |
| `11_exercicio.pgn` | Marcador `#exercise` e mate |
| `12_invalida_e_valida.pgn` | Lance ilegal seguido de partida válida |
| `13_texto_antes.pgn` | Texto livre antes da primeira partida (B5, aberto) |
| `14_tags_extras.pgn` | Round, Elo, Opening, Annotator (B10, aberto) e empate |
| `15_cp1252.pgn` | Arquivo em Windows-1252 com acentos (C6) |
| `16_escape.pgn` | HTML e aspas em tags, resultado e comentário (B3) |
| `17_lance_nulo.pgn` | Lance nulo `--` |
| `18_resultado_sem_tag.pgn` | Resultado só no fim da notação |
| `19_opera_comentada.pgn` | Partida real (Morphy, Paris 1858) com variante, NAGs, `[%clk]` e diagrama |
| `20_sem_lances.pgn` | Partida só com cabeçalho e comentário |
| `21_longa_sintetica.pgn` | 160 meios-lances aleatórios legais (semente 1) |
