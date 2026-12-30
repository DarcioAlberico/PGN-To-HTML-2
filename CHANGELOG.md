# Changelog

## Não lançado

- **Capítulos** (`--chapters-by`, `--chapter` e `content.chapters`): títulos em página nova, com texto, escritos no projeto ou tirados do PGN. Entradas só de texto, como Prefácio, deixam de sair como partidas vazias.
- **PDF com marcadores**: o leitor mostra capítulos, partidas e índices ao lado do livro. No DOCX, eles aparecem no Painel de Navegação do Word.
- O sumário do HTML e do PDF usa o número da partida também quando só parte delas entra no livro.
- **Diagramas automáticos** (`--auto-diagrams N` e `content.auto_diagrams`): até N por partida, nos momentos que o anotador marcou.
- `diagramas`: lista os diagramas do livro e os mostra numa imagem. A IA tem o mesmo em `ver_diagramas`, e `ler_partida` traz até oito partidas por chamada.
- `previa --game N` mostra as páginas de uma partida; `converter --watch` gera de novo a cada mudança nos arquivos.
- Corrigido: num comentário com marcador de diagrama, a avaliação do fim perdia o sinal ("+-" virava "+") e a pontuação sumia.
- **Linha de comando, `lote`**: um livro para cada PGN de uma pasta, vários ao mesmo tempo, refazendo só o que mudou.
- Linha de comando, `partidas` (junta, escolhe, ordena e tira repetidas num PGN novo) e `ler` (uma partida inteira). A IA tem as duas como `escolher_partidas` e `ler_partida`.
- Diagramas, comentários e exercícios em lances escolhidos, sem mudar o PGN: `--diagram 1:17...` e `content.notes` no projeto.
- `--cover auto`: uma capa do catálogo escolhida pelo título e autor.
- Na linha de comando, o título e o autor vêm do nome do arquivo quando não são dados, como já era na janela. Antes o livro saía como "Livro de Xadrez".
- Corrigido: um PGN com parêntese sobrando depois de lance ilegal derrubava a lista de partidas, a validação e o `analisar`.
- **Página de 17 × 24 cm**, o formato de livro de xadrez impresso, no PDF, no DOCX e na impressão do HTML: margens de 15 mm, letra 12% menor e capa na folha inteira. Opção "Formato da página" no painel, `--page-size 17x24` na linha de comando e `book.page_size` no projeto. O A4 continua o padrão. A prévia "Folha A4" passou a se chamar "Folha impressa" e mostra o formato do livro.
- **Capa em 17 × 24 cm**: a capa avulsa em PDF, a capa completa (contracapa, lombada e capa) e o PDF para gráfica saem no formato do livro. O código de barras mantém o tamanho, e a sinopse não fica menor que corpo 9. `--page-size` também no comando `capa`.
- **Soluções dos exercícios no PDF.** Saíam fechadas: o leitor via a palavra "Solução" e nunca a resposta. Agora cada exercício traz o número da solução, e a lista vai no fim do livro, com links. Vale também para a impressão do HTML; na tela a solução continua abrindo com um clique.
- No papel, o cabeçalho da partida não se separa mais dela no fim da página, nem a legenda do diagrama.
- Capas com peça ou tabuleiro esmaecido (Cavalo, Faixa central, Tabuleiro ao fundo, Torre e Passeio do cavalo) saem em vetor no PDF, sem o fio em volta da peça. Com textura no fundo, continuam como imagem.
- **PGN do ChessBase sem restos de programa no texto** (medido em 403 livros reais): o gráfico de avaliação `[%evp …]` não aparece mais; da pergunta de treino `[%tqu …]` fica só a pergunta; os figurinos que saíam como quadrado vazio viram a letra da peça; e o lance nulo não é impresso (`1. --` depois de um prefácio; "27. h5! seguido de 28. Ng4" em vez de "27... -- 28. Ng4").
- A pontuação que abre o comentário fica junto do lance: "3. Bb5, para enfrentar" em vez de "3. Bb5 , para enfrentar", e nenhum parágrafo começa por ponto ou vírgula solta (182 dos 403 livros tinham isso).
- Comentário longo com ` --- ` ou linha em branco sai em parágrafos separados.
- PDF pelo Playwright (a reserva, sem Qt WebEngine) com as mesmas margens do PDF do Qt.

## 2.1.0 (2026-12-30)

- **Linha de comando completa**: comandos `converter`, `projeto`, `capa`, `capas`, `previa`, `analisar`, `validar`, `diagrama`, `opcoes`, `css`, `guia` e `mcp`. A forma antiga (`pgn-to-html partidas.pgn -o livro.pdf`) continua valendo e ganhou o que só a janela tinha: tema, estilo dos comentários, CSS, escolha de partidas, análise com motor e ajustes da capa. `--json` em todos os comandos.
- **Uma IA usa o programa** (`pgn-to-html mcp`, servidor MCP): analisa o PGN, compara e desenha capas, ajusta a diagramação vendo as páginas em imagem e gera o livro. Só mexe nas pastas de `--root`. Decisão em [docs/adr/0008-projeto-e-servidor-mcp.md](docs/adr/0008-projeto-e-servidor-mcp.md).
- Projeto do livro em JSON (PGN, dados, diagramação, capa e saídas), com erro que diz o campo e sugere o nome certo.
- Capa desenhada em SVG (`--cover-svg`), com atalhos para texto que se ajusta, peças e tabuleiros; vale também na capa completa para gráfica.
- Índices no fim do livro: jogadores e aberturas (ECO), nos quatro formatos. No HTML, no EPUB e no DOCX, o número da partida com link; no PDF, o número da página. Opção "Índices no fim do livro" no painel (Sem índices, o padrão; os dois; ou só um) e `--index players|openings|both` na linha de comando. Sem a tag `Opening`, a abertura leva o nome da família do código ECO em português.
- Capas: 36 estilos novos, 6 paletas (Rosa antigo, Ameixa e pêssego, Petróleo e cobre, Mostarda, Preto e ouro, Gelo e cobalto) e 5 tipografias (Geométrica, Livresca, Pesada, Manuscrita, Máquina de escrever): de 39 para 75 estilos e de 2.730 para 15.000 modelos. As capas já gravadas continuam iguais.
- Editor de capas: estilos em sete grupos, favoritos, "Surpreenda-me", desfazer e refazer (Ctrl+Z, Ctrl+Y), oito texturas de fundo (também na contracapa), posição do diagrama por FEN e imagem arrastada para a janela. O grupo "Com imagem" entra no lugar da caixa "Só modelos com imagem".
- Sete modelos de layout no estilo das editoras de xadrez: Quality Chess, Quality Chess (treino), Everyman Chess, New In Chess, Gambit, Thinkers Publishing e Solis (24 temas, 72 combinações). Quatro coisas mudam em relação aos outros temas: o PDF sai em duas colunas nos modelos que pedem, o comentário é texto corrido, só os lances da partida ficam em negrito e o diagrama vai em tons de cinza. A folha A4 da prévia mostra as colunas.
- PDF dos modelos de editora com número de página e, menos no Thinkers, o título do livro no alto de cada página, na posição de cada editora (par e ímpar); a folha de rosto fica sem nenhum dos dois. O resultado da partida vai na margem esquerda.
- `--version` mostra o número também no executável (antes, "(sem instalar)").

## 2.0.0 (2026-12-30)

- **Revisão ub-mode de 2026-12-30** (detalhes em [docs/engenharia/13-revisao-ub-mode.md](docs/engenharia/13-revisao-ub-mode.md)):
  - Leitura: acentos certos ao lado de aspas ("CAFÉ”") não são mais "consertados"; arquivo em UTF-16 abre; lances com letras de peça de outro idioma (`Cf3`, `Dh5`) e chave `{` sem fechar viram partida com erro, com o texto original, em vez de lances que ninguém jogou.
  - Livro: nada some em silêncio. Partida só com FEN entra; exercício e diagrama pedidos antes do primeiro lance usam a posição inicial; dentro de variante, aviso. Avaliação do motor no lance certo em partida com FEN. Texto que não é PGN sai escapado.
  - O HTML da linha de comando leva o CSS dentro, como o da janela: um segundo livro na mesma pasta não quebra mais o primeiro nem apaga um `style.css` do usuário. **O arquivo `style.css` deixou de ser gravado.**
  - Gravação segura: falha no meio (disco cheio, arquivo aberto) deixa o arquivo anterior inteiro. O EPUB dizia "gravado" sem gravar.
  - Janela: abrir outro PGN, gerar com o HTML sendo editado, salvar por cima de arquivo alterado por outro programa e fechar durante uma tarefa perguntam antes. CSS e HTML editados continuam contando como editados. Prévia com muitos diagramas carrega.
  - PDF de milhares de partidas não para mais em 3 minutos, e tem título e autor nos metadados. Rodapé também no EPUB. DOCX com muitos diagramas mais rápido. Leitura e validação em tempo linear.
- Ícones próprios: o programa (cavalo sobre livro aberto, no azul da interface) no executável, na janela, na barra de tarefas, nos atalhos e no instalador, e um ícone de documento para os `.pgn`. Desenho próprio em cada tamanho (de 16 a 256 px): nos pequenos, cavalo maior e cheio, sem livro nem texto. Gerados por `tools/make_icons.py`.
- Exportar (HTML, EPUB, DOCX e PDF) sugere o nome do PGN aberto: `Linares 1993.pgn` vira `Linares 1993.pdf`. Sem arquivo (PGN colado ou o exemplo), continua `livro`.
- Instalador testado de verdade em "Abrir com" (o comando registrado abre o PGN na janela; o programa padrão do `.pgn` fica) e em atualização por cima da versão anterior (mesma pasta, mesmas escolhas, arquivo só da versão antiga apagado, um desinstalador só). Os testes usam outro identificador, nome e ProgID, para não mexer no programa instalado.
- Erro do PDF com acento trocado ("nÃ£o") quando o Windows e o Python usavam codificações diferentes: o processo da impressão escreve o erro em UTF-8 e a janela lê em UTF-8.
- Seis temas novos do livro, com formatação própria (não só cores): Coluna de jornal, Caderno de estudo, Sépia antigo, Relatório técnico, Letra grande e Compacto (17 temas, 51 combinações). O teste de contraste no Chromium passou a cobrir todas as combinações (antes, só as 20 antigas).
- Botões de análise só com "Lichess" e "Chess.com", lado a lado e centralizados; a explicação foi para o nome acessível e a dica. No DOCX, dois links com esses nomes no lugar das URLs inteiras.
- Capas: 8 estilos novos (relógio de partida, brancas e pretas, rei tombado, passeio do cavalo, mosaico de peças, promoção do peão, raios art déco, tabuleiro em perspectiva): de 2.170 para 2.730 modelos.
- Abrir outro PGN volta a sugerir título e autor pelo nome do arquivo, mesmo que os do livro anterior tenham sido digitados ou escritos no editor da capa. Antes, a marca de "digitado" ficava gravada e nenhum PGN seguinte recebia sugestão.
- Instalador para Windows (Inno Setup 6): por usuário, sem pedir administrador, atalho no menu Iniciar, "Abrir com" dos `.pgn` sem trocar o programa padrão, desinstalador. A janela abre o PGN passado na linha de comando. Gerar: `python tools/build_installer.py`.
- Tabuleiro invertido: `[%diag flip]` põe as pretas embaixo num diagrama; a opção do livro "Lado do tabuleiro: Do lado de quem joga" (`--flip`) faz isso em todo diagrama em que as pretas jogam. Nos dois estilos e nos quatro formatos; o texto alternativo avisa.
- CRAP abaixo de 10 em todo o projeto (14 funções → 0), sem mudar o comportamento.
- Executável de 560 MB para 384 MB: o build tira a pasta QML do PySide6, as DLLs do Qt que só ela usava (Qt3D, Quick3D, Charts, Multimedia...) e as variantes de depuração e o DevTools do WebEngine.
- DOCX com diagrama em fonte leva a fonte embutida (ofuscada, como o Word faz): o tabuleiro aparece em qualquer computador, sem instalar a fonte. As fontes Cuernavaca, Tepoztlan e Jiutepec tiveram o espaço entre linhas (`sTypoLineGap`) zerado: com ele, o Word separava as fileiras do tabuleiro.
- Executável e wheel levam só as fontes de licença conhecida, listadas uma a uma no `pyproject.toml`. Uma fonte só local (`SemFign.TTF`) fica fora, com aviso no build.

- Fontes de diagrama com licença aberta: Cuernavaca (padrão), Tepoztlan e Jiutepec, de Sam Trenholme (Unlicense ou BSD0), no lugar de Merida, Leipzig e Adventurer, que eram só "freeware". O mapeamento é o mesmo; preferências e `--style` gravados com as fontes antigas passam para a que ficou no lugar. `--style fonte` pede a padrão (`merida` continua valendo).
- PNG do diagrama em fonte (reserva do DOCX) desenhado pelo em da fonte: os cantos da moldura não saem mais esticados até a casa inteira.
- DOCX com diagrama em fonte: o diagrama vai numa tabela com texto alternativo (título e posição em texto).

- Tema Noturno do livro (contraste de 7:1, tabuleiro com as cores de sempre, impressão clara) e opção "Adaptar ao modo escuro do leitor" para os outros temas.
- Livro (G5 da interface): folha de rosto no HTML, PDF, EPUB e DOCX; partidas como `h2` e exercícios como `h3`; sumário como `nav` nomeado; EPUB em `pt-BR` com metadados de acessibilidade; diagrama com "Posição em texto" (peças por cor), escondida na impressão e na descrição do DOCX; temas sobre variáveis `--book-*` (30 combinações tema × comentário, visual idêntico ao anterior); avisos em classes, com contraste de 5:1.
- Capas: 12 estilos novos (diagrama de posição, tabuleiro inteiro, torre na faixa, exército completo, dama em destaque, molduras concêntricas, abertura em notação, linhas de ataque, casas soltas, cartaz, foto em medalhão, foto lateral): de 1.330 para 2.170 modelos.
- Figurinos com a SemFig (`SemFign.TTF`) quando ela está em `PGN_To_HTML_2/Fonts/`; fica só na máquina local, fora do repositório. Sem ela, SkakNew. CSS salvo com a versão anterior dos figurinos recebe a nova fonte.
- Lances com figurinos: no HTML, PDF, EPUB e na prévia a letra da peça (K Q R B N) sai desenhada pela fonte SkakNew (`Fonts/SkakNew.otf`, LPPL); no DOCX, como figurino Unicode em Segoe UI Symbol. O texto copiado continua em SAN.
- Parágrafo de comentário (comentário longo, comentário inicial da partida, comentário que abre o parágrafo de lances ou a variante, pergunta de exercício) começa com letra maiúscula. Se começar por lance de peão ("e4 era melhor"), fica como está.
- Criador e editor de capas: 1.330 modelos, imagem do usuário, título e autor obrigatórios, subtítulo e editora; capa no HTML, EPUB, DOCX e PDF; capa avulsa em PNG, SVG, PDF e PDF/X-1a para gráfica (DesignCraft).
- Conversão PGN para HTML, EPUB, DOCX e PDF.
- Parser sequencial com `python-chess`, incluindo suporte a PGNs sem `[Event]` e aviso para erros de parsing.
- Diagramas iniciais, diagramas intermediários por marcador e cache por FEN/estilo/tamanho.
- Temas CSS: clássico, moderno, impressão A4, e-reader e estudo tático.
- Sumário navegável com âncoras por partida.
- Validação de PGN antes da conversão.
- Seleção e filtros de partidas por jogador, ECO e resultado.
- Preview HTML Qt com navegação por partida, zoom, modos de visualização, preview parcial e carregamento completo sob demanda.
- Modo exercícios com marcadores `#exercise` e `[%exercise "..."]`.
- Análise Stockfish opcional, com avaliações por lance, profundidade configurável e cancelamento cooperativo.
- Dependências separadas em instalação base e opcionais.
- Suite automatizada cobrindo conversão, exportadores, cache, validação, exercícios, PDF e Stockfish mockado.
