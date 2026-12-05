# 0007. Marcadores de diagrama e a sintaxe `[%diag]`

**Status:** aceita (2026-12-02; decisão 3 da [spec](../engenharia/02-spec.md#9-decisões-em-aberto-precisam-de-aprovação), respondida pelo usuário). **Revista em 2026-12-04:** o `flip` passou a inverter o tabuleiro, e o livro ganhou a opção "Lado do tabuleiro" (veja [Revisão](#revisão-2026-12-04)).

## Contexto

O autor pede um diagrama no meio da partida com `#diagram`, `[%diagram]` ou `[#]` no comentário do lance. O roadmap propôs `[%diag]` e `[%diag flip]`, no formato dos comandos que outros programas já gravam (`[%clk]`, `[%eval]`). Até esta decisão, `[%diag]` aparecia como texto no livro, sem diagrama: não era marcador nem estava na lista de comandos de programa.

Em F6 o usuário escolheu "só legenda": o tabuleiro é sempre visto do lado das brancas, e a legenda diz quem joga.

## Decisão

`[%diag]` é mais um sinônimo de `#diagram`. Argumentos (`[%diag flip]`, por exemplo) são aceitos e ignorados, porque o tabuleiro não é invertido. O marcador sai do texto, e o diagrama mostra a posição depois do lance. A regra fica em `pgn_parsing.DIAGRAM_COMMENT_PATTERN`.

## Consequências

- PGNs que usam `[%diag]` passam a ter diagramas, sem texto solto no comentário.
- Quem escreve `[%diag flip]` esperando o tabuleiro invertido recebe o tabuleiro do lado das brancas, com a legenda de quem joga. Se um dia a inversão for pedida, o argumento já chega ao parser.

## Revisão (2026-12-04)

O usuário pediu o tabuleiro invertido, com as duas formas: o marcador e uma opção do livro.

- `[%diag flip]` e `[%diagram flip]` invertem aquele diagrama (pretas embaixo). Outros argumentos continuam ignorados. A regra é `pgn_parsing.DIAGRAM_FLIP_PATTERN`; `#diagram flip` não conta, para não confundir com texto do comentário.
- Opção do livro **Lado do tabuleiro**: "Brancas embaixo" (padrão, o comportamento anterior) ou "Do lado de quem joga", que inverte quando as pretas jogam. Na linha de comando, `--flip`. Vale para o diagrama inicial, os marcados e os dos exercícios.
- O marcador vale sempre: com "Brancas embaixo", inverte só aquele diagrama; com "Do lado de quem joga", inverte também quando as brancas jogam.
- Regra única: `chess_diagrams.diagram_flipped(fen, lado, marcador)`.
- O texto alternativo termina com "Tabuleiro com as pretas embaixo.": a posição em texto lista as casas, e quem não vê o tabuleiro precisa saber a orientação.
- Cache dos diagramas em imagem: a chave do invertido ganha um sufixo; a do normal não muda, e os livros já gerados ficam iguais (golden sem diferença).
