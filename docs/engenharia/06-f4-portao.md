# F4: exportadores a partir do modelo, CLI e saída reproduzível. Resultado e portão

Data: 2026-12-01. Ramo: `melhorias/f4`. Roadmap: [03-roadmap.md](03-roadmap.md), fase F4.

## Arquitetura entregue

```
texto PGN ─parse_book─► Book ─GameRenderer─► elementos de página (page.py)
                                               ├─ to_html / section_html ─► HTML ─► bundle, EPUB, PDF
                                               └─ DocxWriter ────────────► DOCX
```

| Módulo | Papel |
|---|---|
| `page.py` | Elementos imutáveis: `Heading`, `Figure`, `AnalysisLinks`, `Notice`, `Comment`, `Moves`, `Variation`, `Result`, `Source`, `Exercise`. Também `to_html` e `section_html` |
| `game_html.py` | O `GameRenderer` decide a estrutura **uma vez**, em elementos |
| `docx_export.py` | `DocxWriter`: um método por tipo de elemento. Substitui o `DocxBlockParser`, que relia o HTML (CC 27, 19 sobreviventes, dependia de classes CSS) |
| `epub_export.py` | EPUB com identificador estável (`urn:sha1` do conteúdo) |
| `converter.py` | **Implementação** da conversão (antes só reexportava a interface): `convert_pgn`, `export_book`, leitura de PGN, sumário, filtros, FEN sob o cursor |
| `reproducible.py` | Congela as datas do zip (DOCX e EPUB) |
| `cli.py` | Linha de comando: `cli.py entrada.pgn -o livro.<html\|epub\|docx\|pdf>` |
| `PGN_para_Livro_PERFEITO8.py` | Só a interface (preview Qt e Tk legada): 2.871 → **1.786** linhas. Reexporta a API |

`ConversionResult.block_elements` carrega os elementos de cada bloco, em paralelo a `blocks`.

## Como a troca foi provada

1. **HTML.** O renderizador passou a emitir elementos, e o golden HTML (24 arquivos) ficou idêntico byte a byte.
2. **DOCX.** O DOCX novo foi comparado com o do `DocxBlockParser`, parágrafo a parágrafo (formatação e texto): corpus em clássico e Merida, com exercícios, e partidas aleatórias. Só depois o parser saiu.
3. **Correções em commit separado,** com o diff do golden revisado:
   - o título "Exercicio N" e o rótulo "Solucao:" voltaram ao DOCX (o parser descartava `<h2>` e `<summary>`);
   - os links de análise perderam o espaço duplo.

## Novidades para o usuário

- **CLI** com `--style`, `--title`, `--exercise-mode` e `--no-timestamp`. Os avisos vão para o stderr. Códigos de saída: 0 sem avisos, 2 com avisos, 1 em erro.
- **Saída reproduzível** (`timestamp=False` ou `--no-timestamp`): HTML, DOCX e EPUB idênticos byte a byte.
- **Identificador do EPUB.** Antes era um UUID novo a cada exportação, e o leitor de e-book tratava o mesmo livro como outro. Agora é derivado do conteúdo.
- **Título do livro** no `<title>` do HTML, que era fixo.

## Medições do portão

| Critério | Meta | Resultado |
|---|---|---|
| Formatos a partir do mesmo modelo | sim | HTML e DOCX dos mesmos elementos; EPUB e PDF a partir do HTML desses elementos |
| Invariante 5 (lances do DOCX = lances do HTML) | verde | **Verde** (propriedade em partidas aleatórias) |
| CRAP ≥ 10 em renderização e exportação | 0 | **0**. No núcleo inteiro, 9 → **4** (`analyze_game`, `validate_pgn` e duas funções de descoberta de fonte) |
| Duplicação ≥ 0,82 fora da interface | 0 | **0**. Restam 12 pares, todos Tk ↔ Qt (ver F5) |
| Mutação: `page`, `epub_export`, `cli`, `reproducible`, `html_export`, `game_html` | ≥ 80% | **100%** |
| Mutação: `docx_export` / `converter` / `pgn_parsing` / `chess_diagrams` | ≥ 80% | **96,7% / 93,3% / 95,9% / 85,4%** |
| Mutação, todos os módulos medidos | — | **91%** |
| Desempenho (300 × 120) | ≤ 1,5 s | **1,40 s** |
| Testes | — | 168 passed, 1 skipped, 2 xfailed (B10, B11) |

### Sobreviventes novos que ficam

| Onde | Mutante | Por que fica |
|---|---|---|
| `docx_export` | `_png_index = 0` → `1` | Só muda o nome de um PNG temporário |
| `converter` | cursor 0/1 (3) e `idx=1` no modo de compatibilidade | Equivalentes, já justificados em F2 e F3 |

## Pendências para F5

- **12 pares duplicados entre `LegacyTkApp` e a janela Qt.** Se a interface Tk não for mais usada, removê-la elimina todos de uma vez. **Decisão do usuário.**
- **Processar ainda grava `Diagrams/` na pasta do PGN (C1),** e as exportações dizem "Sucesso" mesmo com avisos (C9).
