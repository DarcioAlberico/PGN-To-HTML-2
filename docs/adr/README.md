# Registros de decisão de arquitetura (ADR)

Cada registro diz o contexto, a decisão e as consequências, inclusive as ruins. Uma decisão nova que troca outra ganha registro próprio e marca a antiga como substituída.

| Nº | Decisão | Fase | Status |
|---|---|---|---|
| [0001](0001-parser-em-passada-unica.md) | Parser em passada única, com visitor do python-chess | F3 | Aceita |
| [0002](0002-modelo-e-elementos-de-pagina.md) | Modelo imutável e elementos de página no lugar de HTML intermediário | F3–F4 | Aceita |
| [0003](0003-worker-unico.md) | Uma tarefa por vez, numa única thread de fundo | F5 | Aceita |
| [0004](0004-pdf-pelo-qt-webengine.md) | PDF pelo Qt WebEngine, em processo filho | F6 | Aceita |
| [0005](0005-png-pelo-qtsvg.md) | PNG do diagrama clássico pelo QtSvg, sem Cairo | F8 | Aceita |
| [0006](0006-executavel-com-dois-programas.md) | Executável PyInstaller com dois programas na mesma pasta | F8 | Aceita |
| [0007](0007-marcadores-de-diagrama.md) | `[%diag]` como sinônimo de `#diagram` | Pendências | Aceita |
| [0008](0008-projeto-e-servidor-mcp.md) | Projeto do livro em JSON e servidor MCP próprio para a IA | CLI | Aceita |
