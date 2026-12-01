# Revalidação no repositório e execução de F0/F1

Data: 2026-12-01. Ramo: `melhorias/f0-f1`.

## Por que este documento existe

A análise ([01](01-analise-e-revisoes.md)), a spec ([02](02-spec.md)) e o roadmap ([03](03-roadmap.md)) foram feitos sobre uma cópia local antiga do programa (`PGN_para_Livro_PERFEITO8.py` com 1.300 linhas e só a interface Tk).

Este repositório é bem mais novo. Tem cerca de 7.900 linhas, com:
- interface Qt;
- Stockfish;
- PDF e temas;
- sumário;
- marcadores `#diagram`/`[%diagram]`/`[#]`;
- cache de diagramas;
- `archive/diagramas_legacy.py`;
- requirements.

Antes de executar F0/F1, os probes e os testes da cópia local foram rodados **contra este repositório**. O resultado está abaixo. Os IDs (Bxx, Cxx) remetem à análise.

## Estado de cada achado neste repositório

| ID | Achado | Antes (repo) | Agora |
|---|---|---|---|
| B1 | Ordem da variante | **Pior que na cópia local**: a variante saía *antes* do lance que substitui | Corrigido |
| — | Comentário inicial de variante (`( {idea} 1... c5)`) | Sumia | Corrigido |
| — | Partida com lance ilegal | Mostrava só os lances até o erro e perdia o resto | Corrigido: texto original preservado no HTML e no DOCX |
| B2 | NAG sem símbolo ($13, $10) | Sumia | Corrigido: símbolo ou `$n` |
| B3/C8 | `Result` sem escape; aspas em atributos | Presente | Corrigido |
| B4 | EPUB sem CSS (Merida ilegível) | Presente, e duplicado nas interfaces Qt e Tk | Corrigido em `write_epub_file`, único |
| B5 | Texto solto antes da partida | Descartado sem aviso (sem partida fantasma) | **Aberto** (F3) |
| B6/B7 | `N...` das pretas depois de subvariante ou comentário | Presente | Corrigido |
| B8 | `[%clk]`/`[%eval]` crus | Presente | Corrigido |
| B9 | Página larga no celular | Sem `lang`/viewport; `pre` sem quebra | Corrigido para todos os temas e CSS customizado |
| B10 | Tags Round/Elo/Annotator | Descartadas | **Aberto** (F6) |
| B11 | FEN sem `SetUp` | Sem diagrama | **Aberto** (F6) |
| B12 | Placeholders `?` | Já resolvido no repo (`_clean_header_value`) | — |
| C1 | Processar grava `Diagrams/` na pasta do PGN | Presente | **Aberto** (F5): o preview Qt depende desses caminhos |
| C2 | DOCX grava `Diagrams/` no destino | Presente nas duas interfaces | Corrigido |
| C3–C5 | Temporários de preview, concorrência e conversão na thread da UI | Presente | **Aberto** (F5) |
| C6 | Leitura do PGN | **Pior que na cópia local**: `errors="ignore"` apagava acentos | Corrigido: UTF-8, ou Windows-1252 com aviso |
| C7 | `except: pass` no Merida PNG | Presente | Corrigido |
| C9 | Avisos nas exportações | As exportações mostram "Sucesso" mesmo com avisos | **Aberto** (F5) |
| C10 | Rodapé com data e hora | Presente | **Aberto** (F4) |

O DOCX também descartava o texto de qualquer `<pre>` comum e todos os avisos (`_render_notice` sem classe). Isso foi corrigido junto com a preservação de partidas inválidas.

## Ajustes no roadmap

- **F0.** Git, requirements, `.gitignore` e o arquivamento do app legado já existiam. Os passos executados foram:
  - `pyproject.toml` (pytest, coverage, ruff);
  - `tests/conftest.py`;
  - `.metrics/`/`target/` no `.gitignore`;
  - `tools/ub_summary.py`;
  - README;
  - esta revalidação.
- **O código morto do roadmap não existe aqui.** `fallback_parse_game` e `_is_parse_failure` são usados (modo de compatibilidade), então não foram removidos.
- **F1 incluiu portes.** As correções que a cópia local tinha e o repositório não tinha (ordem de variantes, partida inválida preservada, lang/viewport) entraram em F1, porque são perda de dados.
- **Novo item para F5.** `salvar_*` das interfaces Qt e Tk ainda são cópias uma da outra (o dryer aponta 10 pares Qt↔Tk). A interface Tk (`LegacyTkApp`) é candidata a remoção, se não for mais usada.

## Ferramentas ub-mode no Windows

As ferramentas ficaram instaladas em `C:\Python-Chess2\ub-tools\`, num venv próprio, com wrappers em `bin/`. Foi preciso resolver três coisas:

1. **Console cp1252.** A ajuda do crapper tem `−` e falha ao imprimir. A solução é `PYTHONUTF8=1`.
2. **Symlinks.** Os workers do mutator criam symlinks, e o Windows sem Modo de Desenvolvedor recusa (`WinError 1314`). Foi aplicado um patch **local** em `mutator/src/mutator/workers.py`: quando o symlink falha por falta de privilégio, ele copia. A cópia é a alternativa segura, porque apagar o worker nunca alcança o projeto real (ao contrário de junction ou hardlink). Vale propor o patch ao autor.
3. **Interpretador dos testes.** O mutator roda os testes com o Python do próprio venv. É preciso `--test-command "<python do projeto> -m pytest -q -x"`.

O crapper só passou a medir cobertura depois do `pyproject.toml`. Antes ele rodava `unittest discover -s .`, que não acha testes em `tests/`, e todas as funções saíam com 0%.

## Métricas: antes e depois de F0/F1

Medido com crapper, dryer e mutator (versões de 2026-11-25/26, com os patches locais descritos acima), Python 3.13.2, Windows 10.

| Medida | `main` (antes) | `melhorias/f0-f1` |
|---|---|---|
| Testes | 38 | **68** |
| Funções com CRAP ≥ 10, total | 88 | **73** |
| Funções com CRAP ≥ 10, só núcleo (sem Qt/Tk) | 14 | **13** |
| `build_variation_string` | CRAP 166,6 (CC 13, 3% de cobertura) | **6,0** (CC 6, 100%) |
| `salvar_epub` (Qt / Tk) | 182 / 172 (CC 13) | 17 / 17 (CC 4; restam linhas de diálogo sem teste) |
| Pares duplicados (dryer ≥ 0,82) | 14 | 14 (subiu para 16 e voltou com `export_book`) |
| Mutação em `PGN_para_Livro_PERFEITO8.py` | 48% (78/162; 304 não cobertos) | **57%** (109/190; 277 não cobertos) |
| Mutantes sobreviventes em funções novas ou alteradas | — | **0** |
| Erros ruff F/E9 | 26 | 24 (nenhum novo) |

### O que falta para o portão de qualidade

- **Funções do núcleo ainda com CRAP ≥ 10:**
  - `convert_pgn` 38;
  - `DocxBlockParser.handle_starttag` 35;
  - `process_game` 21;
  - `fallback_parse_game` 51 (3% de cobertura);
  - e outras 9.

  Elas são o alvo de F2 (fixar comportamento) e F3/F4 (travessia única e renderizadores sem `DocxBlockParser`).
- **81 sobreviventes antigos** no módulo, quase todos em `DocxBlockParser`, `_render_move_analysis_badge`, `_extract_mainline_text_before_cursor` e no laço de `process_game`. Ver F2.0.
- **Os 14 pares do dryer são todos antigos**, quase todos Qt↔Tk (`LegacyTkApp`). Ver o novo item de F5.
