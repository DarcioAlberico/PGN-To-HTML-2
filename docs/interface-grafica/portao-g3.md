# Interface Gráfica: portão do G3

Data: 2026-12-02. Ramo: `interface/g3`, sobre `main` com o G2 (#21). Referências: [02-roadmap.md](02-roadmap.md) §G3, [portao-g2.md](portao-g2.md).

*Princípio do grupo: mostrar o estado em vez de interromper.*

| Painel Problemas: o exemplo mais uma partida com lance ilegal, validada (Ctrl+4 leva até ele) |
|---|
| ![problemas](imagens/portao-g3/janela-problemas-1280x720.png) |

| Janela a 1280×720 | No notebook de referência, 1093×650 |
|---|---|
| ![1280](imagens/portao-g3/janela-1280x720-previa.png) | ![1093](imagens/portao-g3/janela-1093x650-previa.png) |

## Unidades

| Unidade | Estado | Resumo |
|---|---|---|
| 3.1 Linha de cada partida (núcleo) | Feita | `BookEntry.line`, `PgnValidationIssue.line` e `ConversionResult.game_lines`; `ui_messages.Problem` com gravidade, partida, linha e texto. Quando o erro cita um lance (`'Bh6'`), a linha é a do lance, não a do início da partida |
| 3.2 Painel Problemas | Feita | Dock fechável e fixo com tabela Gravidade/Local/Problema; Enter ou duplo clique leva ao PGN na linha; linhas sublinhadas em onda no editor; "lista desatualizada" ao editar; chip "⚠ N erros" na barra de status; Ctrl+4 e região do F6 |
| 3.3 Sucesso sem caixa | Feita no MVP | Barra de status com "Abrir pasta" |
| 3.4 Erros | Feita | `ui_messages.error_message`: o que aconteceu, por quê, o que fazer; detalhes técnicos em "Mostrar detalhes" (`show_error`); arquivo inexistente, sem permissão (ler/gravar), codificação, disco cheio, inesperado |
| 3.5 Estado vazio e exemplo | Feita | "Comece com um arquivo PGN" com Abrir PGN… e Abrir exemplo (a Partida da Ópera, em `exemplos/opera.pgn`, dentro do pacote). Arrastar e soltar, recentes e Salvar PGN já existiam |
| 3.6 Escolher partidas | Feita | `games_filter` (busca sem acentos, todas as palavras); `GamesDialog` com filtro único, contagem, Espaço marca, "Usar N partidas" desabilitado com 0 |
| 3.7 Exportação com progresso e cancelamento | Feita | `export_book(progress_callback, cancel_event)` levanta `ExportCancelled` sem gravar; o PDF roda o filho por `Popen` e o mata ao cancelar; o arquivo anterior fica intacto; botão "Cancelar exportação" |
| 3.8 Formato indisponível | Feita | DOCX/EPUB sempre habilitados; ao acionar, explica e mostra o `pip` só quando há Python com pip |
| 3.9 PDF do HTML editado | Fora (D7) | Exportações sempre do modelo; o aviso continua na mensagem |

## Caixas modais que restam (de propósito)

O portão pede T1–T5 sem caixa fora das confirmações de perda. Contagem em `ui/` e `cover_dialog.py`:

| Caixa | Por que fica |
|---|---|
| `ask` (perguntas) | Confirmações de perda: substituir HTML editado, descartar alterações, sair |
| `show_error` | Erro que impede a ação (arquivo não abre, não grava); a ação não aconteceu e o usuário precisa saber por quê |
| `explain_unavailable` (DOCX/EPUB) | Só quando a pessoa aciona um formato que a instalação não tem; explica como instalar |
| Atalhos de teclado (F1) | Pedido explícito da pessoa |
| Editor de capa: imagem inválida, exportar capa | Dentro do diálogo modal da capa; fora das tarefas T1–T5 |

Saíram para a barra de status: validação, avisos de geração e exportação, acentos consertados ao abrir, "nenhum PGN", "tarefa em andamento", "capa exige título e autor" (agora abre o editor da capa direto), limpar diagramas temporários. Um teste automático (`_sem_caixas_modais` no `conftest`) troca `QMessageBox.exec` em toda a suíte, e os testes do G3 verificam que validar, gerar com avisos e exportar não chamam caixa.

## Medições

| Critério | Resultado |
|---|---|
| Testes | **619 passed, 7 skipped**, código de saída 0; depois de trazer `main` com o PR #22 (figurinos), **631 passed, 7 skipped**, saída 0 |
| Mutação | `games_filter` + `ui_messages` + `qt_pdf`: **92,9%** antes do teste extra de `qt_pdf` (os sobreviventes eram o laço de espera do filho, agora coberto) |
| CRAP ≥ 10 | Nenhuma função do G3. `check_queue` (10) voltou abaixo do limite com a extração de `show_progress`; `validate_pgn` caiu de 16 para 15 com `_set_line`, mas continua acima (correção feita no portão do G4: com cobertura de 100%, o CRAP é a própria complexidade). O núcleo tem 15 funções acima de 10, todas de antes |
| Maior módulo de `ui/` ≤ 600 linhas | **598** (`ui/layout.py`), no limite: o próximo acréscimo ao layout deve sair para um módulo próprio |
| Desempenho | Abrir **0,93 s**; trocar o tema com 50 partidas **100 ms**; maior bloqueio com 300 partidas **239 ms** (igual ao G2) |

## Achado: a queda na saída dos testes, de novo

O `os._exit` do G2 não bastou: a suíte voltou a sair com 139 (violação de acesso) de vez em quando. Três passos:

1. `pytest_unconfigure` com `tryfirst=True`, para encerrar antes dos outros plugins desmontarem nada.
2. O `faulthandler` mostrou a queda *dentro* do `os._exit`: no Windows ele chama `ExitProcess`, que ainda roda o encerramento das DLLs do Qt. A troca foi por `TerminateProcess`, que não roda.
3. A primeira versão do `TerminateProcess` falhava em silêncio: o pseudo-handle do processo (-1) ia como inteiro de 32 bits. Declarar `restype`/`argtypes` com `wintypes.HANDLE` resolveu.

Resultado: o caso mínimo caiu 0 vezes em 30; a suíte inteira saiu com 0 em todas as execuções seguintes; uma falha de teste sai com 1; a cobertura continua sendo gravada (antes do término).

## Pendências

- Roteiro com leitor de tela do G2 (2.8), que precisa de uma pessoa com NVDA ou Narrador ([portao-g2.md](portao-g2.md#roteiro-com-leitor-de-tela-28-para-você)). Acrescentar ao roteiro: Ctrl+4 depois de validar um PGN com erro deve anunciar o problema; Enter nele deve levar à linha.
