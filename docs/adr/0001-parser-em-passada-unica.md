# 0001. Parser em passada única, com visitor do python-chess

**Status:** aceita (F3, 2026-12-01). Registro da fase: [05-f3-portao.md](../engenharia/05-f3-portao.md).

## Contexto

A versão anterior lia a partida com o `GameBuilder` do python-chess e depois percorria a árvore. Para cada lance, `GameNode.board()` refazia a partida desde o início, o que custa O(n²). Com 300 partidas de 120 meios-lances, a conversão levava 12,3 s. Notação, comentários e variantes eram decididos em vários lugares.

## Decisão

`pgn_parsing.parse_book` usa um visitor próprio (`_BookVisitor`) que monta o modelo de domínio enquanto o PGN é lido. O SAN de cada lance vem do tabuleiro que o leitor já mantém. As regras de onde fica cada comentário são as do `GameBuilder`, e testes de propriedade comparam os dois em partidas aleatórias. A posição (FEN) só é calculada para os lances que pedem diagrama ou exercício.

## Consequências

- 8,9 vezes mais rápido (1,38 s no mesmo teste).
- O código depende de uma API privada do python-chess (`Board._algebraic_without_suffix`) para não calcular o SAN duas vezes. Se ela sumir, o parser volta a `board.san()`, e há teste para esse caminho.
- Comentário depois de uma variante fechada aparece antes dela: é a regra do `GameBuilder`, mantida de propósito.
