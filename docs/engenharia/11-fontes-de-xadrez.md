# Fontes de xadrez com licença conhecida: pesquisa

> **Status (2026-12-04):** troca feita, a pedido do usuário. Cuernavaca no lugar da Merida (padrão), Tepoztlan no da Leipzig, Jiutepec no da Adventurer. Detalhes em [Feito](#feito).

Data: 2026-12-04. Pendência de [10-pendencias.md](10-pendencias.md): as fontes de diagrama (`ChessMerida.ttf`, `ChessLeipzig.ttf`, `ChessAdventurer.ttf`) não têm termos de redistribuição confirmados, e isso bloqueia distribuir o executável (D6, unidade 6.5 do roadmap da interface).

## Resumo

- **As fontes atuais continuam sem licença escrita.** Merida, Leipzig e Adventurer são de Armando Hernández Marroquín, e as fontes que achamos dizem só "freeware". Freeware quer dizer uso gratuito, não permissão para redistribuir. O projeto lichess classifica a Leipzig como não livre ("freeware"), e a Merida como GPLv2+ sem citar de onde tirou essa licença.
- **Existe uma família com licença clara e o mesmo mapeamento:** as fontes de Sam Trenholme, no repositório [samboy/ChessGraphics](https://github.com/samboy/ChessGraphics) (Cuernavaca, Tepoztlan e Jiutepec). O `COPYING.md` dá **Unlicense ou BSD0, sem exigir atribuição**, com uso comercial e modificação permitidos.
- **As três funcionam no programa sem mudar nada no mapeamento.** Têm todos os caracteres que o programa usa (peças, casas e moldura), e o navegador as desenha certo.
- **A pesquisa achou um defeito nosso.** O desenho do diagrama em PNG (a reserva do DOCX, `render_merida_glyph`) estica cada glifo até a casa inteira. Os cantos da moldura saem enormes: na Merida, aparecem como uma moldura dupla torta; nas fontes novas, como quadrados pretos. A correção é escalar pelo em da fonte, e não por glifo (protótipo usado para a imagem abaixo).

## Candidatas

| Fonte | Autor | Licença (texto do arquivo) | De onde vêm as peças | Risco |
|---|---|---|---|---|
| **Chess Cuernavaca** | Sam Trenholme, 2022 | Unlicense ou BSD0 (`COPYING.md`); na fonte: "Piece shapes mostly based on public domain graphics at Wikimedia. Donated to the public domain 2022 by Sam Trenholme" | Peças do Wikimedia Commons em domínio público (lista no `Cuernavaca/README.md`); o cavalo vem da Tepoztlan | Baixo. O README diz que algumas peças derivam da fonte Skak, mas argumenta que a licença dela não se aplica (*Eltra Corp. v. Ringer*). Mesmo que se aplicasse, a Skak já é aceita no projeto (a `SkakNew.otf` é LPPL 1.2) |
| **Chess Tepoztlan** | Sam Trenholme, 2022 | Unlicense ou BSD0; na fonte: "Donated to the public domain 2022 by Sam Trenholme" | Desenho próprio, solto, a partir de obras do século XIX com direitos expirados | O menor |
| **Chess Jiutepec** | Sam Trenholme, 2022 | Unlicense ou BSD0; na fonte: "Piece shapes come from the public domain font Quivira" | Símbolos de xadrez da fonte Quivira, em domínio público | Baixo (a Quivira não foi conferida na fonte original) |

O `COPYING.md` avisa que os termos podem não valer onde a lei protege o desenho de fontes. Ele então indica a licença da Skak para os glifos derivados dela. Isso só importa para a Cuernavaca.

### Descartadas

| Fonte | Por quê |
|---|---|
| Chess Merida Unicode (Michaël Peeters, 2007) | Derivada da Merida, também "freeware", e com outro mapeamento (Unicode e área de uso privado) |
| Chess Alpha (Eric Bentzen) | "Free for personal non commercial use" (pela tabela do lichess) |
| Fontes Bartel (CTAN) | GPL, mas em METAFONT, sem TrueType |
| Peças SVG do lichess com MIT, Apache ou CC0 (staunton, chessnut, rhosgfx...) | São imagens, não fontes com o mapeamento Merida; virariam fonte só com trabalho de montagem |

## Teste técnico

Feito com o código do programa (`chess_diagrams.MERIDA_REQUIRED_FONT_CHARS`, `build_merida_diagram_text`):

| Fonte | Faltam caracteres? | Glifos | Métricas verticais |
|---|---|---|---|
| Merida (atual) | Não | 97 | em 2048, de 0 a 2049 |
| Cuernavaca | Não | 49 | em 1000, de −500 a 500 |
| Tepoztlan | Não | 49 | em 1000, de −500 a 500 |
| Jiutepec | Não | 49 | em 1000, de −500 a 500 |

No navegador, com o mesmo CSS do livro (`line-height: 1em`), as três ficam na casa certa e a moldura é uma linha fina. A Merida tem moldura dupla.

![Merida, Cuernavaca, Tepoztlan e Jiutepec na mesma posição](../imagens/fontes-de-xadrez.png)

*A mesma posição nas quatro fontes, desenhada pelo em da fonte (a correção proposta para o PNG).*

## O que a troca exigiria

1. Trocar os três arquivos em `PGN_To_HTML_2/Fonts/` e decidir o par de cada estilo. A Cuernavaca é a mais parecida com a Merida.
2. O programa já aceita as fontes novas: `_detect_font_encoding` as põe no ramo genérico "chess" (mapeamento Merida), e o estilo e o rótulo saem do nome do arquivo ("Fonte Cuernavaca"). O que depende do nome fixo `merida` precisa mudar: a fonte padrão (`MERIDA_FONT_FILENAME`), `--style merida` na linha de comando, as preferências gravadas e os testes. As preferências antigas precisam ser migradas para o estilo novo.
3. Corrigir `render_merida_glyph` para escalar pelo em da fonte (necessário para as fontes novas; corrige também a Merida).
4. Atualizar golden do HTML, EPUB e DOCX no estilo de fonte, o `THIRD_PARTY_NOTICES.md` (com o `COPYING.md` junto das fontes) e as capturas do README.
5. Com isso, a D6 fica resolvida para os diagramas. Os figurinos dos lances já usam a `SkakNew.otf` (LPPL 1.2).

## Feito

| Item | Como ficou |
|---|---|
| Arquivos | `ChessCuernavaca.ttf`, `ChessTepoztlan.ttf` e `ChessJiutepec.ttf` (commit `404a316` de samboy/ChessGraphics) e `ChessGraphics-COPYING.md` em `PGN_To_HTML_2/Fonts/`, no wheel e no executável. As três antigas saíram e estão no `.gitignore`: quem tiver uma pode usá-la localmente |
| Padrão | `DEFAULT_FONT_FILENAME = "ChessCuernavaca.ttf"`. Os estilos `fonte`, `font` e `merida` (o nome antigo) pedem a padrão |
| Migração | `REPLACED_FONT_FILENAMES`: `font:chessmerida.ttf` vira `font:chesscuernavaca.ttf`, Leipzig vira Tepoztlan, Adventurer vira Jiutepec, quando a antiga não está na pasta. Vale nas preferências (`apply_user_settings`), na linha de comando e na conversão. Se a antiga estiver na pasta, ela é usada |
| PNG | `render_merida_glyph` escala pelo em da fonte e põe o topo na ascendente (`hhea`). Testes novos: cada glifo dentro da própria casa, e canto e beira da moldura ocupam uma fração da casa (canto < 5%, beira < 15%). O teste antigo exigia mais de 20 pixels escuros em cada casa da moldura, e só passava por causa do defeito |
| Golden | HTML e DOCX no estilo de fonte mudam só no nome da fonte; os caracteres do diagrama são os mesmos |
| Verificação | 878 testes (suíte rápida), 27 lentos e do executável refeito (wheel, conversão do corpus pelo `.exe`, DLLs); PDF gerado com `--style merida` traz a `ChessCuernavaca` embutida e o diagrama certo. EPUBCheck 5.4.0 (2026-12-04, depois da troca e do espaço entre linhas zerado): zero erros e zero advertências no corpus em sete combinações, com as três fontes, e nos EPUB gerados pelo executável refeito com cada fonte |
| DOCX com a fonte embutida | `docx_fonts.py`: a fonte vai em `word/fonts/*.odttf`, ofuscada pela chave do `fontTable.xml` (ECMA-376 17.8.1), com `w:embedTrueTypeFonts`. Só fontes TrueType cujo `fsType` permite. Chave derivada do conteúdo da fonte: o DOCX continua reproduzível |
| Espaço entre linhas | As fontes de Sam Trenholme declaram `sTypoLineGap` 500 com `USE_TYPO_METRICS`; o Word fazia a linha de 1,5 em e separava as fileiras. Zerado nos três arquivos (registrado em THIRD_PARTY_NOTICES). A marca de parágrafo do diagrama também leva a fonte de xadrez |
| Prova no Word | Word 365, sem a ChessCuernavaca instalada: o tabuleiro aparece inteiro, com peças e moldura ([captura](../imagens/docx-fonte-embutida.jpg)). Sem a fonte embutida, as casas seriam sinais "+" |
| Pillow (reserva da reserva) | Margens do PNG de 69/18/69/69 px para 79/48/79/48 (mais simétrico); nada cortado |

## Portão (ub-mode), 2026-12-04

Medido depois dos PRs #58 a #61 (fontes, DOCX com a fonte embutida, executável menor, EPUBCheck).

| Critério | Resultado |
|---|---|
| CRAP ≥ 10 no código novo | **Nenhum.** Maiores: `normalize_diagram_style` 9,0; `docx_fonts.embed_font` 8,0; `load_merida_font_data` 6,0 |
| Duplicação (dryer) | **0 pares.** O único par (1,00) era `_fold` igual em `cover.py` e `games_filter.py`, anterior a este trabalho: virou `text_find.fold`, usado pelos dois |
| Mutação `docx_fonts.py` | 64% → **96%** (2 sobreviventes, os dois equivalentes: `rIdFont0` vale tanto quanto `rIdFont1`; e `xml_declaration`, que o `standalone` já garante, saiu do código) |
| Mutação `tools/build_exe.py` | 78% → **93%**. Sobreviventes equivalentes: `fast_load` (só desempenho), `[-1]` → `[1]` em entradas de primeiro nível (são o mesmo item) e a limpeza final defensiva |
| Mutação nas linhas novas de `chess_diagrams.py` | 3 sobreviventes → **0**. Um deles era real: sem a inversão do eixo y, cada glifo saía de cabeça para baixo dentro da própria casa, e a contagem de tinta por casa não via. Teste novo confere a posição da moldura. Outro: o cmap Mac, que só importa para fontes simbólicas como a Merida antiga, agora tem teste com uma cópia da fonte cujos outros cmaps apontam para um glifo vazio |
| Mutação nas linhas novas de `docx_export.py` | **100%** dos cobertos; o desenho de reserva (PNG com descrição) ganhou teste. Sobrevivente equivalente: `_png_index` (o `add_picture` lê o arquivo na hora) |
| Testes | 908 passando; os opcionais (executável, lentos, epubcheck) rodados nos PRs #59 a #61 |

## Fontes consultadas

- [samboy/ChessGraphics](https://github.com/samboy/ChessGraphics) (`COPYING.md`, `README.md`, `Cuernavaca/README.md`, `Jiutepec/README.md`, lidos em 2026-12-04)
- [samiam.org/schoolbook/fonts](https://samiam.org/schoolbook/fonts) e [samiam.org/blog/2022-04-17.html](https://samiam.org/blog/2022-04-17.html)
- [COPYING.md do lila (lichess)](https://github.com/lichess-org/lila/blob/master/COPYING.md)
- [Chess Merida Unicode](https://mip.noekeon.org/mwfentt/chess_merida_unicode.html)
- [chess-merida-font no npm](https://npmjs.com/package/chess-merida-font) (MPL 2.0 só para o pacote, não para a fonte)
- [Luc Devroye, fontes de Armando Hernández Marroquín](https://luc.devroye.org/fonts-27646.html)
