# Glossário

Os termos do domínio, com o nome que têm no código. A [especificação](engenharia/02-spec.md#2-glossário-linguagem-ubíqua) descreve a arquitetura-alvo; este glossário descreve o que existe.

## Entrada: o PGN

| Termo | No código | O que é |
|---|---|---|
| **Livro** | `domain.Book` | Tudo o que foi lido de um texto PGN: as entradas, em ordem, e os textos fora de partida |
| **Entrada** | `domain.BookEntry` | Uma partida do livro, com o número (1, 2, ...) e o trecho original do PGN |
| **Partida lida** | `domain.ParsedGame` | Entrada sem erro: cabeçalho, comentário inicial e lances |
| **Partida inválida** | `domain.InvalidGame` | Entrada com lance ilegal ou FEN inválida. Guarda o texto original e os erros; aparece no livro com um aviso |
| **Cabeçalho** | `domain.GameHeaders` | As tags PGN (`Event`, `White`, `WhiteElo`, `ECO`, `Annotator`...). Valores desconhecidos (`?`, `-`, Elo `0`) não são mostrados |
| **Lance** | `domain.MoveItem` | SAN, número, cor, NAGs, comentário antes e depois, pedido de diagrama ou exercício, posição depois do lance (`fen_after`, só quando precisa) e variantes |
| **Variante** | `MoveItem.variations` | Linha alternativa que **substitui** o lance onde está pendurada |
| **NAG** | `nags.py` | *Numeric Annotation Glyph* (`$1`, `$14`...). Vira símbolo (`!`, `⩲`) ou fica como `$n` |
| **Comando de programa** | `pgn_parsing.ENGINE_COMMAND_PATTERN` | `[%clk]`, `[%eval]`, `[%csl]`, `[%cal]`, `[%emt]`, `[%mdl]` dentro do comentário. São dados para máquina e não aparecem no livro |
| **Marcador** | `pgn_parsing` | Pedido do autor dentro do comentário: diagrama (`#diagram`, `[%diagram]`, `[#]`, `[%diag]`) ou exercício (`#exercise`, `[%exercise "..."]`). Sai do texto |
| **Texto fora de partida** | `Book.stray_texts` | Texto do arquivo que não pertence a nenhuma partida. Não entra no livro; vira aviso |

## Saída: a página

| Termo | No código | O que é |
|---|---|---|
| **Elemento de página** | `page.py` | Peça de uma partida já decidida, sem formato: `Heading`, `Moves`, `Figure`, `Variation`, `Comment`, `Exercise`, `Notice`, `Result`... Cada formato (HTML, EPUB, DOCX, PDF) desenha os mesmos elementos |
| **Cabeçalho da partida** | `page.Heading` | Título (jogadores, Elo, ECO), linha de informação (evento, local, rodada, data) e linha extra (abertura, anotador) |
| **Comentário em linha** | `page.InlineComment` | Comentário de até 120 caracteres (`game_html.INLINE_COMMENT_MAX`; ajustável na janela, `--inline-limit` e `convert_pgn(inline_comment_max=)`), em itálico dentro do parágrafo de lances. Mais longo vira `page.Comment` |
| **Diagrama** | `page.Figure` | Posição (FEN) desenhada num **estilo**, com **legenda** |
| **Estilo de diagrama** | `chess_diagrams` | `classic` (SVG do `chess.svg`; PNG pelo QtSvg para o DOCX) ou uma fonte de xadrez (`merida`, `font:<arquivo>`; fontes em `PGN_To_HTML_2/Fonts`) |
| **Legenda** | `game_html.side_to_move_caption` | "Brancas jogam" ou "Pretas jogam", pelo lado a jogar da FEN |
| **Exercício** | `page.Exercise` | Diagrama, pergunta e solução (o lance seguinte da linha principal). Modos: `book`, `exercises`, `both` |
| **Links de análise** | `page.AnalysisLinks` | Botões Lichess e Chess.com com a posição do diagrama |
| **Tema** | `PGN_To_HTML_2/styles/*.css` | Aparência do livro, aplicada sobre o CSS base. São 20 |
| **Regras de layout** | `html_export.LAYOUT_GUARD_CSS` | CSS que todo tema recebe: `<pre>` quebra linha, imagem não passa da tela, exercício não se parte entre páginas, e os links de análise não saem na impressão |

## O programa

| Termo | No código | O que é |
|---|---|---|
| **Dados do livro** | `models.BookInfo` | Título, autor e rodapé (texto no fim do livro). Vão juntos para todos os formatos: `<title>` e `<meta name="author">` no HTML e no PDF, metadados do EPUB, propriedades do DOCX |
| **Conversão** | `converter.convert_pgn` | Do texto PGN ao **resultado da conversão** |
| **Resultado da conversão** | `models.ConversionResult` | Blocos HTML e elementos de cada partida, sumário, exercícios, diagramas gerados, avisos e quantas partidas inválidas houve |
| **Exportação** | `converter.export_book` e `*_export.py` | Gravação de um arquivo (HTML com pastas de apoio, EPUB, DOCX, PDF) a partir de um resultado |
| **Aviso** | `ConversionResult.warnings` | Mensagem para o usuário ("Partida 3: erro de PGN: ..."). Na linha de comando, sai com código `2` |
| **Worker** | `worker.BackgroundWorker` | A única thread de fundo da janela. Roda uma tarefa por vez; pode ser cancelada |
| **Pasta de sessão** | `App.session_dir` | Pasta temporária da janela para diagramas e preview, apagada ao fechar |
| **Fachada** | `PGN_para_Livro_PERFEITO8.py` | Módulo que reúne as funções que a janela usa como `backend` e abre a janela (`main`) |
| **Impressão em PDF** | `qt_pdf.py` | O Chromium do Qt WebEngine imprime o HTML do livro, num processo filho |
