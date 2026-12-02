# Especificação: PGN → Livro de Xadrez (v2)

Data: 2026-12-01. Estado: **proposta para aprovação**. Origem: [01-analise-e-revisoes.md](01-analise-e-revisoes.md); os IDs `Bxx`, `Cxx` e `Mxx` remetem a ela. Execução: [03-roadmap.md](03-roadmap.md).

## 1. Objetivo

Transformar um arquivo ou texto PGN, com qualquer número de partidas, num **livro fiel ao PGN** e agradável de ler, nos formatos HTML (tela e impressão em PDF pelo navegador), EPUB e DOCX.

A prioridade é **fidelidade > clareza > aparência > velocidade**.

### Não-objetivos
- Gerar PDF diretamente; o PDF vem da impressão do HTML.
- Fazer OCR de diagramas. O plugin Sigil `ChessMeridaOCR`, visto na cópia local antiga, não faz parte do projeto: serviu só de inspiração.
- Avaliar lances com engine.
- Trocar o Tkinter por outro toolkit.
- Ter paginação idêntica entre navegadores.

## 2. Glossário (linguagem ubíqua)

| Termo | Definição |
|---|---|
| **Livro** (`Book`) | Conjunto ordenado de entradas, com metadados (título, autor, estilo de diagrama) |
| **Entrada** (`GameEntry`) | Uma partida lida com sucesso (`ParsedGame`) ou um trecho que não pôde ser lido (`InvalidGame`) |
| **Cabeçalho** (`GameHeader`) | Tags PGN conhecidas (Seven Tag Roster + Round, Elo, ECO, Opening, Annotator, FEN). Campos desconhecidos (`?`) são `None` |
| **Linha** (`Line`) | Sequência de `MoveItem` iniciada numa posição. A linha principal e as variantes são todas `Line` |
| **Lance** (`MoveItem`) | SAN, número do lance, cor, NAGs, comentário antes, comentário depois, comandos, variantes que **substituem** este lance e diagrama opcional |
| **Variante** | `Line` alternativa a um lance, anexada ao lance que ela substitui |
| **NAG** | *Numeric Annotation Glyph* (`$n`). Tem símbolo conhecido ou é mostrado como `$n` |
| **Comando** | Trecho `[%nome args]` dentro de um comentário (`clk`, `eval`, `csl`, `cal`, `diag`) |
| **Diagrama** | Posição (FEN) desenhada num estilo (`DiagramStyle.CLASSIC` ou `DiagramStyle.MERIDA`), com orientação e legenda de quem joga |
| **Aviso** (`Warning`) | Mensagem para o usuário com a origem (índice da partida e, quando houver, linha do PGN) e a gravidade (`info`, `aviso`, `erro`) |
| **Exportação** | Produção de um arquivo (HTML+ativos, EPUB, DOCX) a partir de um `Book` já convertido |

## 3. Requisitos funcionais

A notação é Dado / Quando / Então. Cada critério vira pelo menos um teste automatizado de comportamento.

### RF-01: Leitura completa
- Cada partida do texto vira **uma** entrada, na ordem, com ou sem `[Event]`.
- Um texto que não é partida (lixo antes, entre ou depois das partidas) gera **aviso** com o trecho preservado. **Não cria** partida vazia (B5).
- Uma partida com erro (`game.errors`) vira `InvalidGame` com o texto original intacto e aviso com índice e mensagem. As partidas seguintes continuam sendo lidas.
- *Aceite:* `lixo\n[Event "x"]\n\n1. e4 *` resulta em 1 `ParsedGame` e 1 aviso contendo "lixo".

### RF-02: Codificação
- A leitura tenta UTF-8 (com BOM). Se falhar, usa cp1252 e gera o aviso "arquivo lido como Windows-1252".
- Nenhum caractere é descartado em silêncio (C6).

### RF-03: Ordem e numeração da notação
- A ordem de saída é a ordem PGN: `comentário-antes`, `lance`, `NAGs`, `comentário-depois`, `variantes`.
- Um lance das pretas recebe `N...` quando abre uma linha ou vem depois de um comentário ou de uma variante. Isso vale para a linha principal e para as variantes em qualquer nível.
- *Aceite (B1):* `1. e4 {bom} (1. d4 d5) 1... e5` resulta no texto `1. e4 bom (1. d4 d5) 1... e5`.
- *Aceite (B6):* `(1. d4 d5 2. c4 (2. Nf3 Nf6) 2... e6)` contém `(2. Nf3 Nf6) 2... e6`.
- *Aceite (B7):* `(1. d4 {ideia} d5)` contém `ideia 1... d5`.

### RF-04: NAGs
- Tabela completa de $1 a $139 do padrão PGN, mais as extensões comuns, num único módulo.
- Um NAG sem símbolo é mostrado como `$n`; **nenhum NAG some** (B2).
- *Aceite:* `1. e4 $13 e5 $10` resulta em `1. e4∞ e5=`.

### RF-05: Comentários e comandos
- Os comandos `[%clk]`, `[%emt]`, `[%eval]`, `[%csl]` e `[%cal]` são removidos do texto visível. `[%clk]` e `[%eval]` podem ser mostrados de forma discreta, se a opção estiver ativa (padrão: oculto).
- `[%diag]` gera um diagrama da posição **depois** do lance. `[%diag flip]` gera o diagrama visto pelas pretas.
- Um comando desconhecido fica no texto, intacto.
- Um comentário com até `inline_comment_max` caracteres (padrão 120) fica inline na linha. Os mais longos viram parágrafo próprio.

### RF-06: Cabeçalho da partida
- O cabeçalho mostra Branco–Preto, Elo, Evento, Local, Rodada, Data, ECO/Abertura, Anotador e Resultado. **Omite** os campos ausentes ou `?` (B10, B12).
- Datas parciais são formatadas: `1927.??.??` vira "1927".
- O resultado aparece ao fim da partida. Se não houver tag `Result`, usa o terminador da notação.

### RF-07: Diagramas
- Há diagrama inicial sempre que existe `FEN` válido, com ou sem `SetUp` (B11).
- Há legenda "Brancas jogam" / "Pretas jogam".
- Os estilos são `CLASSIC` (SVG, com PNG para o DOCX) e `MERIDA` (texto na fonte ChessMerida).
- Diagramas com o mesmo FEN e a mesma orientação são gerados **uma vez** por livro.
- Os links Lichess e Chess.com aparecem só na tela. Na impressão ficam ocultos.

### RF-08: Saída HTML
- O documento é válido, com `lang="pt-BR"`, viewport, título igual ao título do livro e sumário com âncoras para cada partida.
- Os ativos ficam em `<nome>_assets/` (CSS, diagramas, fonte), com caminhos relativos. O HTML abre offline.
- Salvar de novo o mesmo livro substitui seus ativos e remove diagramas órfãos daquela pasta, e **só** daquela pasta.
- Layout responsivo sem rolagem horizontal a 360 px, inclusive com `<pre>` longo (B9).
- Impressão: A4 com margem de 18 mm, fundo branco, sem botões, sem quebra dentro de diagrama nem logo depois de um título.
- O rodapé com data/hora é **opcional**. Com a opção desligada, a saída é byte a byte determinística (C10).

### RF-09: Saída EPUB
- Cada partida é um capítulo, com título "Branco – Preto (Evento, Ano)".
- **Cada capítulo liga `style/style.css`** (B4).
- No estilo Merida, a fonte vai embutida e o `@font-face` aponta para ela.
- Metadados: título, autor, idioma `pt-BR` e identificador estável (hash do conteúdo).

### RF-10: Saída DOCX
- Ordem e conteúdo iguais aos do HTML: cabeçalho, lances, comentários em itálico, variantes recuadas e resultado.
- Diagrama clássico como imagem PNG. Diagrama Merida como texto na fonte Chess Merida, com PNG como alternativa.
- O texto de uma partida inválida mantém as quebras de linha.
- **Não grava nada** fora do arquivo de destino (C2).

### RF-11: Avisos
- Todos os fluxos (Processar, Preview, HTML, EPUB, DOCX) mostram os avisos do mesmo jeito: contagem e lista rolável com todos os itens.
- Toda falha (diagrama, fonte, codificação, I/O) gera aviso ou erro visível. Não existe `except: pass`.
- A mensagem de sucesso informa "N partidas, K inválidas, W avisos". Não anuncia "sucesso" quando K > 0.

### RF-12: Interface
- Um único worker em segundo plano. Os botões ficam desabilitados enquanto ele trabalha e há botão "Cancelar" (C4, C5).
- **Converter uma vez, exportar várias.** O `Book` fica em cache e é invalidado por mudança no texto, no estilo ou nas opções. As exportações reutilizam esse `Book`.
- Converter não escreve em pastas do usuário (C1). As pastas temporárias são apagadas ao sair (C3).
- O painel direito mostra um resumo e o HTML parcial. O livro completo é aberto no navegador.
- Opções do livro: título, autor, estilo de diagrama, limite de comentário inline e rodapé com data.
- Textos em pt-BR com acentuação correta.

### RF-13: CLI
- `pgnbook-cli entrada.pgn -o livro.html|.epub|.docx [--style classic|merida] [--title …] [--no-timestamp]`.
- Código de saída `0` quando não há avisos, `2` quando há avisos e `1` em erro fatal.

## 4. Requisitos não funcionais

| ID | Requisito | Meta e medição |
|---|---|---|
| RNF-01 | Desempenho de conversão | 300 partidas × 120 lances, sem diagramas, em **≤ 1,5 s** (hoje: 12,2 s). Teste com corpus fixo (seed 1) |
| RNF-02 | Escala | 10 000 partidas sem estourar a memória (< 1 GB) e com progresso a cada partida |
| RNF-03 | Segurança | Todo texto vindo do PGN passa por um único escape (`html.escape(quote=True)`). Teste com `<script>` em **todas** as tags e comentários |
| RNF-04 | Offline | Nenhum recurso de rede é necessário para ler ou imprimir. Os links de análise são só navegação opcional |
| RNF-05 | Determinismo | Com `--no-timestamp`, a mesma entrada gera a mesma saída (hash igual) |
| RNF-06 | Portabilidade | Windows, Linux e macOS. A fonte é carregada via `importlib.resources`, sem caminhos relativos ao diretório corrente |
| RNF-07 | Qualidade do código | Nenhuma função com CRAP ≥ 10 fora de `ui/`. Duplicação ≥ 0,8 eliminada. Mutação ≥ 80% em `domain/`, `parsing/` e `render/`. Medido por ferramenta no CI |
| RNF-08 | Tipagem | `mypy --strict` em `domain/`, `parsing/` e `render/` |
| RNF-09 | Acessibilidade | Diagrama com `alt` contendo FEN e quem joga. Contraste AA no CSS de tela |

## 5. Arquitetura-alvo

```
pgnbook/
  domain.py        # dataclasses imutáveis: Book, GameEntry, ParsedGame, InvalidGame, GameHeader, Line, MoveItem, Diagram, Warning, DiagramStyle(Enum)
  nags.py          # tabela NAG única
  parsing.py       # FRONTEIRA: bytes/str → Book (python-chess, codificação, game.errors, comandos [%…]); única travessia com Board push/pop
  diagrams/        # merida_core.py (tabelas, FEN→texto), classic.py (SVG/PNG), cache por FEN
  render/
    html.py        # Book → HTML (puro; recebe resolvedor de caminhos de ativo)
    css.py         # CSS de tela e impressão + Merida
    docx.py        # Book → python-docx Document (sem HTMLParser)
    epub.py        # Book → EpubBook
  export.py        # escreve arquivos: bundle HTML com <nome>_assets, EPUB, DOCX; gerencia temporários
  ui/app.py        # Tkinter: estado, worker único, diálogos (sem lógica de domínio)
  cli.py
```

**Regras de dependência:** `domain` não importa nada. `parsing` depende de `domain`. `render` depende de `domain` e `diagrams`. `export` depende de `render`. `ui` e `cli` dependem de `export` e `parsing`. A camada `render` é pura: entra um `Book`, sai uma string, bytes ou um objeto. O I/O fica só em `export` e `ui`.

### Modelo de dados (esboço)

```python
class DiagramStyle(Enum): CLASSIC = "classic"; MERIDA = "merida"

@dataclass(frozen=True)
class Diagram:            fen: str; flipped: bool = False

@dataclass(frozen=True)
class MoveItem:
    san: str; move_number: int; white: bool
    nags: tuple[int, ...] = ()
    comment_before: str | None = None
    comment_after: str | None = None
    commands: tuple[tuple[str, str], ...] = ()
    variations: tuple["Line", ...] = ()      # alternativas a ESTE lance
    diagram_after: Diagram | None = None

@dataclass(frozen=True)
class Line:               start_comment: str | None; moves: tuple[MoveItem, ...]

@dataclass(frozen=True)
class GameHeader:         white: str | None; black: str | None; ... ; fen: str | None; result: str | None

@dataclass(frozen=True)
class ParsedGame:         index: int; header: GameHeader; intro: str | None; initial_diagram: Diagram | None; line: Line; result: str

@dataclass(frozen=True)
class InvalidGame:        index: int; source: str; reason: str

GameEntry = ParsedGame | InvalidGame

@dataclass(frozen=True)
class Book:               title: str; author: str | None; style: DiagramStyle; entries: tuple[GameEntry, ...]; warnings: tuple[Warning, ...]
```

A regra de numeração (`N...`) é uma **função de renderização**: `needs_black_number(prev_token)`. Ela não fica gravada no modelo, para manter um único lugar de decisão.

## 6. Invariantes (verificadas por testes de propriedade)

1. **Fidelidade de lances.** Para todo PGN válido, a lista de SAN extraída do HTML renderizado é igual à lista de SAN da travessia pré-ordem do `chess.pgn.Game`, sem duplicar nem omitir.
2. **Fidelidade de comentários.** Todo comentário, sem os comandos, aparece no HTML, escapado e na ordem.
3. **Sem perda silenciosa.** `len(entries) + avisos de texto extra ≥ número de partidas detectáveis`. Todo `InvalidGame` contém o texto de origem.
4. **Escape.** Nenhum dado do PGN produz um elemento HTML que não foi gerado pelo renderizador.
5. **Equivalência entre formatos.** A sequência de SAN do DOCX e do EPUB é igual à do HTML.

## 7. Estratégia de testes

- **TDD por unidade** (ub-mode): teste falhando pelo motivo esperado, mudança mínima, suíte verde.
- **Golden files** em `tests/golden/`: cerca de 20 PGNs e o HTML esperado. Fixam o comportamento **antes** do refactor e são atualizados só com revisão do diff.
- **Propriedades** (`hypothesis`): partidas aleatórias geradas por lances legais, com variantes, comentários e NAGs aleatórios, verificando as invariantes 1–5.
- **Exportação de ponta a ponta**: abrir o EPUB (zip + XML) e o DOCX (python-docx) e verificar o conteúdo, não só a existência.
- **UI**: testes de `App` com doubles de `messagebox`/`filedialog`, como já é feito, mais o worker testado sem Tk.
- **Visual**: navegador em 360 px e 1280 px e impressão A4, com captura arquivada em `docs/preview-validacao/` (navegador, versão, data).
- **Qualidade**: ruff, mypy, coverage, CRAP, duplicação e mutação num único comando (`python -m tools.check`).

## 8. Compatibilidade e migração

- Durante a migração, `convert_pgn(...) -> ConversionResult` continua existindo como *adapter* fino sobre `parsing` + `render.html`, para os testes atuais seguirem passando. Ele sai no fim do roadmap.
- `diagramas.py` e `fallback_parse_game` são removidos. O histórico fica no Git.

## 9. Decisões em aberto (precisam de aprovação)

1. Os comentários inline com limite de 120 caracteres ficam como padrão? **Resolvida em F6:** sim, até 120 caracteres.
2. Mostrar `[%clk]`/`[%eval]` discretamente ou sempre ocultar? **Resolvida em F6:** sempre ocultar.
3. A sintaxe `[%diag]` para diagramas intermediários serve, ou existe uma convenção que os PGNs do usuário já usam? **Resolvida (2026-12-02):** `[%diag]` é sinônimo de `#diagram`; argumentos como `flip` são ignorados ([ADR 0007](../adr/0007-marcadores-de-diagrama.md)).
4. A empacotação com PyInstaller é necessária (há usuários sem Python)?
5. O plugin Sigil entra neste roadmap (consentimento e deduplicação) ou fica como projeto separado? **Resolvida (2026-12-01):** o plugin não faz parte do projeto; serviu só de inspiração. F7 saiu do roadmap.
