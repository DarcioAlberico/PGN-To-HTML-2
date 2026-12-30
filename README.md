# PGN To HTML 2

Converte arquivos PGN em livros de xadrez: HTML, EPUB, DOCX e PDF. Lê as partidas com `python-chess`, desenha diagramas (SVG clássico ou fonte de xadrez Cuernavaca, Tepoztlan, Jiutepec, de licença aberta) e tem uma janela Qt com preview do livro.

## Instalação

### Instalador para Windows (sem Python)

**[Baixar o instalador](https://github.com/DarcioAlberico/PGN-To-HTML-2/releases/latest)** (versão mais recente, Windows de 64 bits)

`PGN-To-HTML-<versão>-instalador.exe` (cerca de 120 MB) instala o programa só para você, sem pedir administrador (a primeira tela deixa escolher "todos os usuários"), cria o atalho no menu Iniciar e, se você marcar, na área de trabalho. Marcado por padrão: o programa entra em **Abrir com** dos arquivos `.pgn`, sem virar o programa padrão (o ChessBase, por exemplo, continua abrindo os PGN com dois cliques). Abrir um PGN por ali, ou arrastá-lo sobre o atalho, já abre o arquivo na janela. Desinstala por **Configurações ▸ Aplicativos**, sem deixar nada; as preferências do programa ficam, para uma próxima instalação. Uma versão nova instala por cima da anterior.

O programa tem ícone próprio (um cavalo sobre um livro aberto), que aparece na janela, na barra de tarefas, nos atalhos e no instalador. Os `.pgn` ganham um ícone de documento quando o programa vira o padrão deles.

![Ícones do programa e dos arquivos .pgn, em 16, 24, 32, 48 e 256 px, em fundo claro e escuro](docs/imagens/icones.png)

Para mudar o desenho: `python tools/make_icons.py --preview docs/imagens/icones.png` regera `PGN_To_HTML_2/icons/programa.ico`, `arquivo-pgn.ico` e a imagem acima.

O instalador não é assinado: o Windows SmartScreen pode avisar "editor desconhecido" (Mais informações ▸ Executar assim mesmo).

Para gerar (precisa do [Inno Setup 6](https://jrsoftware.org/isinfo.php) e do extra `dev`):

```powershell
python tools/build_installer.py    # gera o executável e dist/instalador/PGN-To-HTML-<versão>-instalador.exe
```

`--skip-exe` reaproveita o `dist/PGN-To-HTML` que já existe. O ISCC é procurado em `INNO_SETUP`, no `PATH` e nas pastas do Inno Setup 6.

### Executável para Windows (sem Python, sem instalar)

A pasta `PGN-To-HTML` traz dois programas:

- `PGN-To-HTML.exe`: a janela.
- `pgn-to-html-cli.exe`: a linha de comando (mesmas opções de `pgn-to-html`, abaixo).

Basta copiar a pasta inteira; nada é instalado no sistema. Ela tem cerca de 385 MB, quase todo o Chromium do Qt WebEngine, que mostra o preview e imprime o PDF. O build deixa de fora o que o programa não carrega: QML, Qt3D, Charts e as variantes de depuração do WebEngine.

Para gerar a pasta a partir do código (precisa do extra `dev`, que traz o PyInstaller):

```powershell
python tools/build_exe.py          # cria dist/PGN-To-HTML (feche o programa antes: aberto, o build recusa sem mexer na pasta)
```

### Com Python (3.11 ou mais novo)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .          # ou: pip install -r requirements.txt
```

Isso instala os comandos `pgn-to-html-gui` (janela) e `pgn-to-html` (linha de comando). As dependências estão no `pyproject.toml`; o extra `dev` traz as ferramentas de teste e do executável:

```powershell
python -m pip install -e .[dev]
```

## Uso

### Janela

```powershell
pgn-to-html-gui
```

![Janela do PGN To HTML 2](docs/imagens/janela.png)

O caminho principal é **abrir → gerar → exportar**:

1. **Abrir PGN** (Ctrl+O), colar o PGN na aba PGN ou arrastar um `.pgn` para a janela. **Arquivo ▸ Abrir exemplo** carrega um livro de amostra.
2. Conferir, no painel **Livro** à esquerda, os dados (título, autor, rodapé, capa), a aparência (tema, estilo dos comentários, diagramas) e o conteúdo (partidas, exercícios, análise com motor). Ao abrir um PGN, título e autor vêm sugeridos pelo nome do arquivo ("Morphy - Partidas Escolhidas.pgn" dá autor Morphy e título "Partidas Escolhidas"); sem autor no nome, vale o anotador comum a todas as partidas. O que você digitou (inclusive no editor da capa) vale para o arquivo aberto: reabrir o mesmo PGN não troca nada, e o que foi digitado antes de abrir qualquer arquivo também fica. Abrir **outro** PGN é começar outro livro: título e autor voltam a vir do nome do arquivo novo.
3. **Gerar livro** (F5). A conversão roda em segundo plano, com a barra de progresso, e o botão vira **Cancelar** (Esc). A prévia ao lado mostra o livro; uma faixa avisa quando ela fica desatualizada.
4. **Exportar** pelo botão da barra (o formato fica lembrado) ou pelo menu **Arquivo**: HTML, EPUB, DOCX ou PDF. A barra de status avisa o fim e oferece **Abrir pasta**.

Erros e avisos do PGN vão para o painel **Problemas** (Ctrl+4); Enter num problema leva à linha do PGN. Nada apaga edições sem perguntar: gerar de novo com o HTML editado, trocar de tema com o CSS editado ou fechar a janela com edições não salvas pede confirmação. **F1** lista todos os atalhos; **F6** passa de uma região da janela para a outra. Em **Ver** ficam o modo de cor (Seguir o Windows, Claro, Escuro) e o tamanho do texto da interface (até 200%).

#### Onde foi parar

A janela antiga tinha onze botões coloridos no topo. Cada função continua existindo:

| Antes | Agora |
|---|---|
| Abrir PGN | Barra ▸ **Abrir PGN**, ou Arquivo ▸ Abrir PGN (Ctrl+O) |
| Validar PGN | Livro ▸ **Validar PGN** (F7); os problemas ficam no painel Problemas e no botão de contagem da barra de status |
| Selecionar Partidas | Botão **Partidas: N de M** na barra, ou Livro ▸ Escolher partidas… |
| Processar PGN | Barra ▸ **Gerar livro** (F5 ou Ctrl+Enter) |
| Cancelar | O próprio botão Gerar livro durante o trabalho, ou Esc |
| Limpar Cache | Ferramentas ▸ **Limpar diagramas temporários** |
| Ver no Navegador | Barra ▸ **Abrir no navegador** (Ctrl+Shift+B) |
| SALVAR HTML, Salvar EPUB, Salvar DOCX, Salvar PDF | Barra ▸ **Exportar** (botão com menu), ou Arquivo ▸ Exportar HTML/EPUB/DOCX/PDF |
| Gerar Diagrama | Livro ▸ **Inserir diagrama aqui** (Ctrl+D), com o cursor no HTML |
| Carregar CSS e Salvar CSS | Aba **CSS** ▸ Abrir CSS… e Salvar CSS… (e Restaurar o tema) |
| Título, Autor, Rodapé, Comentário em linha, Capa | Painel Livro ▸ **Dados do livro** (a capa também em Livro ▸ Capa do livro…) |
| Tema | Painel Livro ▸ Aparência ▸ **Tema do livro** e **Estilo dos comentários** |
| Diagramas | Painel Livro ▸ Aparência ▸ **Diagramas** |
| Exercícios | Painel Livro ▸ Conteúdo e análise ▸ **Conteúdo** |
| Análise Stockfish | Painel Livro ▸ Conteúdo e análise ▸ **Usar análise com motor** |

Novos: **Salvar PGN** (Ctrl+S), **Abrir exemplo**, **Abrir pasta da última exportação**, Localizar (Ctrl+F), Ir para a linha (Ctrl+G), painel Problemas, modo escuro e tamanho do texto.

### Linha de comando

O formato vem da extensão do arquivo de saída: `.html`, `.epub`, `.docx` ou `.pdf`.

```powershell
pgn-to-html partidas.pgn -o livro.html --title "Meu livro" --style fonte
pgn-to-html partidas.pgn -o livro.pdf -o livro.epub --theme publisher-quality --var accent=#7A1F1F
```

Essa é a forma curta do comando `converter`. Todos os comandos (`pgn-to-html COMANDO --help` mostra as opções):

| Comando | O que faz |
|---|---|
| `converter` | Gera o livro a partir de um PGN ou de um projeto `.json`; `-o` repetido grava vários formatos de uma vez |
| `lote` | [Um livro para cada PGN](#lote) de uma pasta, vários ao mesmo tempo |
| `projeto novo`, `validar`, `esquema` | Cria, confere e descreve o [arquivo de projeto](#projeto-do-livro) |
| `capa` | Só a capa, em PNG, SVG ou PDF; `--full` faz contracapa, lombada e capa; `--print`, o PDF/X-1a para gráfica; `--page-size 17x24`, no formato de livro |
| `capas` | Procura modelos de capa por estilo, paleta, tipografia, categoria ou texto; `--sheet` monta uma imagem com as capas lado a lado |
| `previa` | Páginas do livro em PNG (`--game N`: a partir de uma partida), para conferir a diagramação sem gerar o livro inteiro |
| `analisar`, `validar` | Partidas, título e autor sugeridos e problemas de um PGN |
| `ler` | Uma partida inteira, com comentários e variantes |
| `partidas` | Escolhe, junta (`--unique` tira as repetidas) e ordena (`--sort`) partidas de vários PGN num PGN novo |
| `diagramas` | Todos os diagramas que o livro vai ter, em lista ou numa imagem (`--sheet`) |
| `diagrama` | Diagrama avulso, de um FEN ou de um lance de uma partida |
| `opcoes`, `css` | Tudo o que se pode escolher (temas, variáveis, paletas...) e o CSS final do livro |
| `guia`, `mcp` | [Uso por uma IA](#uso-por-uma-ia) |

Opções do livro (valem em `converter`, `projeto novo` e `previa`):

- **Diagramação:** `--theme TEMA`, `--comments boxed|flat|plain`, `--var NOME=VALOR` (variável do tema: `accent=#7A1F1F`, `size=110%`), `--css ARQUIVO` (regras somadas no fim), `--dark-adapt`. O DOCX não usa tema nem CSS, e o programa avisa.
- **Diagramas:** `--style`: `classic` (padrão), `fonte` (a fonte de diagrama padrão, Cuernavaca; `merida`, o nome antigo, também vale) ou `font:<arquivo>`. `--flip`: tabuleiro do lado de quem joga (pretas embaixo quando as pretas jogam).
- **Conteúdo:** `--games 1-3,7`, `--search "tal 1960"`, `--exercise-mode book|exercises|both`, `--index players|openings|both` (índices de jogadores e de aberturas no fim do livro), `--page-size a4|17x24` (formato da página no PDF, no DOCX e na capa), `--inline-limit N` (comentário de até N caracteres fica no parágrafo de lances; padrão 120; `0`: sempre em parágrafo próprio), `--engine EXECUTÁVEL` com `--depth N` (análise com Stockfish ou outro motor UCI).
- **Dados e capa:** `--title`, `--subtitle`, `--author`, `--publisher`, `--footer`; `--cover MODELO`, `--cover-image IMAGEM`, `--cover-svg ARQUIVO`, `--cover-set CAMPO=VALOR` (veja [Capa](#capa)); `--list-covers` lista todos os modelos.
- `--no-timestamp`: sem data de geração. A mesma entrada gera os mesmos bytes, o que serve para versionar livros.
- Os avisos (lance ilegal, texto fora de partida, codificação, contraste baixo) vão para o stderr. Código de saída: `0` sem avisos; `2` com avisos (o livro é gravado mesmo assim); `1` em erro.
- `--json` (depois do comando): o resultado, ou o erro, sai em stdout como um objeto JSON.

Sem `--title` e `--author`, o título e o autor vêm do nome do arquivo (`Autor - Título.pgn`) ou do anotador das partidas, como na janela.

#### Capítulos

`--chapters-by titles` transforma em capítulos as entradas do PGN que só têm texto (Prefácio, Introdução, Capítulo 1), que sem isso saem como partidas vazias; `analisar` avisa quando o arquivo tem essas entradas. `white`, `event`, `year` e `opening` abrem um capítulo a cada mudança de nome, evento, ano ou família de abertura (ordene antes com `partidas --sort`). `--chapter "5:Finais de torre"` põe um capítulo antes da partida 5; com texto, use o projeto:

```json
{"content": {"chapters": [
  {"title": "Prefácio", "text": "Primeiro parágrafo.\n\nSegundo parágrafo.", "before": 1},
  {"title": "Conclusão", "text": "Sem before, fecha o livro."}
]}}
```

Os capítulos começam em página nova e entram no sumário, no menu do EPUB, no Painel de Navegação do Word e nos marcadores do PDF.

#### Diagramas e comentários sem mexer no PGN

`--auto-diagrams N` põe até N diagramas por partida nos momentos decisivos, pelo que o anotador deixou no PGN: símbolos (`!!`, `??`), comentários longos, variantes e saltos da avaliação gravada. Lance bom mostra a posição antes dele; erro, a de depois. Conta os diagramas que a partida já tem; sem anotação nenhuma, mostra a posição final. `pgn-to-html diagramas livro.json --sheet diagramas.png` lista todos os diagramas do livro e os mostra numa imagem.

`--diagram 1:17...` põe um diagrama depois do 17º lance das pretas da partida 1 (`1:17`, das brancas; `1:0`, na posição inicial; `1`, na final). No projeto, `content.notes` aceita também comentários e exercícios:

```json
"content": {"notes": [
  {"game": 1, "move": "17...", "diagram": true, "comment": "As pretas ameaçam mate."},
  {"game": 2, "move": "23", "exercise": "Como as brancas ganham?"}
]}
```

#### Lote

```powershell
pgn-to-html lote C:\Livros\pgn -o C:\Livros\pdf --format pdf --format epub --theme publisher-quality --cover auto
```

Um livro por PGN, quatro ao mesmo tempo (`--jobs N`). `--recursive` entra nas subpastas; `--model livro.json` usa a diagramação e a capa de um projeto; `--cover auto` dá uma capa diferente a cada livro; `--dry-run` só mostra a lista. Rodar de novo refaz só os livros mais velhos que o PGN (`--force` refaz todos: use depois de mudar as opções). Um PGN com defeito não para os outros. O HTML de cada livro sai em pasta própria. Sem autor no arquivo e sem `--author`, o livro sai sem capa, com aviso.

#### Projeto do livro

Um `.json` com tudo o que define o livro: PGN, dados, partidas, diagramação, capa e saídas. Gera o mesmo livro quantas vezes for preciso, e dá para versionar.

```powershell
pgn-to-html projeto novo partidas.pgn -o livro.json --author "Ana Souza" --theme publisher-nic --cover cavalo.marinho
pgn-to-html previa livro.json -o previa --pages 1-4
pgn-to-html converter livro.json
```

`converter livro.json --watch` gera de novo a cada vez que você salva o projeto, o PGN, o CSS ou a capa.

As opções dadas junto com um projeto valem por cima dele, sem mudar o arquivo. Campo desconhecido ou valor inválido é erro, com o nome do campo e a sugestão mais parecida.

### Uso por uma IA

O programa funciona como ferramenta de uma IA (Claude Code, Claude Desktop ou outro cliente MCP): ela lê o PGN, desenha a capa, escolhe e ajusta a diagramação, **vê as imagens do resultado** e corrige antes de gerar o livro. Não precisa de chave de API no programa.

```powershell
claude mcp add pgn-to-html -- pgn-to-html mcp --root C:\Livros
```

Com o executável, sem Python, o comando é o caminho do `pgn-to-html-cli.exe` seguido de `mcp --root C:\Livros`. Depois é só pedir: "faça um livro com `linares.pgn`, capa escura com a posição final da primeira partida".

- **Ferramentas:** `guia`, `opcoes`, `analisar_pgn`, `ler_partida`, `escolher_partidas`, `salvar_projeto`, `comparar_capas`, `capa`, `ver_diagramas`, `previa`, `gerar_livro` e `diagrama`. O livro fica num projeto `.json` comum, que você também abre pela linha de comando.
- **Capa:** a IA usa um dos modelos do catálogo ou desenha uma do zero em SVG, com atalhos para peças, tabuleiros e texto que se ajusta à caixa. O programa confere o contraste e avisa o que saiu da folha.
- **Limites:** a IA só lê e grava dentro das pastas de `--root` (padrão: a pasta atual), não troca um livro já gravado sem dizer que quer trocar e só usa motor de análise se você ligar com `--engine`.
- **Sem MCP:** uma IA com acesso ao terminal usa os mesmos comandos com `--json`; `pgn-to-html guia` ensina o caminho.

Sem instalar, `python PGN_To_HTML_2\cli.py ...` e `python PGN_To_HTML_2\PGN_para_Livro_PERFEITO8.py` também funcionam.

## O livro

- **Cabeçalho** com jogadores, Elo, ECO, evento, local, rodada, data legível (`1999.03.??` vira `03/1999`), abertura e anotador. Valores desconhecidos (`?`, `-`, Elo `0`) ficam de fora. Partida sem jogadores aparece como "Partida N".
- **Diagrama inicial** quando a partida começa de uma FEN, mesmo sem a tag `SetUp`. Todo diagrama tem a legenda "Brancas jogam" ou "Pretas jogam". O tabuleiro fica com as brancas embaixo; para virá-lo, veja [Tabuleiro invertido](#tabuleiro-invertido).
- **Comentários** de até 120 caracteres (ajustável) ficam no parágrafo de lances, em itálico; os mais longos ganham parágrafo próprio.
- **Comandos de programa** dentro dos comentários (`[%clk]`, `[%eval]`, `[%csl]`...) não aparecem no livro. Da pergunta de treino do ChessBase (`[%tqu …]`) fica só a pergunta, e o lance nulo (`--`) não é impresso.
- **Parágrafos num comentário**: deixe uma linha em branco ou escreva ` --- ` entre eles.
- **Partida com erro de PGN** aparece com um aviso e o texto original preservado; as demais partidas seguem normais.
- **Folha de rosto** com título, subtítulo, autor, número de partidas e editora (linhas vazias saem): no HTML e no EPUB, numa página própria no PDF e antes do sumário no DOCX.
- **Sumário** com âncoras no HTML (`game-1`, `game-2`...), navegação no EPUB e título "Sumário" no DOCX.
- **Índices no fim** (opcionais): jogadores, em ordem alfabética, e aberturas, por código ECO. Cada entrada traz o número das partidas, com link, no HTML, no EPUB e no DOCX; no PDF, o **número da página**. Escolha em painel Livro ▸ Conteúdo e análise ▸ **Índices no fim do livro** (na linha de comando, `--index`). O nome da abertura vem da tag `Opening`; sem ela, o programa escreve o da família do código ("B90 Defesa Siciliana"). O nome do jogador sai como está no PGN: "Tal, M" e "Tal, Mikhail" são duas entradas. Capítulos e exercícios com o título no lugar dos nomes ("Chapter 1", "Mate em 2") ficam fora do índice de jogadores: entra a partida com os dois nomes e pelo menos dois destes sinais: resultado, ano, nomes sem algarismos. No PDF, os temas que não numeram as páginas ganham o número no pé, e a exportação demora o dobro: o livro é impresso uma vez para saber a página de cada partida e outra com os números.
- **Títulos de verdade:** o livro é `h1`, cada partida um `h2` (o leitor de tela navega por elas) e cada exercício um `h3`.
- **Acessibilidade:** o diagrama tem texto alternativo com o lance e o estado da posição ("Diagrama após 17. Rd8#. Xeque-mate."; a FEN fica só em `data-fen`) e um bloco recolhível **"Posição em texto"** que lista as peças por cor, escondido na impressão; no DOCX, a descrição da figura traz os dois. O EPUB está em `pt-BR` e tem metadados de acessibilidade. Os temas têm contraste AA (WCAG), e os avisos do livro, pelo menos 5:1. No DOCX com diagrama em fonte, o diagrama vai numa tabela sem bordas, e o texto alternativo fica na tabela. A fonte de xadrez vai embutida no DOCX: o tabuleiro aparece num computador que não a tem instalada.

### Marcadores de diagrama

Para um diagrama no meio da partida, ponha um marcador no comentário do lance:

```pgn
12. Nf6+ {#diagram Posição crítica}
12. Nf6+ {[%diagram]}
12. Nf6+ {[#]}
12. Nf6+ {[%diag]}
```

O marcador sai do texto, e o diagrama mostra a posição depois do lance.

### Tabuleiro invertido

Dois jeitos de pôr as pretas embaixo:

- **Num diagrama só:** `[%diag flip]` (ou `[%diagram flip]`) no comentário do lance. Vale com qualquer opção do livro.
- **No livro inteiro:** painel Livro ▸ Aparência ▸ **Lado do tabuleiro: Do lado de quem joga** (na linha de comando, `--flip`). Os diagramas em que as pretas jogam saem com as pretas embaixo, inclusive o inicial e os dos exercícios. O padrão continua **Brancas embaixo**.

Nos dois estilos (imagem e fonte) e nos quatro formatos. O texto alternativo termina com "Tabuleiro com as pretas embaixo.", e o HTML marca o diagrama com `data-flipped="true"`. Inserir diagrama à mão no HTML segue a opção do livro gerado.

Também dá para inserir um diagrama à mão no HTML já gerado: ponha o cursor no editor `HTML gerado` e clique em `Gerar Diagrama`. O programa procura a posição correspondente no PGN e insere o diagrama ali.

### Exercícios

```pgn
12. Nf6+ {#exercise Encontre o melhor lance}
12. Nf6+ {[%exercise "Brancas jogam e ganham"]}
```

O exercício usa a posição depois do lance comentado; o lance seguinte da linha principal vira a solução. Na tela e no EPUB, ela abre com um clique; no PDF e na impressão do HTML, vai numa lista numerada no fim do livro; no DOCX, logo abaixo da pergunta. No comentário antes do primeiro lance, `#diagram` e `#exercise` valem para a posição inicial. Dentro de variante eles não são desenhados, e o programa avisa. Modos (`--exercise-mode` ou o seletor `Exercícios` da janela): `book` (livro completo), `exercises` (só os exercícios) e `both` (livro seguido dos exercícios). Na impressão, cada exercício fica inteiro na mesma página.

## Capa

O botão **Capa…** (ao lado do autor) abre o criador e editor de capas:

- **15.000 modelos sugeridos**: 75 estilos × 20 paletas × 10 tipografias, em sete grupos: clássicos (volutas, etiqueta em capa dura, meia encadernação, brasão, carta de baralho, selo de correio...), modernos (cartaz suíço, letra capitular, título em faixas...), geométricos (mural de formas, mosaico de triângulos, parede de cubos, ondas...), tabuleiro e diagramas, peças, cenas e temas (sombra de rei, reflexo na água, planilha de anotação, primeira página de jornal, gráfico de vantagem...) e com imagem ([os 36 estilos mais novos](docs/imagens/capas-estilos-2026-12-30.png)). As miniaturas já mostram o título e o autor digitados.
- **Para achar um modelo**: busca pelo nome, filtros por grupo, estilo, paleta e tipografia, **Favoritos** (botão ☆ sob a prévia), **Recentes** e **Surpreenda-me**, que sorteia um modelo dentro dos filtros escolhidos.
- **Ajustes**: cores, fonte, tamanho e alinhamento do título, oito texturas de fundo (linhas, diagonais, pontos, xadrez, grade, losangos, ondas, escamas) e **Posição…**, o FEN que aparece nos estilos com diagrama. Desfazer e refazer: botões sob a prévia, Ctrl+Z e Ctrl+Y.
- **Imagem do usuário**: **Importar imagem…** (PNG, JPEG, WEBP, BMP, GIF) ou arraste o arquivo para a janela. A imagem é recortada para a capa e entra nos 2.600 modelos com foto; "Capa própria" usa a imagem inteira, com ou sem título e autor por cima. O programa guarda uma cópia, para a capa não quebrar se o arquivo original mudar de lugar.
- **Textos**: título e autor são **obrigatórios** (o botão "Usar esta capa" só habilita com os dois); subtítulo e editora são opcionais. Os quatro vão também para os metadados (EPUB: `dc:publisher`; DOCX: assunto).
- **Personalizar**: cores de fundo, texto e destaque (o texto sobre o destaque troca sozinho para preto ou branco legível; contraste abaixo de 4,5:1 gera aviso), fonte e tamanho do título, alinhamento.
- **Exportar capa…**: só a capa, em PNG (1600 × 2263), SVG ou PDF (no formato da página do livro). Com o [DesignCraft](https://getartcraft.com/apps/designcraft) instalado, aparece também **PDF para gráfica**: PDF/X-1a em CMYK, com 3 mm de sangria e marcas de corte, validado pelo próprio `designcraft-cli`.

A capa tem a proporção do A4 e, no livro, é a primeira página: no PDF e no DOCX ocupa a **folha inteira, sem margens** (o restante do livro tem margens de 18 mm no A4 e de 15 mm em 17 × 24 cm, iguais no PDF e no DOCX); no HTML aparece no topo, em vetor (SVG); no EPUB é a imagem de capa (`cover-image`). No DOCX ela tem texto alternativo. Exportar com capa e sem autor é bloqueado: a janela avisa e abre o editor. Trocar a capa depois de gerar o livro atualiza o HTML sem apagar as edições.

Na linha de comando:

```powershell
pgn-to-html partidas.pgn -o livro.epub --title "Finais" --author "Ana Souza" --publisher "Editora Xeque" --cover medalhao.noite.classica
pgn-to-html partidas.pgn -o livro.pdf --title "Finais" --author "Ana Souza" --cover-image foto.jpg
pgn-to-html capas --category pecas -n 9 --sheet capas.png
pgn-to-html capa -o capa.pdf --title "Finais" --author "Ana Souza" --cover diagrama.noite --cover-set position="8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"
```

`--cover` aceita também só o estilo ou `estilo.paleta`. `--cover-set` ajusta o resto: cores, fonte e tamanho do título, alinhamento, textura, posição do diagrama, sinopse, ISBN, páginas e papel. `--cover-svg` usa uma capa desenhada por você (folha de 1200 × 1697); os atalhos `<text-box>`, `<chess-piece>` e `<chess-board>` estão em `pgn-to-html guia`.

## Exportação PDF

O PDF sai do Chromium do Qt WebEngine, que o programa já usa no preview, em **A4** (margens de 18 mm) ou no formato de livro de xadrez, **17 × 24 cm** (margens de 15 mm e letra 12% menor). Escolha em painel Livro ▸ **Formato da página** (na linha de comando, `--page-size 17x24`); vale também para o DOCX e para a impressão do HTML. A capa avulsa em PDF e a capa completa para gráfica saem no mesmo formato. Os botões Lichess e Chess.com não saem na impressão; no HTML, EPUB e DOCX continuam. Não é preciso instalar mais nada. Sem o Qt WebEngine, o programa usa o Playwright, se estiver instalado (`pip install -e .[playwright]` e `python -m playwright install chromium`).

## Temas CSS

A janela tem dois seletores: **Tema** (Clássico, Moderno limpo, Impressão A4, E-reader, Estudo tático, Manuscrito editorial, Alto contraste, Revista enxadrista, Tabuleiro verde, Minimalista amplo, Coluna de jornal, Caderno de estudo, Sépia antigo, Relatório técnico, Letra grande, Compacto, **Noturno** e sete no estilo de editoras de xadrez) e **Comentários** (em caixa, faixa sem recuo ou recuo sem fundo): 72 combinações. Os temas mudam mais que as cores:

| Tema | Formatação |
|---|---|
| Coluna de jornal | Times, coluna estreita e justificada, fios duplos, títulos em caixa alta, capitular no comentário |
| Caderno de estudo | letra de mão, tinta azul, comentários como bilhetes adesivos, variantes com fio tracejado |
| Sépia antigo | papel envelhecido, Garamond, cabeçalho centralizado com ornamento, diagramas em tom sépia |
| Relatório técnico | sem serifa, cabeçalho da partida numa faixa azul, lances e variantes em fonte de largura fixa |
| Letra grande | 22 px, Verdana, entrelinha larga, sem justificar e sem itálico |
| Compacto | letra menor, margens e espaços curtos, diagramas menores: mais partidas por página |

### Modelos no estilo de editoras

![Páginas do PDF nos sete modelos](docs/imagens/modelos-editoras.png)

| Tema | Formatação |
|---|---|
| Estilo Quality Chess | Garamond em duas colunas, nomes em negrito à esquerda, sem fios nem caixas |
| Estilo Quality Chess (treino) | duas colunas, nomes em branco numa tarja preta, legenda acima do diagrama |
| Estilo Everyman Chess | uma coluna, texto com serifa e títulos sem serifa, partida entre dois fios |
| Estilo New In Chess | duas colunas, títulos em Franklin Gothic, partida num quadro cinza arredondado |
| Estilo Gambit | Times miúdo em duas colunas bem cheias, torneio em itálico no centro |
| Estilo Thinkers Publishing | Times numa coluna, diagrama grande com a legenda à esquerda |
| Estilo Solis | Garamond em duas colunas, partida num quadro cinza com sombra grossa, legenda sem serifa |

O PDF tem número de página e, menos no Thinkers, o título do livro no alto das páginas; a capa e a folha de rosto não têm, e a contagem começa na folha de rosto. As colunas aparecem no PDF, na impressão e na prévia em **Folha impressa**; na tela e no EPUB o livro fica numa coluna só. Para o tabuleiro hachurado dos livros impressos, escolha também um diagrama em fonte (Cuernavaca, por exemplo). As fontes de texto são as do computador: sem a primeira da lista, entra a seguinte. O DOCX não usa temas. Os modelos são uma aproximação visual, sem ligação com as editoras nem uso das marcas ou das fontes delas.

**Noturno** é um tema escuro, com texto em contraste de 7:1 ou mais; o tabuleiro mantém as cores, com uma borda clara, e a impressão (PDF) sai sempre clara. Nos outros temas, a opção **Adaptar ao modo escuro do leitor** (painel Livro ▸ Aparência) faz o livro usar as cores do Noturno quando o navegador ou o leitor de e-book está em modo escuro; ela não muda a janela, que tem o próprio Ver ▸ Modo de cor. No EPUB a opção não entra, porque o CSS vai com as variáveis resolvidas. Os temas ficam em `PGN_To_HTML_2/styles/` e são aplicados sobre o CSS base. Em tela estreita (celular), o diagrama em fonte encolhe para caber.

O CSS do livro é feito sobre variáveis `--book-*` declaradas em `:root` (fundo, texto, filetes, comentários, variantes, exercícios, avisos, fontes, largura e espaçamentos). Um tema só redefine as que muda, por exemplo `:root { --book-bg: #ffffff; --book-ink: #1f2933; }`. O EPUB recebe o CSS com as variáveis já resolvidas, porque nem todo leitor de e-book as entende. CSS salvo antes continua funcionando.

## Outros recursos da janela

- **Validar PGN:** mostra lances ilegais, tags importantes ausentes e partidas sem lances no painel Problemas, sem bloquear a conversão.
- **Escolher partidas:** marca o que converter, com filtros por jogador, ECO e resultado, contagem e ordenação.
- **Análise com motor** (opcional): escolha o `stockfish.exe` e a profundidade; cada lance ganha uma avaliação. Motor ligado sem executável vira erro no campo; se o motor falhar, a conversão continua com um aviso.
- **Prévia:** navegação por partida, simulação de navegador, folha impressa e e-reader, zoom de 75% a 200%. Clicar na prévia leva à linha do HTML. Em documentos grandes, carrega uma parte e oferece o documento completo.
- **Cache de diagramas:** os diagramas clássicos são reaproveitados por posição (hash de FEN, estilo e tamanho). Ferramentas ▸ Limpar diagramas temporários apaga os arquivos em cache.
- As preferências (tema, comentários, diagramas, dados do livro, capa, motor, prévia, arquivos recentes, tamanho e posição da janela, modo de cor) ficam em `.pgn_to_html_settings.json`, na pasta de configuração do usuário.

## Testes

```powershell
python -m pytest -q
```

A configuração fica em `pyproject.toml` e `tests/conftest.py`. Camadas:

- **Comportamento:** `tests/test_*.py`, incluindo a janela Qt de verdade, offscreen.
- **Golden:** cada PGN de `tests/corpus/` é comparado com `tests/golden/`. Depois de uma mudança intencional, rode com `ATUALIZAR_GOLDEN=1` e revise o diff.
- **Propriedades:** `hypothesis`, com o número de exemplos em `PGN_PROP_EXEMPLOS`.
- **Visual:** largura em celular, contraste AA e PDF no Chromium do Qt (`tests/pagina_chromium.py`); são pulados sem Qt WebEngine.
- **Lentos:** `PGN_TESTES_LENTOS=1` roda desempenho e instalação do wheel numa venv fora do repositório.
- **Executável:** `PGN_TESTES_EXE=1` gera o executável e o testa sem Python no ambiente. Para reaproveitar um já gerado, aponte `PGN_EXE_DIR` para a pasta `PGN-To-HTML`.
- **Instalador:** `PGN_INSTALADOR=<setup.exe>` instala em silêncio numa pasta temporária (só para o usuário, sem "Abrir com"), usa o programa instalado e desinstala, conferindo que nada ficou (pula se o programa já estiver instalado). Liga também `tests/test_instalador_real.py`, que compila dois instaladores de teste (1.9.0 e a versão atual, com outro identificador, nome e ProgID) e prova "Abrir com" e a atualização por cima da versão anterior sem tocar no programa instalado. Rode de um PowerShell comum.
- **EPUB válido:** `PGN_EPUBCHECK=<caminho do epubcheck.jar>` (EPUBCheck 5.4.0, precisa de Java) valida o corpus em sete combinações, com as três fontes de diagrama; zero erros e zero advertências.

## Qualidade (ub-mode)

O projeto segue a disciplina *ub-mode*: TDD, CRAP < 10, duplicação < 0,8 e mutação ≥ 80%. As métricas vêm de três ferramentas de Uncle Bob: [crapper](https://github.com/unclebob/crapper), [dryer](https://github.com/unclebob/dryer) e [mutator](https://github.com/unclebob/mutator). Instale-as fora do repositório, num venv próprio:

```powershell
git clone https://github.com/unclebob/crapper; git clone https://github.com/unclebob/dryer; git clone https://github.com/unclebob/mutator
python -m venv .venv; .\.venv\Scripts\pip install -e .\crapper -e .\dryer -e .\mutator
```

No Windows:
- Defina `PYTHONUTF8=1`, senão a ajuda e os relatórios falham ao imprimir no console.
- O mutator cria symlinks, que exigem o Modo de Desenvolvedor. Sem ele, use uma versão do mutator que copie os arquivos quando o symlink falhar. Detalhes em `docs/engenharia/00-revalidacao-repositorio.md`.

Na raiz do repositório:

```powershell
crapper PGN_To_HTML_2                      # CRAP por função -> .metrics/crap.edn
dryer PGN_To_HTML_2                        # pares de código parecido (>= 0,82)
mutator --use-existing-coverage --test-command "python -m pytest -q -x" PGN_To_HTML_2/game_html.py
python tools/ub_summary.py                 # resumo: CRAP >= 10 no núcleo e escore de mutação
```

## Documentação

- [`docs/glossario.md`](docs/glossario.md): os termos do domínio e onde ficam no código.
- [`docs/adr/`](docs/adr/): as decisões de arquitetura e por que foram tomadas.
- [`docs/engenharia/`](docs/engenharia/): análise, especificação, roadmap e o registro de cada fase (F0 a F8).
- [`docs/historico/`](docs/historico/): planos e revisões anteriores, substituídos pela engenharia.

## Estrutura

Pacote `PGN_To_HTML_2/`:

| Módulo | Papel |
|---|---|
| `pgn_parsing.py` | Lê o PGN para o modelo, numa única passada; marcadores de comentário |
| `domain.py` | Modelo imutável do livro: `Book`, `BookEntry`, `ParsedGame`, `InvalidGame`, `MoveItem` |
| `exercise_solutions.py` | Lista de soluções no fim do livro impresso |
| `page_size.py` | Formatos de página do livro (A4 e 17 × 24 cm): medidas, margens e letra |
| `book_index.py`, `eco_names.py` | Índices de jogadores e aberturas do fim do livro; nome das aberturas por faixa de ECO |
| `game_html.py` | `GameRenderer`: do modelo aos elementos de página de cada partida |
| `page.py` | Elementos de página (cabeçalho, lances, figura, variante, exercício) e sua forma HTML |
| `converter.py` | API de conversão: `convert_pgn`, `export_book`, leitura de arquivo, filtros |
| `html_export.py`, `epub_export.py`, `docx_export.py`, `pdf_export.py` | Um exportador por formato, todos a partir do mesmo resultado |
| `qt_pdf.py` | Impressão em PDF com o Qt WebEngine, num processo filho |
| `chess_diagrams.py` | Diagramas (SVG e PNG pelo QtSvg, fontes de xadrez), fontes em `Fonts/` |
| `cli.py`, `cli_options.py` | Linha de comando: comandos e opções do livro |
| `book_project.py`, `book_build.py` | Projeto do livro (esquema e validação) e o que o programa faz sem janela: livro, capa, prévia, análise |
| `chapters.py`, `chapter_plan.py` | Capítulos: como saem no livro e de onde vêm (projeto ou PGN) |
| `auto_diagrams.py` | Escolhe os momentos decisivos que ganham diagrama |
| `pgn_edit.py`, `book_batch.py` | Ler, escolher e anotar partidas; um livro por PGN em vários processos |
| `mcp_server.py`, `ai_guide.py` | Servidor MCP e guia para a IA |
| `cover_svg.py`, `page_images.py` | Capa desenhada em SVG; páginas do PDF e folha de capas em imagem |
| `cover_base.py`, `cover.py`, `cover_styles.py`, `cover_textures.py` | Capa: medidas, cores, paletas e tipografias; catálogo de modelos e SVG; estilos novos; texturas de fundo |
| `cover_raster.py`, `cover_dialog.py`, `cover_history.py`, `cover_print.py` | Capa: PNG/PDF pelo QtSvg; editor de capas; desfazer e refazer; PDF/X-1a pelo DesignCraft (opcional) |
| `pgn_qt_window.py`, `worker.py`, `ui_messages.py` | Janela Qt, tarefas em segundo plano (uma por vez) e mensagens de resultado |
| `PGN_para_Livro_PERFEITO8.py` | Abre a janela (`main`) e é a fachada que ela usa como backend |
| `engine_analysis.py`, `pgn_validation.py`, `nags.py` | Stockfish, validação de PGN, símbolos dos NAGs |

Fora do pacote: `packaging/` (spec do PyInstaller e pontos de entrada do executável), `tools/` (geração do executável e resumo das métricas), `tests/`, `archive/` (versão Tkinter antiga, só para referência).

## Observações

- A pasta `PGN/` é tratada como dados locais e não vai para o Git. Saídas (DOCX, EPUB, PDF, diagramas, `dist/`, `build/`) também ficam fora.
- **Licença:** o código está sob a licença MIT ([LICENSE](LICENSE)). As bibliotecas e as fontes de xadrez têm licenças próprias, listadas em [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). O executável contém python-chess (GPL-3.0) e EbookLib (AGPL-3.0), e quem o distribuir precisa cumprir essas licenças. A licença das fontes de xadrez ainda não foi confirmada.
