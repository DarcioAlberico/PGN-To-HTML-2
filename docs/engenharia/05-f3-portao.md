# F3: modelo de domínio e travessia única. Resultado e portão

Data: 2026-12-01. Ramo: `melhorias/f3`. Roadmap: [03-roadmap.md](03-roadmap.md), fase F3. Spec: [02-spec.md](02-spec.md), §5.

## Arquitetura entregue

```
texto PGN ──parse_book (pgn_parsing.py)──► Book ──GameRenderer (game_html.py)──► HTML por partida
             visitor do python-chess:          entradas: ParsedGame | InvalidGame
             SAN, comentários, marcadores      + stray_texts (texto fora de partida)
             e FEN interpretados uma vez
```

| Módulo | Papel |
|---|---|
| `domain.py` | Modelo imutável, sem python-chess: `GameHeaders`, `MoveItem`, `ParsedGame`, `InvalidGame`, `BookEntry`, `Book` |
| `pgn_parsing.py` | Marcadores de comentário e `parse_book`. Um visitor monta o modelo **durante** a leitura, com as regras de comentário do `GameBuilder` 1.11 |
| `game_html.py` | `GameRenderer` (HTML da partida), `variation_text` (regra única de numeração) e os auxiliares de apresentação |
| `nags.py` | Tabela de NAGs |
| `PGN_para_Livro_PERFEITO8.convert_pgn` | Adaptador com a mesma assinatura e o mesmo `ConversionResult`, dividido em funções pequenas. CC 26 → 7 |

O `GameHtmlBuilder` foi removido. A API pública (`converter.py`) exporta `GameRenderer` e `parse_book`.

### Desvios conscientes do spec

- **Módulos planos** em `PGN_To_HTML_2/` com import duplo (relativo/absoluto), e não um pacote `pgnbook/`. Esse é o padrão do projeto e funciona no PyInstaller.
- **`DiagramStyle` continua string.** Os estilos de fonte são descobertos em tempo de execução (`font:chessmerida.ttf`), então um `Enum` fixo não serve.

## Bugs e achados

- **B5, corrigido.** O texto livre fora de partida agora gera o aviso "Texto fora de partida ignorado: ...". O teste deixou de ser `expectedFailure`.
- **B14, corrigido.** Numa variante só com comentário (`1. e4 ({texto}) {mais} 1... e5`), o python-chess guarda o texto como `starting_comment` do lance seguinte, e o renderizador antigo o descartava.
- **Limitação conhecida, sem perda de texto.** Um comentário escrito depois de uma variante fechada (`1. e4 (1. d4) {c} 1... e5`) é anexado pelo python-chess ao lance anterior à variante, e aparece antes dela.

## Medições do portão

| Critério | Meta | Resultado |
|---|---|---|
| Invariantes 1–4 (`hypothesis`) | ≥ 500 exemplos | **Verdes com 500** (propriedades e equivalência do parser) |
| RNF-01: 300 partidas × 120 meios-lances | ≤ 1,5 s | **1,37–1,38 s** (era 12,27 s: **8,9× mais rápido**) |
| Mutação em `pgn_parsing.py` | ≥ 80% | **96%** (48/50) |
| Mutação em `domain.py` / `game_html.py` | ≥ 80% | **100%** / **100%** |
| CRAP ≥ 10 no parser, no modelo e no renderizador | 0 | **0** (`_mainline_fens` dividida) |
| CRAP ≥ 10 no núcleo inteiro | — | 9 (eram 12). Nenhum no caminho de conversão |
| Mutação, todos os módulos medidos | — | **90%** (367/408) |
| Testes | — | 147 passed, 1 skipped (desempenho), 2 xfailed (B10, B11) |
| ruff F/E9 | sem novos | 23 (eram 24) |

**Como cheguei a 1,38 s.** A primeira versão do parser levava 1,80 s. O perfil mostrou duas sobras:

1. Os regex de marcadores rodavam em todo lance, mesmo sem comentário. Corrigido com um atalho para lance sem comentário: 1,60 s.
2. `board.san()` empurra o lance, procura mate e desfaz, e o leitor empurra o mesmo lance de novo. Agora o SAN sem sufixo é calculado antes do lance, e `+`/`#` depois, no `visit_board` do próprio leitor. A regra é a de `Board._algebraic_and_push`. Se a API privada não existir, o código volta a `board.san()`, e há teste para esse caminho. Resultado: 1,38 s.

### Sobreviventes que ficam

| Onde | Mutantes | Por que ficam |
|---|---|---|
| `pgn_parsing` | `in_variation = False` → `True` no início | Equivalente: antes do primeiro lance, a outra condição já manda o comentário para a partida |
| `pgn_parsing` | `_san_suffix`: `variant_loss or variant_win` | Só muda em xadrez de variante (atômico, antixadrez), que o projeto não testa |
| módulo principal | 19 em `DocxBlockParser` | Ramos que o HTML não produz; **o F4 substitui o parser** |
| módulo principal | cursor 0/1 (3), `pre_index`, `_pop_tag`, `salvar_docx` | Equivalentes, já justificados em [04-f2-portao.md](04-f2-portao.md) |
| módulo principal | 1 em `fallback_parse_game` | Modo de compatibilidade, que só roda com PGN irreconhecível ou erro interno |

## Próximo passo

**F4: renderizadores e exportadores a partir do modelo.** O DOCX deixa de reinterpretar o HTML (`DocxBlockParser`, com CRAP 27 e 19 sobreviventes), o EPUB ganha títulos reais, e surgem a CLI e a saída sem data. O golden DOCX de F2 é a rede de segurança.
