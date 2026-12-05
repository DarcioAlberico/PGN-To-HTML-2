# Avisos de terceiros

O código deste repositório está sob a licença MIT ([LICENSE](LICENSE)). Ela **não** cobre as bibliotecas e fontes abaixo, que têm licenças próprias.

## Bibliotecas

Licenças lidas dos metadados dos pacotes instalados (2026-12-02).

| Pacote | Versão usada | Licença | Uso |
|---|---|---|---|
| python-chess (`chess`) | 1.11.2 | GPL-3.0-or-later | Leitura do PGN, tabuleiros, SVG |
| PySide6 / shiboken6 (Qt) | 6.11.1 | LGPL-3.0-only (ou GPL-2.0/3.0) | Janela, preview, PNG (QtSvg), PDF (Qt WebEngine/Chromium) |
| EbookLib | 0.20 | AGPL-3.0-or-later | Exportação EPUB |
| python-docx | 1.2.0 | MIT | Exportação DOCX |
| Pillow | 12.0.0 | MIT-CMU | Imagens |
| fontTools | 4.63.0 | MIT | Leitura das fontes de xadrez |
| pypdf | 7.2.0 | BSD-3-Clause | Junta a página da capa ao PDF do livro |
| lxml (dependência do python-docx e do EbookLib) | 6.0.2 | BSD-3-Clause | XML |

### O que isso significa para o executável

O executável (`dist/PGN-To-HTML`) contém essas bibliotecas. Distribuir o executável é distribuir uma obra combinada com python-chess (GPL-3.0) e EbookLib (AGPL-3.0); quem distribuir precisa cumprir essas licenças: oferecer o código-fonte correspondente (este repositório e o das bibliotecas) e incluir os textos das licenças. O PySide6 é LGPL-3.0: o executável usa as bibliotecas do Qt como arquivos separados na pasta `_internal`, que podem ser trocados.

O código-fonte deste repositório, usado separadamente, continua MIT.

## Ícones

**Ícones do programa** (`programa.ico`: executável, janela, atalhos e instalador; `arquivo-pgn.ico`: arquivos `.pgn`) são deste projeto, gerados por `tools/make_icons.py` e cobertos pela licença MIT dele. O cavalo é o glyph da fonte **ChessCuernavaca** (Sam Trenholme, Unlicense ou BSD0, veja abaixo); o texto "PGN" usa a fonte embutida do Pillow (**Aileron**, de Sora Sagano, CC0 1.0). As duas permitem usar e modificar sem atribuição.

Os demais ícones em `PGN_To_HTML_2/icons/` (SVG) são do **Lucide** (lucide-static 1.86.0, lucide.dev), licença **ISC**: "Copyright (c) 2026 Lucide Icons and Contributors". Cinco deles (`download`, `external-link`, `chevron-down`, `chevron-up`, `check`) derivam do projeto Feather, licença **MIT**: "Copyright (c) 2013-present Cole Bemis". O texto completo das duas licenças está em `PGN_To_HTML_2/icons/LICENSE-lucide.txt`, que acompanha os ícones no pacote e no executável. As duas licenças permitem redistribuir e modificar (o programa troca a cor do traço) desde que o aviso acompanhe.

| Ícone | Uso |
|---|---|
| `panel-left` | Dados do livro (barra, janela estreita) |
| `folder-open` | Abrir PGN |
| `play` | Gerar livro |
| `circle-stop` | Cancelar |
| `download` | Exportar |
| `external-link` | Abrir no navegador |
| `chevron-down`, `chevron-up`, `check` | Setas de listas e números, visto das caixas de seleção |

## Fontes de xadrez

As fontes em `PGN_To_HTML_2/Fonts/` **não** são deste projeto e **não** estão sob a licença MIT.

| Arquivo | Autor | Licença |
|---|---|---|
| `ChessCuernavaca.ttf` (padrão dos diagramas em fonte) | Sam Trenholme, 2022 | Unlicense ou BSD0, à escolha, sem exigir atribuição ([`ChessGraphics-COPYING.md`](PGN_To_HTML_2/Fonts/ChessGraphics-COPYING.md), do repositório [samboy/ChessGraphics](https://github.com/samboy/ChessGraphics), commit `404a316`). Na fonte: "Piece shapes mostly based on public domain graphics at Wikimedia. Donated to the public domain 2022 by Sam Trenholme". O README do autor diz que algumas peças derivam da fonte Skak e que, mesmo assim, a licença dela não se aplicaria; se se aplicasse, seria a LPPL, a mesma da `SkakNew.otf` |
| `ChessTepoztlan.ttf` | Sam Trenholme, 2022 | Idem. Na fonte: "Donated to the public domain 2022 by Sam Trenholme" |
| `ChessJiutepec.ttf` | Sam Trenholme, 2022 | Idem. Na fonte: "Piece shapes come from the public domain font Quivira" |
| `SkakNew.otf` (figurinos dos lances) | Ulrich Dirr, 2003 | "Copyright (c) Ulrich Dirr 2003, former designs by Piet Tutelaers, Torben Hoffmann, Dirk Bächle. All rights reserved." O pacote `skaknew` do CTAN (ctan.org/pkg/skaknew, mantido por Ulrich Dirr) declara a LaTeX Project Public License 1.2 (LPPL 1.2) |

**Modificação nossa** (permitida pela Unlicense e pela BSD0): nas três fontes de Sam Trenholme, `OS/2.sTypoLineGap` passou de 500 para 0. As fontes ligam `USE_TYPO_METRICS`, e com o espaço entre linhas o Word separava as fileiras do tabuleiro em 1,5 em. Os desenhos, os nomes e o resto das tabelas não mudaram. SHA-256 dos arquivos de origem: ChessCuernavaca `10192b87…cf4de`, ChessTepoztlan `1024b334…de0d8`, ChessJiutepec `b6c8b85d…0b244`.

O `ChessGraphics-COPYING.md` avisa que os termos podem não valer onde a lei protege o desenho de fontes. A pesquisa e as alternativas descartadas estão em [docs/engenharia/11-fontes-de-xadrez.md](docs/engenharia/11-fontes-de-xadrez.md).

Até 2026-12-04, o pacote trazia `ChessMerida.ttf`, `ChessLeipzig.ttf` e `ChessAdventurer.ttf` (Armando Hernández Marroquín), descritas só como "freeware", sem termos de redistribuição. Elas saíram. Quem tiver uma delas pode pô-la na pasta `Fonts/` para uso próprio, e o programa a usa (estilo `font:<arquivo>`). Mas não distribua o executável gerado com ela.

### Fonte de figurinos só local: `SemFign.TTF`

O programa prefere a `SemFign.TTF` (família SemFig) para os figurinos quando ela está em `PGN_To_HTML_2/Fonts/`. O arquivo diz apenas "Generated by Fontographer 4.1", sem autor nem licença, por isso ele **não** está no repositório (`.gitignore`). Sem ela, vale a `SkakNew.otf`. Desde 2026-12-04 ela também fica fora do executável e do wheel: os dois levam só as fontes listadas uma a uma no `pyproject.toml`, e o build avisa quando deixa uma de fora.

Fora a `SemFign.TTF`, que não vai no repositório, todas as fontes do pacote têm licença conhecida.
