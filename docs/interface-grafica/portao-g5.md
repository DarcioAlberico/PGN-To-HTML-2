# Interface Gráfica: portão do G5

Data: 2026-12-02. Ramos: `interface/g5-*`, um por unidade, cada um mesclado em `main` antes do próximo. Referências: [02-roadmap.md](02-roadmap.md) §G5, [01-spec.md](01-spec.md) §7 (UI-RF-20 a UI-RF-24), [portao-mvp.md](portao-mvp.md) (5.2, 5.4, 5.5 e 5.6, feitas no MVP).

*Princípio do grupo: mudar a marcação sem mudar as partidas.*

| Livro, tema Clássico, 1280 px | Tema Revista, 1280 px | Clássico, 375 px |
|---|---|---|
| ![clássico](imagens/portao-g5/livro-classic-1280.png) | ![revista](imagens/portao-g5/livro-magazine-1280.png) | ![celular](imagens/portao-g5/livro-classic-375.png) |

Capturas de `tools/ui_snapshot.py livro` (recortadas): folha de rosto, sumário como `nav`, partida com `h2`, diagrama com "Posição em texto".

## Unidades

| Unidade | Estado | PR | Resumo |
|---|---|---|---|
| 5.1 Invariante e página inteira | Feita | #28 | `tests/golden/<caso>.partidas.txt` (21 casos) guarda o texto de lances, comentários, NAGs e exercícios de cada partida; o `ATUALIZAR_GOLDEN` não o regenera. Golden de página inteira (`19_opera_comentada.pagina.html`) com título, autor, sumário e CSS. Visto falhando: um lance trocado à mão acusa nos 13 casos afetados |
| 5.2 Sumário e cabeçalho | Feita no MVP | #17 | — |
| 5.3 Folha de rosto e títulos | Feita | #29 | `header.book-title` (h1, subtítulo, autor, "N partidas", editora) no HTML, PDF (página própria, depois da capa), EPUB (primeira página de leitura) e DOCX (antes do sumário). Partida em `header.headers.game-header > h2.game-title`, exercício `h3`, sumário `nav[aria-labelledby] > h2`. EPUB em `pt-BR` com metadados de acessibilidade |
| 5.4 Tamanhos relativos e celular | Feita no MVP | #17 | — |
| 5.5 Foco e links | Feita no MVP | #17 | — |
| 5.6 Texto alternativo | Feita no MVP | #17 | — |
| 5.7 Posição em texto | Feita | #30 | Diagrama como `figure` com `figcaption` e `details.diagram-text` "Posição em texto" (peças por cor, na ordem rei, dama, torres, bispos, cavalos, peões). Escondido na impressão. No DOCX, a descrição da figura é o texto alternativo seguido da posição |
| 5.8 Variáveis `--book-*` | Feita | #31 | `:root` com as variáveis no CSS base; os 10 temas e os 2 estilos de comentário só redefinem variáveis; as 30 combinações saem do mesmo mecanismo. Avisos em `notice notice--warning\|error\|info` (contraste 5,2:1). `css_vars.py` resolve as variáveis para o EPUB e para a amostra de cor do combo de temas (G4 4.7) |
| 5.9 Tema "Noturno" | Feita (a pedido do usuário) | #34 | Tema `night` (Noturno): todo texto com contraste de 8,5:1 a 14,4:1; tabuleiro com as cores de sempre e borda clara de 1 px; impressão sempre clara (um `@media print` com as variáveis do CSS base, geradas dele). Opção "Adaptar ao modo escuro do leitor" nos outros temas: as cores do Noturno dentro de `@media screen and (prefers-color-scheme: dark)`; fora do EPUB, que recebe o CSS resolvido. Caixa no painel Livro ▸ Aparência, preferência `book_dark_adapt` |

Variáveis acrescentadas à lista da spec, necessárias para o visual sair idêntico: `--book-rule-width`, `--book-toc-rule`, `--book-comment-space`, `--book-comment-style`, `--book-comment-border-width` (e as mesmas de `variant`), `--book-gutter`, `--book-size` e `--book-leading`.

## Medições

| Critério do portão | Resultado |
|---|---|
| Invariante verde em todos os golden | Sim: `tests/test_g5_invariante.py` passa sem regenerar o texto das partidas depois de 5.3, 5.7 e 5.8, nos estilos clássico e Merida |
| Visual da partida igual (5.3) | Capturas pelo Chromium das partidas antes e depois, com as mesmas fontes, nos temas Clássico, Moderno e Revista: **0,0%** de pixels diferentes |
| Temas iguais com variáveis (5.8, limite 0,5%) | As **30** combinações tema × comentário impressas pelo Chromium antes e depois, num livro com comentários, variantes, exercício, aviso, diagrama, sumário e folha de rosto: **0,000%** de pixels diferentes e o mesmo número de páginas |
| Impressão sem "Posição em texto" (5.7) | PDF real sem o bloco e com a legenda |
| `epubcheck` sem erros novos | **Não medido**: o `epubcheck` não está instalado nesta máquina (há Java, mas não o `.jar`). O EPUB tem testes de idioma, metadados de acessibilidade, folha de rosto e CSS sem `var()` |
| Capturas do livro determinísticas | Sim: `test_ui_snapshot.test_book_captures_are_identical_byte_for_byte` |
| Suíte | **723 passed, 8 skipped** (depois da 5.8) |
| ruff | Nenhum aviso novo; seguem os 5 antigos (`converter.py`, `pgn_validation.py`, `ui_theme.py`, `test_f2_nucleo.py`, `test_parsing.py`) |

## Achados no caminho

- **Golden dependente da máquina.** O golden de página inteira (5.1) inclui o CSS, que cita a fonte dos figurinos; com a SemFig local (fora do repositório) o teste falhava só nessa máquina. O teste fixa a fonte do repositório (corrigido na 5.3).
- **Testes que liam texto literal do CSS** (`font-size: 112.5%`, `padding: 0;`, `background: transparent`) passaram a conferir o CSS resolvido, que é o que o navegador usa.
- **Prévia parcial:** o teste de caracterização que afirmava "documento grande pelas linhas" media isso por "menos de 45 mil caracteres"; o `:root` somou cerca de 2 KB. Ele passa a afirmar a premissa real (mais de 900 linhas); o limite por caracteres tem teste próprio.

## O que mudou para quem escreve CSS

- O CSS do livro tem as variáveis `--book-*` no `:root`. Um tema novo pode ser só um `:root { --book-bg: ...; --book-ink: ...; }`.
- CSS salvo pelo usuário antes do G5 continua com o mesmo visual: as regras de robustez (v5), que todo CSS recebe, neutralizam o `h2` da partida, dão estilo aos avisos em classe e escondem a posição em texto na impressão.

## epubcheck (2026-12-04)

EPUBCheck 5.4.0 (W3C), no corpus inteiro em cinco combinações: diagramas em imagem e em fonte Merida, só exercícios, Noturno com "Adaptar ao modo escuro do leitor" e com capa. Antes: 6 a 18 erros por EPUB, de três tipos:

| Erro | Causa | Correção |
|---|---|---|
| RSC-005 "details não permitido aqui" | A "Posição em texto" vinha depois da legenda dentro da `<figure>`; a legenda tem de ser o primeiro ou o último filho | O `<details>` passa a vir logo depois da `</figure>`. Uma regra de margem na robustez de layout (agora v6) mantém o espaço de antes (8 px depois da legenda, 35 px depois do bloco), medido no Chromium |
| RSC-005 "id inválido" | Ids do manifesto com "/" (`Diagrams/diagram_….png`) | `Diagrams_diagram_….png` |
| OPF-096 | A página da capa ficava fora da leitura (`linear="no"`) sem link para ela | A capa é a primeira página da leitura |

Depois: **nenhum erro e nenhuma advertência** nas cinco. Os golden de HTML mudaram só na posição do `</figure>` (conferido por programa), e o texto das partidas (invariante) não mudou. Teste: `tests/test_g5_epub_valido.py` (os rápidos conferem cada ponto sem o epubcheck; o lento roda o epubcheck quando `PGN_EPUBCHECK` aponta para o `epubcheck.jar`).
