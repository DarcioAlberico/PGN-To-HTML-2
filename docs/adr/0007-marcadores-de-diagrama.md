# 0007. Marcadores de diagrama e a sintaxe `[%diag]`

**Status:** aceita (2026-12-02; decisão 3 da [spec](../engenharia/02-spec.md#9-decisões-em-aberto-precisam-de-aprovação), respondida pelo usuário).

## Contexto

O autor pede um diagrama no meio da partida com `#diagram`, `[%diagram]` ou `[#]` no comentário do lance. O roadmap propôs `[%diag]` e `[%diag flip]`, no formato dos comandos que outros programas já gravam (`[%clk]`, `[%eval]`). Até esta decisão, `[%diag]` aparecia como texto no livro, sem diagrama: não era marcador nem estava na lista de comandos de programa.

Em F6 o usuário escolheu "só legenda": o tabuleiro é sempre visto do lado das brancas, e a legenda diz quem joga.

## Decisão

`[%diag]` é mais um sinônimo de `#diagram`. Argumentos (`[%diag flip]`, por exemplo) são aceitos e ignorados, porque o tabuleiro não é invertido. O marcador sai do texto, e o diagrama mostra a posição depois do lance. A regra fica em `pgn_parsing.DIAGRAM_COMMENT_PATTERN`.

## Consequências

- PGNs que usam `[%diag]` passam a ter diagramas, sem texto solto no comentário.
- Quem escreve `[%diag flip]` esperando o tabuleiro invertido recebe o tabuleiro do lado das brancas, com a legenda de quem joga. Se um dia a inversão for pedida, o argumento já chega ao parser.
