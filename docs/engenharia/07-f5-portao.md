# F5: interface, worker único e ciclo de vida. Resultado e portão

Data: 2026-12-01. Ramo: `melhorias/f5`. Roadmap: [03-roadmap.md](03-roadmap.md), fase F5.

## Decisão do usuário

**A interface Tk legada (`LegacyTkApp`) foi removida.** Ela não era aberta por nada, porque o programa só inicia a janela Qt. Também respondia por todos os 12 pares duplicados que restavam.

Com ela saíram `HtmlPreviewRenderer` e `_ClickAwareWebEngineView`, que só a Tk usava. O código continua no histórico do Git.

`PGN_para_Livro_PERFEITO8.py` passou de 1.786 para **72 linhas**: virou o ponto de entrada mais a fachada que a janela Qt usa como `backend`.

## Entregas

| Item | O que mudou |
|---|---|
| 5.1 `worker.py` | `BackgroundWorker`: uma única thread de fundo executa as tarefas **em série** (um só escritor). Eventos `status`, `done` e `error`, cancelamento cooperativo, sem Qt |
| 5.2 Janela no worker (C4, C5) | Processar e Salvar EPUB/DOCX/PDF rodam no worker. Os botões de ação ficam desabilitados, e Cancelar habilitado, até o fim. Uma segunda tarefa durante outra é recusada com aviso |
| 5.3 Cache (M20) | Exportar com as mesmas entradas de Processar (texto, seleção, estilo, modo, engine) reaproveita a conversão. Com entradas diferentes, converte de novo |
| 5.4 Pasta de sessão (C1, C3, M21) | Diagramas da conversão e preview (sempre o mesmo `preview.html`) numa `TemporaryDirectory`, apagada ao sair (`aboutToQuit`) junto com a pasta de diagramas manuais. Nada vai para a pasta do PGN |
| 5.5 Mensagem única (C9, M22, RF-11) | `ui_messages.result_message`: "N partida(s), K com erro de PGN (texto original preservado), W aviso(s)", com a lista completa nos Detalhes da caixa. Com K ou W, o título é "Concluído com avisos", nunca "Sucesso". `ConversionResult.invalid_games` vem da conversão |
| 5.6 Painel resumido (M25) | **Não feito.** O repositório já tem preview parcial com carregamento sob demanda. O custo que sobra está medido abaixo |

Também saíram `processar_pgn_worker`, a fila e as threads próprias da janela, e o atributo `pgn_dir`, que só era atribuído.

## Medições do portão

| Critério | Meta | Resultado |
|---|---|---|
| A interface não congela com 10 mil partidas | sim | Ao **iniciar**, a UI fica presa 0,028 s. **Durante** os 33,5 s de conversão, a janela processou eventos 575 vezes, com maior bloqueio de 0,35 s (disputa pelo GIL). Ao **receber** o resultado, 1,2 s, uma vez, para pôr o HTML no editor e no preview |
| `check_queue` com CRAP < 10 | < 10 | **7** (era 110 no Qt, na linha de base de F2) |
| Nada gravado fora dos destinos escolhidos | sim | Testado na janela real: Processar não toca a pasta do PGN; DOCX e EPUB deixam só o arquivo; o preview não cria pasta temporária nova; ao fechar, as pastas da sessão somem |
| Mutação `worker` / `ui_messages` | ≥ 80% | **100% / 100%** |
| Duplicação (dryer) | — | **0 pares** no projeto todo (eram 12) |
| ruff F/E9 | — | **0** (eram 23, todos imports sem uso do código Tk) |
| CRAP ≥ 10 | — | 27 no total (eram 64); 4 no núcleo |
| Testes | — | 188 passed, 1 skipped, 2 xfailed, estável em execuções seguidas |

### Testes da janela

`tests/test_qt_app.py` usa a **janela real**, offscreen. Só os diálogos são substituídos. Uma única janela é compartilhada pela classe: o QtWebEngine (Chromium) aborta o processo quando muitas janelas com `QWebEngineView` são criadas e destruídas no mesmo processo. Isso foi visto na primeira versão dos testes.

## Pendências

- **1,2 s ao receber 10 mil partidas.** É o custo de pôr o HTML inteiro no editor. Um painel com resumo (M25) ou o carregamento incremental do editor resolveriam.
- **Textos da interface sem acento** em várias mensagens antigas ("Nao foi possivel..."). Fica para F6.
- **`convert_pgn(output_dir=".")` é o padrão da API.** Testes que não passam `output_dir` criam `Diagrams/` no diretório corrente (ignorado pelo Git). Trocar o padrão é uma decisão de API para F6.
