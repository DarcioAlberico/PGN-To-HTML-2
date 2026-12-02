# F6: apresentação e leitura. Resultado e portão

Data: 2026-12-01. Ramo: `melhorias/f6`. Roadmap: [03-roadmap.md](03-roadmap.md), fase F6.

## Decisões do usuário

| Pergunta | Decisão |
|---|---|
| Comentários curtos | **No parágrafo de lances, até 120 caracteres** (`INLINE_COMMENT_MAX`). Mais longos continuam em parágrafo próprio |
| `[%clk]` / `[%eval]` e outros comandos de programa | **Continuam ocultos** no livro (são dados para máquina) |
| Diagramas | **Só legenda**, "Brancas jogam" ou "Pretas jogam". O tabuleiro é sempre visto do lado das brancas, sem opção de inverter |

## Entregas

| Item | O que mudou |
|---|---|
| 6.1 Cabeçalho (B10, B12, RF-06) | Título com Elo, ECO, rodada, abertura e anotador. Valores desconhecidos (`?`, `-`, Elo `0`) ficam de fora. Datas PGN legíveis (`1999.03.??` vira `03/1999`). Partida sem jogadores é "Partida N", o mesmo nome do sumário e do capítulo do EPUB. DOCX com a mesma linha extra |
| 6.2 Comentários em linha (M35) | Comentário de até 120 caracteres fica no parágrafo de lances, em itálico (HTML e DOCX). Comentário sem marcador mantém a pontuação do anotador (`Alternativa:`, `-- ideia --`) |
| 6.3 Diagrama inicial e legenda (B11) | Partida com FEN ganha o diagrama inicial mesmo sem `[SetUp "1"]`. Todo diagrama tem a legenda de quem joga, dentro do bloco do diagrama, para não se separar dele na impressão. DOCX: legenda em itálico logo abaixo da figura |
| 6.4 `[%diag]` intermediário | **Não feito.** Depende da decisão em aberto 3 do roadmap; os marcadores `#diagram`, `[%diagram]` e `[#]` continuam valendo |
| 6.5 Sumário | Já existia (âncoras no HTML, `nav` e `ncx` no EPUB, "Sumário" no DOCX). Em F6 ganhou só o acento |
| 6.6 Opções do livro (M39) | **Parcial.** Campo "Título:" na janela, gravado nas preferências, vai para o `<title>` do HTML, o EPUB e o PDF. Autor, limite em linha e rodapé no diálogo ficam para depois |
| M40 Acentos | Textos do livro, dos avisos e da janela em português com acento ("não foi possível", "Exercício", "Solução", "Sumário"...) |
| 6.7 Validação visual | Abaixo. Achou e corrigiu quatro defeitos que os testes de HTML não viam |
| RNF-09 Acessibilidade | Texto alternativo do diagrama com FEN e quem joga; contraste AA em todos os temas. Abaixo |

## Validação visual (6.7)

**Motor:** Chromium 140.0.7339.225 do Qt WebEngine (PySide6 6.11.1), offscreen. É o mesmo motor que o programa passou a usar para gerar o PDF (achado 5). PDF lido com PyMuPDF 1.26.6.

**Amostra:** partidas 19 (ópera comentada), 03 (variantes aninhadas), 11 (exercício), 12 (inválida e válida), 14 (tags extras) e 21 (longa sintética) do corpus, com `--exercise-mode both`, nos estilos clássico e Merida, a 375 px, 1280 px e em PDF A4 (margens de 18 mm).

| Medida | Clássico | Merida |
|---|---|---|
| Largura rolável a 375 px (meta: ≤ 375) | 360 | **466 antes**, 360 depois |
| Largura rolável a 1280 px | 1265 | 1265 |
| Legendas / comentários em linha | 2 / 4 | 2 / 4 |
| Imagens carregadas, fontes | todas, `loaded` | `loaded` |
| PDF A4 | 6 páginas | 6 páginas |

**Achados e correções:**

1. **Merida alargava a página no celular.** O tabuleiro é um `<pre>` de 10 caracteres a 2,25em (414 px). Agora `.diagram--merida` é um container de largura e a fonte é `min(2.25em, 9cqi)`: 40,5 px no desktop e no PDF (sem mudança), 27 px no celular, 23 px dentro do exercício. Navegador sem container query ignora a linha e fica com 2,25em.
2. **Exercício partido entre páginas no PDF.** O título "Exercício 1" ficava no pé da página e o diagrama na seguinte. Regra `.exercise { break-inside: avoid }` no CSS que todo tema recebe.
3. **O PDF do programa não recebia essas regras.** `write_pdf_file` gravava o CSS sem `finalize_css`. Corrigido; o teste de impressão passou a usar o caminho real.
4. **Partida sem jogadores tinha o título "(3)".** Agora "Partida 3".
5. **Salvar PDF exigia o Playwright** (relatado pelo usuário: "Exportação PDF exige o pacote 'playwright'"). O único renderer era o Playwright, que pede outro pacote e o download de um Chromium. Novo `qt_pdf.py`: imprime com o Qt WebEngine que a janela já usa (A4, margens de 18 mm), num processo filho, porque a exportação roda na thread do worker e o QtWebEngine só vive na thread principal. `default_pdf_renderer` usa o Qt quando existe e o Playwright só como reserva. Conferido na janela real com o Playwright bloqueado: "Sucesso", só `livro.pdf` na pasta, cerca de 3 s.

Capturas das páginas do PDF em [`docs/preview-validacao/`](../preview-validacao/): `classic-pdf-p2.png` e `merida-pdf-p2.png` (diagrama, legenda, comentários em linha, botões), `classic-pdf-p4.png` e `merida-pdf-p4.png` (exercício inteiro na página). A captura da janela offscreen (`grab()`) sai em branco, sem GPU; por isso a tela foi validada por medição, não por imagem.

Os testes `PhoneWidthTests`, `PrintedBookTests` e `ContrastTests` repetem essas medições no Chromium e são pulados sem Qt WebEngine. Largura e contraste rodam em processo próprio (`tests/pagina_chromium.py`). O PDF sai pelo caminho real, `write_pdf_file` sem renderer e com o import do Playwright bloqueado.

## Acessibilidade (RNF-09)

- **Texto alternativo:** `alt="Diagrama, posição FEN <fen>. Pretas jogam"` no clássico; no Merida, `role="img"` e o mesmo `aria-label` (antes o `<pre>` tinha `aria-label` sem papel, que leitor de tela ignora).
- **Contraste AA:** medido no Chromium em cada elemento com texto, contra o fundo efetivo, nos **20 temas**. Antes, dois itens falhavam em todos: o botão Chess.com (branco sobre `#7fa650`, 2,81:1) e o rodapé (`#777`, 4,19 a 4,48:1). Agora `#4e7a2c` (5,07:1) e `#666` (5,37:1 no fundo mais escuro). Nenhum item abaixo de 4,5:1 (3:1 para texto grande).

## Medições do portão

| Critério | Meta | Resultado |
|---|---|---|
| Checklist visual aprovado pelo usuário | sim | **Aguardando o usuário** (abrir a janela e os livros gerados) |
| Acessibilidade RNF-09 | sim | alt com FEN e quem joga; 20 temas sem texto abaixo de AA |
| CRAP ≥ 10 no núcleo | — | **4**, as mesmas de F5 (27 no total). `_render_mainline` chegou a 10,0 com F6 e foi dividida (`_break_paragraph`). `qt_pdf.print_html_to_pdf` marcava 38 porque roda num processo filho; um teste a chama no próprio processo e ela ficou com 6,0 |
| Duplicação (dryer) | — | **0 pares** |
| Mutação nos módulos mudados | ≥ 80% | `game_html` **100%**, `page` **100%**, `docx_export` **100%**, `pdf_export` **100%**, `qt_pdf` **100%**, `pgn_parsing` **98%** (veja abaixo) |
| ruff F/E9 | — | **0** |
| Testes | — | **226 passed, 1 skipped**, também num checkout limpo (`git archive` do HEAD), cerca de 70 s |

### Mutação

O mutator mede só as funções mudadas. Primeira rodada: `game_html` 92,9% (3 sobreviventes), `pgn_parsing` 98%, `qt_pdf` 57,9% (8), `pdf_export` 91,7% (1). Os sobreviventes apontavam código a tirar, não testes a escrever:

- `game_html`: os 3 vinham de uma causa só, `needs_number or not buffer`. O `not buffer` era redundante e mascarava os valores de `needs_number`. Saiu, junto com `variation_text`, que não tinha chamador.
- `qt_pdf`: condições que protegiam o impossível (`or not isfile`, `stderr or stdout`, checagem prévia de arquivo) e valores padrão de `state.get`. Agora `wait()` devolve os argumentos do sinal, e as falhas de abertura e de impressão têm teste.
- `pdf_export`: o CSS do PDF era escrito à mão e de novo por `gerar_html_final`. Agora fica só o segundo. `exist_ok` e a comparação de caminhos numa pasta temporária sempre nova também saíram.
- `pgn_parsing`: o sobrevivente (`in_variation = False` em `begin_game`) é equivalente. Antes do primeiro lance, `visit_comment` já entra pelo ramo da raiz.

"Não cobertos" que sobram: linhas de continuação de chamadas em várias linhas (a cobertura só registra a primeira linha da instrução; os testes passam por elas) e o `print_background` do Playwright.

Os testes no Chromium (`PhoneWidth`, `PrintedBook`, `Contrast`) ficam fora do comando do mutator da suíte; `qt_pdf` foi medido com eles.

## Pendências

- **6.4 `[%diag]`** e a opção de inverter o tabuleiro: dependem da decisão em aberto 3.
- **6.6 diálogo completo** (autor, limite em linha, rodapé): só o título foi feito.
- **Botões Lichess/Chess.com no PDF.** São links clicáveis no PDF, mas no papel não servem. Esconder na impressão é uma decisão do usuário.
- **Moldura do Merida no PDF.** O `<pre>` tem fundo branco e margem larga em volta do tabuleiro; era assim antes de F6.
- **PDF em executável empacotado (F8).** `qt_pdf` chama `sys.executable qt_pdf.py`; num executável do PyInstaller, `sys.executable` é o próprio programa. A distribuição precisa de um ponto de entrada para a impressão.
- **Playwright agora é só reserva** e não foi testado aqui (não está instalado).
- **DOCX sem texto alternativo** nas figuras dos diagramas (o python-docx não expõe o `descr`); RNF-09 vale para HTML, EPUB e PDF.
- **Suíte mais lenta:** os testes no Chromium somam cerca de 35 s (a suíte foi de 44 s para cerca de 70 s). Ficam fora do comando do mutator.
- **Herdadas de F5:** 1,2 s para pôr 10 mil partidas no editor (M25); `convert_pgn(output_dir=".")` como padrão da API.
- **Limitação conhecida:** comentário depois de uma variante fechada aparece antes dela (regra do GameBuilder do python-chess).
