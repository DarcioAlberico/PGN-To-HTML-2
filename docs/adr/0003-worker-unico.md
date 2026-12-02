# 0003. Uma tarefa por vez, numa única thread de fundo

**Status:** aceita (F5, 2026-12-01). Registro: [07-f5-portao.md](../engenharia/07-f5-portao.md).

## Contexto

A janela criava threads e filas próprias para processar, e exportava EPUB, DOCX e PDF na thread da interface. Com 10 mil partidas, a janela travava. Duas tarefas podiam escrever ao mesmo tempo no mesmo estado (resultado da conversão, pasta de diagramas).

## Decisão

`worker.BackgroundWorker`: uma única thread de fundo executa as tarefas em série. A janela só envia tarefas e recebe eventos (`status`, `done`, `error`); o cancelamento é cooperativo. Enquanto uma tarefa roda, os botões de ação ficam desabilitados, e uma segunda tarefa é recusada com aviso. O worker não conhece o Qt.

## Consequências

- Um só escritor: não há disputa pelo resultado nem pela pasta de sessão.
- A janela responde durante a conversão (maior bloqueio medido: 0,35 s, disputa pelo GIL).
- Não dá para exportar dois formatos ao mesmo tempo. Como a exportação reaproveita a conversão já feita, cada uma é rápida.
- O que precisa da thread principal do Qt (a impressão em PDF, [0004](0004-pdf-pelo-qt-webengine.md)) roda em outro processo.
