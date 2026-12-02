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

Os ícones em `PGN_To_HTML_2/icons/` são do **Lucide** (lucide-static 1.86.0, lucide.dev), licença **ISC**: "Copyright (c) 2026 Lucide Icons and Contributors". Cinco deles (`download`, `external-link`, `chevron-down`, `chevron-up`, `check`) derivam do projeto Feather, licença **MIT**: "Copyright (c) 2013-present Cole Bemis". O texto completo das duas licenças está em `PGN_To_HTML_2/icons/LICENSE-lucide.txt`, que acompanha os ícones no pacote e no executável. As duas licenças permitem redistribuir e modificar (o programa troca a cor do traço) desde que o aviso acompanhe.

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

| Arquivo | O que o arquivo diz |
|---|---|
| `ChessMerida.ttf` | Nenhum aviso de copyright ou licença na tabela `name` |
| `ChessLeipzig.ttf` | Nenhum aviso de copyright ou licença na tabela `name` |
| `ChessAdventurer.ttf` | "© 2000 by M@rroquin Design - Mexico. All rights reserved." |
| `SkakNew.otf` (figurinos dos lances) | "Copyright (c) Ulrich Dirr 2003, former designs by Piet Tutelaers, Torben Hoffmann, Dirk Bächle. All rights reserved." O pacote `skaknew` do CTAN (ctan.org/pkg/skaknew, mantido por Ulrich Dirr) declara a licença LaTeX Project Public License 1.2 (LPPL 1.2). |

A `SkakNew.otf` tem licença conhecida (LPPL 1.2, pelo CTAN). Os termos de redistribuição das outras três fontes não foram confirmados. Antes de distribuir o repositório ou o executável com elas, confirme a licença com o autor, ou troque por fontes com licença conhecida.
