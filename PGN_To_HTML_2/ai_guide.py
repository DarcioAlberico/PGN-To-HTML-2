# -*- coding: utf-8 -*-
"""Guia para a IA que usa o programa: comando `guia` e instrucoes do servidor MCP."""

INSTRUCTIONS = """\
PGN To HTML 2 transforma partidas de xadrez (PGN) em livro: PDF, EPUB, HTML e DOCX, com capa e diagramação.

O livro é um arquivo de projeto (JSON). Caminhos relativos valem a partir da pasta dele. Roteiro:
1. analisar_pgn: partidas, problemas e título e autor sugeridos. Confirme título e autor com o usuário se o PGN não os traz.
   ler_partida mostra até oito partidas inteiras por chamada; escolher_partidas junta e separa partidas num PGN novo.
2. salvar_projeto: cria o projeto; chamadas seguintes mudam só os campos enviados.
3. comparar_capas: várias capas lado a lado. Escolha uma e refine com capa (cores, fonte, textura, posição).
4. ver_diagramas: confira numa imagem só todos os diagramas do livro.
5. previa: olhe as páginas (game mostra uma partida; duas ou três bastam) e ajuste layout (tema, variáveis, CSS). Repita até ficar bom.
6. gerar_livro: grava os arquivos de output.
Sempre olhe a imagem devolvida e os "warnings" (contraste baixo, texto fora da folha, opção ignorada) antes de seguir.
Não invente dados do livro: subtítulo, editora, ISBN, sinopse e legendas só entram se o usuário deu ou o PGN traz.
Os ids de temas, estilos, paletas, tipografias, texturas e variáveis estão em opcoes: não invente nomes.
"""

DESIGN = """\
# Capa

Modelo do catálogo: cover.template = "estilo.paleta.tipografia" (só o estilo também vale; "auto" sorteia um pelo título). Por cima dele:
bg, fg, accent (#RRGGBB), title_font, title_scale (0.5 a 1.6), align, texture; position (FEN) nos estilos com
diagrama; image, overlay, focus_x e focus_y nos estilos de foto. A capa exige título e autor.

Desenho próprio: cover.svg com um SVG de viewBox="0 0 1200 1697" (A4, y para baixo). Margem segura: 100 dos
lados, 70 em cima e embaixo. Elementos aceitos: g, defs, rect, circle, ellipse, line, polyline, polygon, path,
text, image, use, linearGradient, radialGradient, stop. Não há filter, mask, clipPath, style nem tspan.
Os textos do livro entram por {title}, {subtitle}, {author} e {publisher}. Atalhos:

- <text-box x="100" y="140" width="1000" height="420" size="140" max-lines="3" align="center" valign="top"
  font-family="Georgia" font-weight="700" fill="#F4EBD0">{title}</text-box>
  quebra as linhas e diminui a letra até caber. Também: min-size, line-height, uppercase="true", letter-spacing,
  font-style. y é o topo da caixa (em <text>, y é a linha de base). Texto vazio some.
- <chess-piece piece="N" x="300" y="600" size="600" fill="#C9A227" detail="#14213D"/>
  silhueta em duas cores; sem fill, a peça normal de diagrama (maiúscula branca, minúscula preta).
- <chess-board fen="..." x="200" y="600" size="800" light="#E5D3A1" dark="#8C6D3F"/>
- <image href="@image" x="0" y="0" width="1200" height="900"/> recorta a imagem de cover.image.

Exemplo:
<svg viewBox="0 0 1200 1697"><rect width="1200" height="1697" fill="#14213D"/>
<circle cx="600" cy="1000" r="380" fill="#C9A227"/>
<chess-piece piece="N" x="330" y="710" size="540" fill="#14213D" detail="#C9A227"/>
<text-box x="100" y="120" width="1000" height="420" size="150" max-lines="3" align="center" valign="middle"
 font-family="Georgia" font-weight="700" fill="#F4EBD0">{title}</text-box>
<text-box x="100" y="1470" width="1000" size="60" max-lines="1" align="center" fill="#F4EBD0">{author}</text-box></svg>

Para gráfica: full (contracapa, lombada e capa; use back_text, isbn, pages e paper) e print_ready (PDF/X-1a em
CMYK com sangria; precisa do DesignCraft instalado).

# Diagramação

layout.theme e layout.comments escolhem a base. layout.variables muda os valores do tema sem escrever CSS:
{"accent": "#7A1F1F", "font-body": "Garamond, serif", "size": "110%", "leading": "1.5"}. Os temas publisher-*
aceitam columns, column-gap, print-size e diagram-size (página impressa). layout.css soma regras próprias.
Seletores úteis: .book-title h1, .toc, .headers, .game-title, p.mainline, p.comment, p.variant, .cmt, .diagram,
.diagram-caption, .exercise, footer. Regras só do papel vão em @media print. Leitor de EPUB antigo ignora CSS
complexo; o DOCX não usa tema nem CSS. Texto corrido pede contraste de 4,5:1 ou mais.

book.index ("players", "openings" ou "both") põe índices de jogadores e de aberturas no fim do livro: útil a partir
de umas dez partidas.

book.page_size: "17x24" dá a página de livro de xadrez impresso (17 x 24 cm) no PDF e no DOCX, com a letra e a margem
ajustadas; combina com os temas publisher-*. "a4" é o padrão. Vale também para a capa em PDF e para a capa
completa (full), que fica no mesmo tamanho do miolo.

# Capítulos

content.chapters_by usa os capítulos que o PGN já indica. "titles": as entradas sem lances (Prefácio, Capítulo 1) viram
capítulos com o texto delas, em vez de partidas vazias; use quando analisar_pgn traz suggested_chapters_by. "white",
"event", "year" e "opening" abrem um capítulo a cada mudança: ordene as partidas antes (escolher_partidas).
content.chapters escreve os seus: [{"title": "Finais de torre", "text": "Um parágrafo.\n\nOutro.", "before": 5}]. before é
a partida que abre o capítulo; sem ele, o capítulo fecha o livro. Os capítulos entram no sumário e nos marcadores do PDF.
O texto sai como se fosse do autor: só com o conteúdo que o usuário deu ou aprovou.

# Diagramas, comentários e exercícios nos lances

content.auto_diagrams = N põe até N diagramas por partida onde o anotador marcou os momentos decisivos: comece por aí
num livro com muitas partidas, veja o resultado em ver_diagramas e acerte com content.notes o que faltar.

content.notes soma ao livro sem mudar o PGN. Leia a partida (ler_partida) e aponte o lance:
[{"game": 1, "move": "17...", "diagram": true, "comment": "As pretas ameaçam mate."},
 {"game": 2, "move": "23", "exercise": "Como as brancas ganham?"}]
"17" é o lance das brancas, "17..." o das pretas, "0" a posição inicial; sem move, a posição final. Ponha diagrama nos
momentos decisivos (dois a quatro por partida), onde o leitor sem tabuleiro se perderia. Não escreva análise de que não
tem certeza: o comentário sai no livro como se fosse do autor, então combine o texto com o usuário. Ao mudar uma nota,
mande a lista inteira.
"""

COMMAND_LINE = """\
# Pela linha de comando (sem MCP)

pgn-to-html analisar partidas.pgn --json
pgn-to-html projeto novo partidas.pgn -o livro.json --title "Título" --author "Autor" --theme publisher-quality
pgn-to-html capas --category pecas --sheet capas.png          # compara capas numa imagem
pgn-to-html capa livro.json -o capa.png --cover cavalo.marinho.elegante
pgn-to-html previa livro.json -o previa --pages 1-3           # páginas em PNG
pgn-to-html converter livro.json                              # grava o que está em output
pgn-to-html ler partidas.pgn --game 3                         # uma partida, com comentários
pgn-to-html partidas a.pgn b.pgn -o novo.pgn --unique --sort data
pgn-to-html lote pasta -o livros --format pdf --cover auto    # um livro por PGN

Todo comando aceita --json: o resultado sai em stdout como um objeto com "ok"; em erro, {"ok": false, "error": ...}.
Código de saída: 0 sem avisos, 2 com avisos (o arquivo é gravado), 1 em erro. `projeto esquema` mostra o JSON
Schema do projeto e `opcoes --json` lista tudo o que se pode escolher.
"""


def full_guide():
    return f"{INSTRUCTIONS}\n{DESIGN}\n{COMMAND_LINE}"
