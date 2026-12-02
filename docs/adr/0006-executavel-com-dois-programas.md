# 0006. Executável PyInstaller com dois programas na mesma pasta

**Status:** aceita (F8, 2026-12-01; decisão 4 da spec, respondida pelo usuário). Registro: [09-f8-portao.md](../engenharia/09-f8-portao.md).

## Contexto

Há quem precise usar o programa sem ter Python. Um programa de janela no Windows (sem console) não tem `stdout` nem `stderr`, então não serve para a linha de comando nem para relatar o erro da impressão em PDF. Dentro do executável, `sys.executable` é o próprio programa, e não há arquivo `.py` para o filho da impressão rodar.

## Decisão

`packaging/pgn_to_html.spec` gera a pasta `dist/PGN-To-HTML` com dois programas que dividem as mesmas bibliotecas:

- `PGN-To-HTML.exe`: a janela, sem console.
- `pgn-to-html-cli.exe`: a linha de comando, e também o filho da impressão (`--imprimir-pdf`, tratado por `qt_pdf.dispatch`).

O nome do segundo leva `-cli`: o Windows não distingue maiúsculas, e `pgn-to-html.exe` seria o mesmo arquivo que `PGN-To-HTML.exe`. Pasta, e não arquivo único, para não descompactar 500 MB a cada execução. Fontes e CSS entram como dados do pacote ([importlib.resources](../engenharia/09-f8-portao.md)). Ficam de fora o numpy (que não é usado) e as traduções do Qt e do Chromium, menos pt-BR e en-US.

## Consequências

- Cerca de 540 MB, quase todo o Chromium do Qt WebEngine (preview e PDF). Não dá para tirá-lo sem perder essas duas funções.
- A geração leva cerca de 2 minutos (`python tools/build_exe.py`). O teste `ExecutableTests` (`PGN_TESTES_EXE=1`) converte o corpus sem Python no ambiente.
- O executável não é assinado: o Windows SmartScreen pode avisar na primeira execução.
