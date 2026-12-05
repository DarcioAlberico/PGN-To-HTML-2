# CRAP abaixo de 10 em todo o projeto

Data: 2026-12-04. Ramo: `qualidade/crap-nucleo`. A meta do ub-mode é CRAP < 10; havia 14 funções em 10 ou mais (12 no núcleo, 2 na janela), todas anteriores a este trabalho.

## Resultado

| Medição | Antes | Depois |
|---|---|---|
| Funções com CRAP ≥ 10 | 14 | **0** |
| Duplicação (dryer) | 0 pares | 0 pares |
| Testes | 908 | **918** |
| Maior módulo de `ui/` (limite do G2: 600 linhas) | 599 (`ui/layout.py`) | 595 |

## O que mudou, função por função

| Função | CRAP antes | O que foi feito |
|---|---|---|
| `cover.wrap_words` | 23,8 | Código morto: nada a chamava desde que `wrap_measured` passou a medir com a fonte real (commit `bd81364`). Saiu |
| `cover.fit_text` | 11,9 | O corte com reticências virou `_truncated`, com testes (só a última linha é cortada; sobra ao menos uma letra) |
| `engine_analysis.analyze_game` | 15,0 | `_stop_if_cancelled`, `_white_score`, `_best_move_san` e `_quit` |
| `preview_html.format_for_editor` | 15,0 | `_tag_follows_tag` e `_inside_style_after` |
| `pgn_validation.validate_pgn` | 15,0 | `_read_quietly`, `_game_issues` (problemas de uma partida) e `_is_leading_text` |
| `epub_export.write_epub_file` | 12,0 | `_set_book_metadata` e `_add_chapters` |
| `cover_spread.render_spread_svg` | 12,0 | `_draw_back` (contracapa) e `_guide_lines` (corte e dobra) |
| `cover_spread.normalize_isbn` | 10,0 | `_isbn10_to_13` e `_checked_isbn13` |
| `ui_copy.problems` | 11,0 | `_word_problems` e `_form_problems` |
| `CoverEditorDialog.filtered_templates` | 11,0 | O filtro virou `cover.filter_templates`, puro e testado sem Qt |
| `CoverEditorDialog._restore_gallery` | 12,0 | `_saved_recent_ids` e `_set_saved_filters` |
| `CoverEditorDialog._build_form` | 12,0 | Uma caixa por método: `_build_texts_box`, `_build_image_box`, `_build_custom_box` |
| `PgnHighlighter._comment_ranges` | 16,8 (54% coberto) | A lógica virou `comment_ranges(texto, continua)`, pura, com testes de todos os casos (`;`, chave aberta entre linhas, `;` colado no `}`) |
| `LayoutMixin._build_book_panel` | 10,0 | Os quatro laços que enchiam combos viraram `fill_combo` (em `ui/widgets.py`, para `ui/layout.py` continuar abaixo de 600 linhas) |

## Como foi provado que nada mudou

- **Suíte inteira** depois de cada função (918 passando).
- **Golden** de HTML e DOCX sem mudança.
- **EPUB byte a byte** igual ao de `main` nos estilos clássico e de fonte, com o corpus inteiro. Primeira comparação deu diferente: a cópia de `main` (via `git archive`) não tinha a `SemFign.TTF` local. Com a mesma fonte, idênticos.
- **Capa completa (SVG) byte a byte** igual à de `main` em três variações (com e sem ISBN, sinopse longa, guias, contracapa na cor de destaque).
- **Mutação** nas funções puras novas:

| Função | Escore | Sobreviventes (equivalentes) |
|---|---|---|
| `comment_ranges` | 88% | `close + 1` → `close` (o `}` não é `{` nem `;`); `<` → `<=` no fim do texto e entre posições que nunca são iguais |
| `cover._truncated`, `cover.filter_templates` | 100% dos testados | — |
| `_isbn10_to_13`, `_checked_isbn13` | 100% | — |
| `_form_problems` | 100% | Dois sobreviventes (letra solta na caixa alta) eram falta de teste: "ABRIR e FECHAR" |
