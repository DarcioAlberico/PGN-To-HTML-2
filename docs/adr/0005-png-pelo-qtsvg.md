# 0005. PNG do diagrama clássico pelo QtSvg, sem Cairo

**Status:** aceita (F8, 2026-12-01). Registro: [09-f8-portao.md](../engenharia/09-f8-portao.md).

## Contexto

O diagrama clássico é um SVG do `chess.svg`. O DOCX não aceita SVG, então o programa gerava um PNG com o `cairosvg`, que depende de uma DLL nativa do Cairo que o pip não instala. Na máquina de desenvolvimento, a DLL vinha por acaso da pasta do Tesseract-OCR no PATH. Sem ela, `import cairosvg` levantava `OSError` (o programa não abria, porque o `try` só pegava `ImportError`), e o fallback do Pillow nunca conseguiu ler SVG.

## Decisão

`chess_diagrams.generate_png` desenha o SVG com `QSvgRenderer` numa `QImage`. Não precisa de `QApplication`, e o PySide6 já é dependência. O `cairosvg` saiu das dependências.

## Consequências

- Uma dependência a menos, e nenhuma DLL fora do pacote: o executável ([0006](0006-executavel-com-dois-programas.md)) funciona em qualquer Windows.
- Imagem igual à do Cairo: lado a lado, só o antialiasing das bordas muda (3,7% dos pixels). 0,03 s por tabuleiro.
