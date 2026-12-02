# Análise detalhada e 10 revisões: PGN → Livro de Xadrez

> **Escopo:** esta análise foi feita sobre uma cópia local antiga do programa, só com a interface Tk. O estado de cada achado neste repositório, e as métricas medidas com crapper, dryer e mutator, estão em [00-revalidacao-repositorio.md](00-revalidacao-repositorio.md). Os links para `ferramentas/` referem-se aos scripts da análise original, que não vieram para o repositório. Eles foram substituídos pelas ferramentas oficiais do ub-mode.

Data: 2026-12-01. Método: skill **ub-mode** (*make it work → make it right → follow practice*) junto com práticas de engenharia de software: revisão de código, segurança, testes, arquitetura e desempenho.

Documentos relacionados:
- [02-spec.md](02-spec.md): especificação do estado-alvo.
- [03-roadmap.md](03-roadmap.md): roadmap de implementação.

> **Nota sobre documentos anteriores.** `docs/superpowers/specs/2026-12-01-livro-html-pdf-design.md` diz "não implementada". O código atual já implementa quase tudo daquele plano: leitura iterativa com `read_game`, `game.errors`, variante depois do lance, `@media print`/`@page`, `<livro>_assets/` por livro e avisos em todos os fluxos. Este documento substitui aquela análise como retrato do estado atual.

---

## 1. Inventário

| Arquivo | Linhas | Papel | Situação |
|---|---|---|---|
| `PGN_To_HTML_2/PGN_para_Livro_PERFEITO8.py` | 1299 | App Tkinter, conversão PGN→HTML, exportações HTML/EPUB/DOCX | **Programa principal** |
| `PGN_To_HTML_2/chess_diagrams.py` | 465 | Diagramas SVG/PNG clássicos e texto ChessMerida | Usado pelo principal |
| `PGN_To_HTML_2/diagramas.py` | 614 | App Tkinter antigo com parser por regex | **Legado**: ninguém importa e tem 0% de cobertura |
| `ChessMeridaOCR/plugin.py` + `plugin.xml` | 1823 | Plugin do Sigil (EPUB): manda imagens de diagramas para a API ChessOCR e insere FEN/Merida | Componente separado; duplica código de `chess_diagrams`. *Correção (2026-12-01): não faz parte do projeto, serviu só de inspiração; ver a decisão 5 da spec* |
| `tests/test_conversion.py`, `tests/test_book.py` | 304 | 17 testes `unittest` | Todos passam |
| `teste.docx`, `_tmp_image1.png`, `PGN_To_HTML_2/.idea/` | — | Sobras de execução ou da IDE | Candidatos a limpeza |

**Ambiente medido:** Python 3.13.2, python-chess 1.11.2, EbookLib 0.19, python-docx 1.2.0, CairoSVG 2.7.1, Pillow 11.1. O diretório **não é um repositório Git** e não há `requirements.txt`, `pyproject.toml` nem README.

### Fluxo atual

```
Tk (App) ──Processar──► thread ► convert_pgn(texto, output_dir=pgn_dir) ► ConversionResult{blocks: [str HTML], diagram_assets, warnings}
        ├─Preview────► convert_pgn (thread da UI) ► write_html_bundle(tmp) ► navegador
        ├─Salvar HTML► convert_pgn (thread da UI, tmp) ► write_html_bundle(arq) → arq.html + arq_assets/
        ├─Salvar EPUB► convert_pgn (thread da UI, tmp) ► ebooklib
        └─Salvar DOCX► convert_pgn (thread da UI, pasta destino) ► DocxBlockParser(HTML→docx)
convert_pgn: while read_game(stream): game.errors? → <pre> com o texto original : GameHtmlBuilder.process_game → HTML
```

O formato intermediário é **HTML em string**. O DOCX lê esse HTML de volta com um `HTMLParser` para reconstruir a estrutura.

---

## 2. Linha de base medida

| Medida | Valor | Como foi obtido |
|---|---|---|
| Testes | 17 OK em 1,1 s | `python -m unittest discover -s tests -v` |
| Cobertura por linha | principal 66% · `chess_diagrams` 78% · `diagramas.py` 0% | `coverage run` |
| Funções com CRAP ≥ 10 | **11 de 59** | Ferramenta própria (o `crapper` do ub-mode não está instalado): CRAP = CC²·(1−cov)³ + CC |
| Lint (ruff F,B,C901,SIM,PL,S,UP) | 23 achados: 3 funções C901, 2 `try/except/pass`, 1 variável morta | `ruff check` |
| Duplicação (janelas de 6 linhas normalizadas) | 78 grupos, a maioria `chess_diagrams`↔`plugin.py` e PERFEITO8↔`diagramas.py` | Ferramenta própria (o `dryer` não está instalado) |
| Mutação (núcleo, 230 mutantes) | **34%** no total; **52%** só nos mutantes lógicos | Ferramenta própria (o `mutator` não está instalado); detalhes em §4, R8 |
| Desempenho | 300 partidas de ~120 lances: **12,2 s**, 89% do tempo em `GameNode.board()` | `cProfile` |
| Diagramas | 150 FEN: 4,3 s, cerca de 29 ms por diagrama (cairosvg) | Cronometrado |

**CRAP ≥ 8, do maior para o menor:**

| CRAP | CC | Cob. | Função |
|---|---|---|---|
| 82,6 | 9 | 3% | `App.check_queue` |
| 66,0 | 8 | 3% | `fallback_parse_game` (**código morto**) |
| 39,8 | 27 | 74% | `DocxBlockParser.handle_starttag` |
| 23,7 | 6 | 21% | `chess_diagrams.render_merida_diagram_png` |
| 19,8 | 18 | 82% | `GameHtmlBuilder.process_game` |
| 14,3 | 14 | 88% | `DocxBlockParser.handle_endtag` |
| 12,3 | 12 | 88% | `App.salvar_epub` |
| 11,4 | 3 | 2% | `App.__init__` |
| 11,1 | 11 | 91% | `render_merida_diagram_png_qt` |
| 11,0 | 11 | 95% | `DocxBlockParser.handle_data` |
| 11,0 | 11 | 96% | `GameHtmlBuilder.build_variation_string` |

---

## 3. Bugs reproduzidos

Cada item abaixo foi **executado** com um PGN mínimo. Os scripts estão em [ferramentas/](ferramentas/): `probe*.py` são os casos, e `crap.py`, `dry.py` e `mutator.py` são as ferramentas de medição.

| ID | Entrada | Observado | Esperado | Gravidade |
|---|---|---|---|---|
| B1 | `1. e4 {bom lance} (1. d4 d5) 1... e5` | `1. e4` / `(1. d4 d5)` / `bom lance` | O comentário de `e4` vem **antes** da variante | Alta (fidelidade) |
| B2 | `1. e4 $13 e5 $10` | `1. e4 e5`: os NAGs somem | `1. e4∞ e5=` | Alta (perda silenciosa) |
| B3 | `[Result "<b>X</b>"]` | O HTML é injetado no livro sem escape | Texto escapado | Alta (segurança/XSS) |
| B4 | EPUB, qualquer estilo | Os capítulos **não ligam** `style/style.css` porque o ebooklib descarta o `<head>` do conteúdo. No estilo Merida o diagrama sai como letras soltas (`!""""#$+…`) | CSS e fonte aplicados | Alta (EPUB Merida ilegível) |
| B5 | `lixo\n[Event "x"]\n\n1. e4 *` | Aparece a partida fantasma "(1) ? – ?". O texto inicial some **sem aviso** | Aviso com o texto preservado, sem partida vazia | Média |
| B6 | `(1. d4 d5 2. c4 (2. Nf3 Nf6) 2... e6)` | `… (2. Nf3 Nf6) e6`: falta `2...` depois da subvariante | `… (2. Nf3 Nf6) 2... e6` | Média |
| B7 | `(1. d4 {ideia} d5)` | `1. d4 ideia d5`: falta `1...` depois do comentário | `1. d4 {ideia} 1... d5` | Baixa |
| B8 | `{ [%clk 0:05:00] [%eval 0.3] bom }` | Os comandos aparecem crus no texto | Comandos removidos ou interpretados; só "bom" aparece | Média |
| B9 | Partida inválida com linha longa, tela de 375 px | O `<pre>` alarga o *layout viewport* para **1160 px** e a página inteira encolhe | `pre` quebra linha (`pre-wrap`) | Média |
| B10 | Tags `Round`, `WhiteElo`, `BlackElo`, `Annotator`, `Opening` | São descartadas | Aparecem no cabeçalho quando existem | Média (fidelidade) |
| B11 | `FEN` sem `SetUp "1"` | Nenhum diagrama inicial | Diagrama sempre que há FEN válido | Baixa |
| B12 | Cabeçalho sem dados | Mostra `? • ? • ????.??.??` | Omitir os campos desconhecidos | Baixa (apresentação) |

Problemas confirmados pela leitura do código, sem PGN de teste:

| ID | Local | Problema |
|---|---|---|
| C1 | `iniciar_processamento` → `convert_pgn(output_dir=self.pgn_dir)` | Grava `Diagrams/` na pasta do PGN. Com texto colado, grava no diretório corrente. É um efeito colateral invisível |
| C2 | `salvar_docx` → `convert_pgn(output_dir=pasta)` | Grava `Diagrams/` na pasta de destino do DOCX. É inconsistente com HTML e EPUB, que usam pasta temporária |
| C3 | `preview` → `tempfile.mkdtemp` | A pasta temporária nunca é apagada e acumula a cada preview |
| C4 | `iniciar_processamento` | O botão não é desabilitado. Dois cliques criam duas threads e dois `check_queue` na mesma fila |
| C5 | `preview`, `salvar_*` | `convert_pgn` roda **na thread da UI**, que congela em arquivos grandes. Cada exportação reconverte e ignora o resultado de "Processar" |
| C6 | `abrir` | Lê só UTF-8 estrito. PGNs em cp1252/Latin-1, comuns em exportações do ChessBase, falham ao abrir |
| C7 | `chess_diagrams.render_merida_diagram_png` l.389 | `except Exception: pass` engole a falha do Qt |
| C8 | `_escape_html` | Não escapa `"`, mas é usado em atributo (l.639) |
| C9 | `check_queue` | Mostra "N partidas convertidas" contando também as inválidas. Os avisos são cortados em 10 só aqui; nos outros fluxos aparecem todos |
| C10 | Rodapé | `datetime.now()` torna a saída não determinística: dois livros iguais geram arquivos diferentes |

---

## 4. As 10 revisões

Cada revisão olhou o programa por uma lente nova, partindo das conclusões da anterior, e terminou em **melhorias concretas** (M-xx). As melhorias foram para a spec e para o roadmap.

### R1: Correção funcional e fidelidade da notação
**Pergunta:** todo o conteúdo do PGN chega ao livro, na ordem certa?
**Achados:** B1, B2, B5, B6, B7, B8, B10 e B11. A raiz comum é que `process_game` e `build_variation_string` são **duas travessias diferentes** da mesma árvore, cada uma com regras próprias de numeração, comentários e variantes. Por isso a mainline numera certo depois de uma variante e a variante numera errado depois de uma subvariante.
**Melhorias:**
- **M01** Uma **única travessia recursiva** para a linha principal e as variantes, com a regra de numeração "lance preto ganha `N...` depois de comentário, variante ou início de linha".
- **M02** Ordem PGN: lance, NAG, comentário, variantes.
- **M03** Tabela NAG completa ($1–$255, padrão PGN). Um NAG desconhecido vira `$n` e nunca some.
- **M04** Separar os comandos `[%…]` do comentário. `clk`, `eval`, `csl` e `cal` são removidos do texto e guardados como metadados.
- **M05** Texto fora de partidas gera aviso e é preservado, sem criar partida vazia.

### R2: Segurança e fronteiras de entrada
**Pergunta:** que dados externos chegam ao HTML sem validação?
**Achados:** B3 (Result sem escape), C8 (aspas), C6 (codificação) e C7 (exceção engolida). No plugin, as imagens do usuário vão para a API `helpman.komtera.lt` sem consentimento explícito (plugin.py l.59 e l.749), e erros são engolidos em cerca de 19 pontos.
**Princípio ub-mode:** *validar onde o dado entra; dentro, confiar*. Hoje o escape é feito caso a caso, espalhado pela geração.
**Melhorias:**
- **M06** Todo texto do PGN passa por **um** ponto de escape (`html.escape(quote=True)`) no renderizador. O modelo de domínio guarda texto puro.
- **M07** Leitura de arquivo: tentar UTF-8; se falhar, cp1252 com **aviso explícito**. Nunca usar `errors="ignore"`.
- **M08** Trocar `except: pass` por aviso que chega ao usuário.
- **M09** Plugin: diálogo de consentimento antes do envio externo e não imprimir a resposta inteira.

### R3: Exportações (EPUB e DOCX)
**Pergunta:** cada formato entrega o mesmo conteúdo legível?
**Achados:**
- B4: o EPUB perde o CSS e por isso o Merida fica ilegível. O teste atual só verifica se `ChessMerida.ttf` *existe* no zip, então passaria mesmo com o livro ilegível.
- C2: o DOCX polui a pasta de destino.
- No DOCX, um `<pre>` de partida inválida perde as quebras de linha, porque `_clean_docx_text` colapsa os espaços.
- O EPUB usa títulos genéricos ("Partida 1") e só tem metadados mínimos.
**Melhorias:**
- **M10** EPUB: `chapter.add_link(href="style/style.css", rel="stylesheet")`. Testar que **cada capítulo referencia o CSS** e que o CSS declara o `@font-face`.
- **M11** Títulos de capítulo "Branco – Preto (Evento, Ano)". Autor e título vindos de opção da UI.
- **M12** DOCX: preservar as quebras de linha do texto original (um run por linha).
- **M13** Todas as exportações geram ativos em pasta temporária.

### R4: Arquitetura e forma dos dados
**Pergunta:** a estrutura torna estados ilegais impossíveis?
**Achados:**
- Um módulo de 1300 linhas mistura UI, domínio, renderização e três exportadores.
- O formato intermediário é **HTML em string**. O DOCX reinterpreta esse HTML com um `HTMLParser` de CC 27, o que liga o DOCX aos nomes de classes CSS.
- `diagram_style` é uma string livre com aliases, validada em vários lugares.
- `ConversionResult.blocks` mistura partidas válidas com avisos renderizados.
- `write_html_bundle` corrige caminhos com `str.replace` sobre o HTML.

**Princípio ub-mode:** *acertar a forma dos dados antes da lógica* e *redesenhar a partir dos primeiros princípios*. Se a exportação DOCX existisse desde o início, ninguém teria escolhido HTML como modelo intermediário.
**Melhorias:**
- **M14** Modelo de domínio imutável: `Book → [GameEntry]`, onde `GameEntry = ParsedGame | InvalidGame`. A estrutura `MoveText` descreve lances, comentários, NAGs, variantes e diagramas (ver spec §5).
- **M15** Renderizadores puros por formato (`render_html(book)`, `render_docx(book)`, `render_epub(book)`) consomem o modelo. O `DocxBlockParser` deixa de existir.
- **M16** `DiagramStyle` como `Enum`; a string só é convertida na fronteira (UI ou CLI).
- **M17** Ativos de diagrama referenciados por um ID lógico. Cada exportador decide o caminho, sem `replace` em texto.
- **M18** Pacote `pgnbook/` com `domain`, `parsing`, `render`, `export`, `diagrams`, `ui`.

### R5: Concorrência, efeitos colaterais e ciclo de vida da UI
**Pergunta:** quem escreve o quê, quando, e em que thread?
**Achados:** C1–C5 e C9. O resultado de "Processar" (`self.conversion_result`) nunca é reaproveitado, então cada botão reconverte com o estilo selecionado *naquele momento*. O estado tem duas cópias (`self.blocks` e `self.conversion_result`).
**Princípio ub-mode:** *se um escritor concorrente importa, não compartilhe estado; se compartilhar, um único escritor imposto pela estrutura*.
**Melhorias:**
- **M19** Um **único worker** com fila de comandos. Os botões ficam desabilitados enquanto ele roda, e todas as operações pesadas (converter, pré-visualizar, salvar) passam por ele.
- **M20** Converter uma vez e exportar muitas: o `Book` fica em cache, invalidado por alteração do texto ou do estilo.
- **M21** Converter não escreve em disco. Os diagramas ficam em memória (bytes) ou em pasta temporária gerenciada e apagada ao sair.
- **M22** Contagem correta: "N partidas, K com erro, W avisos". Mesma apresentação de avisos em todos os fluxos, com lista rolável.

### R6: Desempenho
**Pergunta:** o programa aguenta uma base real, com milhares de partidas?
**Achados:**
- `GameNode.board()` reconstrói o tabuleiro desde a raiz **a cada lance** (O(n²) por partida). Medido: 12,2 s para 300 partidas, com 89% do tempo nessa função. Para 10 mil partidas, seriam cerca de 7 minutos.
- Os diagramas custam cerca de 29 ms cada.
- Inserir o HTML inteiro no `ScrolledText` trava com textos grandes.
- `write_html_bundle` faz um `replace` por ativo em todos os blocos (O(A·B)).
**Melhorias:**
- **M23** A travessia mantém um `Board` e faz `push`/`pop` (O(n)). Meta: 300 partidas em menos de 1,5 s.
- **M24** Cache de diagramas por FEN normalizado: a mesma posição é gerada uma vez só.
- **M25** O painel direito mostra um resumo: contagem, avisos e as primeiras N linhas. O HTML completo vai para o navegador.
- **M26** Teste de desempenho com tempo limite (corpus sintético fixo, com seed).

### R7: Qualidade estrutural (CRAP, duplicação, código morto)
**Pergunta:** o que remover antes de acrescentar (*subtract before you add*)?
**Achados:**
- 11 funções com CRAP ≥ 10.
- **Código morto:** `fallback_parse_game` (65 linhas, CRAP 66), `_is_parse_failure`, `DOCX_IMPORT_ERROR` e as variáveis `pasta`.
- **App legado:** `diagramas.py`, 614 linhas, sem nenhum importador.
- **Duplicação real:** cabeçalho de partida (process_game e fallback), padrão "converter → escrever → avisar" repetido 4×, formatação de parágrafo DOCX 3×, e as tabelas Merida, a análise de FEN e a montagem do tabuleiro copiadas entre `chess_diagrams.py` e `plugin.py`.
**Melhorias:**
- **M27** Apagar o código morto e arquivar `diagramas.py` (fica no histórico do Git depois do `git init`).
- **M28** `run_export(kind, path)` único na UI, que reduz CC e duplicação.
- **M29** Biblioteca `merida_core` única (tabelas, FEN→texto, carregamento de glifos), usada pelo conversor e pelo plugin. O plugin roda dentro do Sigil, então a biblioteca vai *vendorizada* no build do plugin.
- **M30** Meta mensurável: nenhuma função com CRAP ≥ 10 fora da camada Tk, medida por ferramenta no CI.

### R8: Testes
**Pergunta:** os testes pegariam uma regressão real?
**Achados:**
- Cobertura de 66%.
- Testes que verificam **existência** e não comportamento (EPUB: a fonte existe; DOCX: o arquivo existe).
- `test_book.py` depende do diretório corrente (`sys.path.insert(0, os.path.abspath('PGN_To_HTML_2'))`).
- A saída fica poluída pelo log do python-chess.
- Não há corpus de PGNs reais nem *golden files*.
- Mutação (ferramenta própria, AST, 7 funções do núcleo): **ver resultado abaixo**.

**Resultado da mutação.** Foram 230 mutantes em `process_game`, `build_variation_string`, `convert_pgn`, `write_html_bundle`, `gerar_html_final`, `_escape_html` e `_generate_analysis_links`.
- **Escore total: 34%** (78 mortos).
- Sem contar os mutantes de literal de texto, o escore é **52%** (57 de 110).

Escore por função, só mutantes lógicos:

| Função | Mortos / total |
|---|---|
| `process_game` | 24/47 (51%) |
| `build_variation_string` | 11/19 |
| `convert_pgn` | 12/22 |
| `write_html_bundle` | 6/13 |
| `_escape_html` | 2/4 |
| `_generate_analysis_links` | 1/4 |

**Sobreviventes que provam lacunas graves.** Cada mutação abaixo deixou toda a suíte verde:
- Remover o `append` dos **comentários dos lances** da linha principal (l.443), ou desligar o `if next_node.comment` (l.435).
- Remover o **cabeçalho** da partida (l.347).
- Remover o **resultado** (l.459).
- Remover o **comentário inicial** da partida (l.388).
- Trocar as substituições de `_escape_html` por lixo, o que mostra que o escape não tem nenhum teste.
- Esvaziar os links de análise.
- Remover a mensagem de progresso e os avisos de `convert_pgn` (l.556, 557, 577, 578).

Pelo critério do ub-mode (*se o teste passaria com todas as funções retornando nada, jogue-o fora*), a suíte atual protege a **existência** da saída, não o seu **conteúdo**.

**Melhorias:**
- **M31** **Invariante de fidelidade como teste de propriedade.** Para todo PGN válido, a sequência de SAN extraída do HTML (texto, sem tags) contém todos os lances do PGN na ordem da travessia, e todo comentário aparece. Isso pega B1, B2 e B6 de uma vez.
- **M32** *Golden files* para um corpus de cerca de 20 PGNs (variantes aninhadas, FEN, NAGs, `[%clk]`, cp1252, inválidos), para fixar o comportamento antes do refactor de R4.
- **M33** Testes de exportação que **abrem** o resultado: capítulo EPUB com `<link>` de CSS, e DOCX com as quebras de linha e a ordem dos parágrafos.
- **M34** `pytest` com `conftest.py` (caminho estável), log do chess silenciado, `coverage` e mutação no CI com meta de 80% em `domain` e `render`.

### R9: Experiência de leitura e de uso
**Pergunta:** o livro é agradável de ler e o app é claro para o usuário?
**Achados:**
- As capturas em `docs/preview-validacao/` mostram a linha principal fragmentada. Cada comentário quebra o parágrafo, e `1. e4` fica sozinho numa linha. Comentários curtos poderiam ficar inline.
- Placeholders `?` e `????.??.??` aparecem (B12).
- Não há sumário nem índice de partidas.
- O diagrama não indica quem joga.
- O título é fixo: "Livro de Xadrez".
- As mensagens não têm acentos ("nao", "conversao").
- O rótulo "SALVAR HTML" está em caixa alta, diferente dos outros.
- B9: o `pre` estoura no celular.
**Melhorias:**
- **M35** Comentários com até cerca de 120 caracteres ficam inline (`<span class="cmt">`). Os mais longos viram parágrafo. O limite é configurável.
- **M36** O cabeçalho omite campos desconhecidos e formata datas parciais ("1927", "mar. 1927").
- **M37** Sumário com links (HTML), `nav` (EPUB) e títulos com estilo de cabeçalho (DOCX).
- **M38** Legenda do diagrama: "Brancas jogam" / "Pretas jogam". Opção de inverter quando são as pretas que jogam.
- **M39** Diálogo de opções do livro: título, autor e diagramas em lances intermediários, ativados por um comando explícito no comentário (`[%diag]`, sintaxe definida na spec). NAGs de "diagrama" de outras ferramentas só serão aceitos depois de verificar a convenção de cada uma. Hoje não há evidência suficiente para fixar números.
- **M40** CSS: `pre { white-space: pre-wrap; overflow-wrap: anywhere }`. Mensagens em pt-BR correto.

### R10: Prática de engenharia e operação
**Pergunta:** dá para evoluir isto com segurança?
**Achados:**
- **Não há Git.** A versão está no nome do arquivo (`PERFEITO8`).
- Não há dependências declaradas, README, configuração de lint nem CI.
- Há arquivos soltos (`teste.docx`, `_tmp_image1.png`, `.idea/`).
- A spec anterior está desatualizada.
- O caminho da fonte é procurado por caminhos relativos.
- Não há forma de distribuir o programa para usuários sem Python.
**Princípio ub-mode:** *faça primeiro o que ajuda todas as fases seguintes*. O Git e o pacote vêm antes de qualquer refactor, porque cada unidade precisa de commit pequeno e reversível.
**Melhorias:**
- **M41** `git init`, `.gitignore`, commit inicial do estado atual (linha de base) e um commit por unidade do roadmap.
- **M42** `pyproject.toml` com extras `[epub]`, `[docx]`, `[merida-png]`, `ruff` e `mypy` configurados, e entrada `pgnbook` (GUI) e `pgnbook-cli` (CLI sem Tk, útil para testes e lotes).
- **M43** CI local (`make check` ou script) rodando ruff, mypy, pytest, coverage, CRAP e mutação.
- **M44** README, glossário e registro de decisões (ADRs curtos).
- **M45** Distribuição: PyInstaller com a fonte embutida via `importlib.resources`.

### Meta-revisão (coerência das 10 revisões)
- **Conflitos resolvidos.** M01–M05 (correção) poderiam ser feitos no código atual ou depois do novo modelo (M14). A decisão: corrigir **primeiro** só o que é barato e isolado (B3, B4, B9, B2), protegido por testes. B1, B6 e B7 ficam para a nova travessia única, o que evita consertar duas vezes a travessia que será substituída (*Attack the Premise*: a premissa "duas travessias" é a causa comum).
- **Subtrair antes de somar.** M27 (código morto e `diagramas.py`) vem antes de M14.
- **Fixar antes de refatorar.** M32 (golden) vem antes de M15.
- **Fora do escopo:** reescrever a UI em outra biblioteca, gerar PDF direto e OCR dentro do conversor.

---

## 5. Registro de ações (ub-mode / Keep a Log)

| # | Ação | Motivo |
|---|---|---|
| 1 | Carreguei a skill ub-mode | Pedido do usuário; ela define os critérios (CRAP, duplicação, mutação, TDD) |
| 2 | Li PERFEITO8, `chess_diagrams` e os dois testes; li as spec e plano anteriores | Mapear o fluxo e descobrir que a spec anterior está desatualizada |
| 3 | Pedi a um subagente o resumo de `diagramas.py` e `plugin.py` | *Guard the context window*: são 2400 linhas secundárias |
| 4 | Rodei a suíte (17 OK) e listei as dependências | Linha de base |
| 5 | Criei probes com 14 + 4 casos de PGN | Reproduzir bugs antes de afirmar (*Fix Root Causes: reproduce*) |
| 6 | Criei `crap.py`, `dry.py` e `mutator.py` no scratchpad | O `crapper`, o `dryer` e o `mutator` não existem no ambiente (*Build the Lever*) |
| 7 | Rodei `cProfile` com 300 partidas sintéticas | Quantificar a suspeita de O(n²) |
| 8 | Medi o layout em 375 px no navegador embutido (servidor local) | Confirmar B9 de forma objetiva (largura do viewport) |
| 9 | Rodei `ruff` | Achar código morto e complexidade |
| 10 | Fiz 10 revisões e a meta-revisão; escrevi a spec e o roadmap | Pedido do usuário |

| 11 | Rodei a mutação: 230 mutantes, cerca de 12 min, em uma cópia isolada no scratchpad | Medir se os testes verificam conteúdo |
| 12 | Copiei os probes e as ferramentas para `docs/engenharia/ferramentas/` | Os números precisam ser reproduzíveis; o scratchpad é temporário |

**Nenhum arquivo do programa foi alterado.** Só foram criados arquivos em `docs/engenharia/`. Não houve commit, porque não existe repositório Git.
