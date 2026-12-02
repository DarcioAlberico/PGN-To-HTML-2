# F2: fixar o comportamento, resultado e portão

Data: 2026-12-01. Ramo: `melhorias/f2`. Roadmap: [03-roadmap.md](03-roadmap.md), fase F2.

## O que foi feito

| Passo | Entrega |
|---|---|
| 2.0 | `tests/test_f2_conteudo.py` (14 testes) e `tests/test_f2_nucleo.py` (34 testes): testes de conteúdo para os mutantes que sobreviviam |
| 2.1 | `tests/corpus/`: 21 PGNs, README e `gerar_corpus.py` |
| 2.2 | `tests/test_golden.py`: HTML clássico, HTML Merida e dump DOCX de cada caso (`ATUALIZAR_GOLDEN=1` regenera). B5, B10 e B11 como `expectedFailure` |
| 2.3 | `tests/test_propriedades.py`: invariantes 1, 2 e 4 com `hypothesis`, partidas legais aleatórias e variantes em até 3 níveis |
| 2.4 | `tests/test_desempenho.py`: 300×120, semente 1, só com `PGN_TESTES_LENTOS=1`. Linha de base: **12,27 s** |

## Bugs encontrados pelos testes de F2

- **B13: PNG Merida em branco via Pillow.** As fontes de diagrama só têm glifos no cmap Apple Roman. O Pillow consultava o cmap padrão e desenhava caixas vazias. Sem PySide6/fontTools, o DOCX Merida recebia diagramas em branco, sem aviso. Correção: `encoding="armn"`.
- **CRLF duplicado.** `read_pgn_file` (de F1) mantinha `\r\n`, e o texto original de uma partida inválida aparecia no DOCX com linhas em branco a mais. Correção: normalizar na entrada. `.gitattributes` fixa LF no corpus e no golden.
- **Código morto.** `GameHtmlBuilder.diagram_counter` não tinha efeito, porque o nome do diagrama vem do hash do FEN. Foi removido.
- **Código redundante.** `quote=True` em `html.escape` e o teste de faixa de codepoint geravam mutantes equivalentes. Foram simplificados sem mudar o comportamento.

## Medições do portão

Medido com crapper, dryer e mutator. O mutator roda com `PGN_PROP_EXEMPLOS=40`.

| Critério | Meta | Resultado |
|---|---|---|
| Cobertura de `process_game` | ≥ 95% | **100%** (antes 94,9%) |
| Cobertura de `build_variation_string` | ≥ 95% | **100%** |
| Mutação em `PGN_para_Livro_PERFEITO8.py` | ≥ 80% | **87,7%** (164/187) |
| Mutação em `html_export.py` | ≥ 80% | **100%** (antes 70%) |
| Mutação em `pgn_validation.py` | ≥ 80% | **100%** (antes 52%) |
| Mutação em `chess_diagrams.py` | ≥ 80% | **85,6%** (89/104; antes 49%) |
| Mutação em `engine_analysis.py` | ≥ 80% | **100%** (antes 45%) |
| **Núcleo inteiro** | ≥ 80% | **89,2%** (315/353) |
| Testes | — | 126 passed, 1 skipped (desempenho), 3 xfailed (B5, B10, B11) |
| CRAP ≥ 10 no núcleo | — | 12 (eram 13) |
| Pares do dryer ≥ 0,82 | — | 14 (sem mudança: todos Qt↔Tk) |

### Sobreviventes restantes e justificativa

**`chess_diagrams.py` (15)**

| Mutantes | Por que ficam |
|---|---|
| `QColor(0, 0, 0)` → `(1, 0, 0)` (6) | Diferença de 1/255 num canal. Visualmente equivalente |
| `(row + col) % 2` → `(row - col) % 2` (1) | Mesma paridade. Matematicamente equivalente |
| `max(1, …)` → `max(0, …)` (2); `bbox[2] - bbox[0]` → `+` (1) | Largura e altura nunca chegam a 1, e `bbox[0]` é 0 para estas fontes. Equivalentes |
| `_read_font_names` / `_display_name_from_path` (5) | Lógica da tabela `name` da fonte. É equivalente para as três fontes reais; testar exigiria fontes sintéticas. Fica para F7 (núcleo Merida compartilhado com o plugin). *Atualização: F7 saiu do roadmap; a pendência foi para F8 (8.5).* |

**`PGN_para_Livro_PERFEITO8.py` (23)**

| Mutantes | Por que ficam |
|---|---|
| `DocxBlockParser` (17) | Ramos que o HTML atual não produz (`<br>`, `span.cmt` fora de parágrafo itálico, links com rótulo igual ao href) ou que são equivalentes no resultado. **O F4 substitui esse parser** por um renderizador a partir do modelo; o golden DOCX garante a equivalência |
| `cursor = 0` → `1`; `max(0, …)` / `or 0` (3) | O texto da linha principal sempre começa com "1.", nunca com um lance. Equivalentes |
| `pre_index = 0` → `1` (1) | Só muda o nome de um arquivo temporário |
| `_pop_tag` (1) | O limite do laço só importa para a tag mais externa, que nunca é procurada |
| `sys.executable or "python"` (1) | Mensagem de erro da interface, sem efeito testável |

## Ferramenta: correção no mutator

As primeiras medições de F2 deram 100% no módulo principal. **Era falso.** No Windows, o mutator grava o arquivo mutado com `write_text`, que transforma o CRLF original em `\r\r\n`. Isso quebra todo teste de texto exato, como o golden, e cada mutante parece morto.

A descoberta veio de um mutante que eu esperava equivalente (`cursor = 0 → 1`) aparecer como morto. O caminho foi reproduzi-lo à mão e, depois, gravar a saída do teste.

Correção local em `mutator/src/mutator/workers.py`: gravar bytes. Junto com os dois patches de F1 (symlink e `killpg`), vale propor ao autor.

## Próximo passo

F3: modelo de domínio e travessia única. Meta RNF-01: 300 partidas em ≤ 1,5 s, contra 12,27 s hoje. Os golden, as propriedades e o teste de desempenho de F2 são a rede de segurança.
