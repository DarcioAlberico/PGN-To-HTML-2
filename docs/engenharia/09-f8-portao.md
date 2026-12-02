# F8: distribuição e documentação. Resultado e portão

Data: 2026-12-01. Ramo: `melhorias/f8`. Roadmap: [03-roadmap.md](03-roadmap.md), fase F8.

## Decisão do usuário

**Decisão 4 da spec: sim, executável para Windows**, para quem não tem Python.

## Entregas

| Item | O que mudou |
|---|---|
| 8.5 Nome das fontes | `_read_font_names` devolvia família e "nome de exibição" com regras que dependiam da ordem dos registros: um registro 1 igual ao nome do arquivo era trocado por um seguinte. O nome de exibição nunca vinha do registro 4 nas fontes reais. Agora `_read_font_family` devolve o primeiro registro 1 não vazio, ou o nome do arquivo. Testado com fontes sintéticas (cópia da Merida com a tabela `name` reescrita) |
| PNG sem Cairo | O PNG do diagrama clássico (usado no DOCX) vinha do `cairosvg`, que depende de uma DLL nativa que o pip não instala. Nesta máquina ela vinha da pasta do Tesseract-OCR. Sem ela, o programa não abria (`OSError` fora do `try`). Agora o PNG sai do QtSvg ([ADR 0005](../adr/0005-png-pelo-qtsvg.md)) |
| 8.1 Recursos do pacote (RNF-06) | `Fonts/` foi para dentro do pacote. Fontes e temas CSS vêm de `importlib.resources`: uma pasta cada, no lugar de 6 e 8 caminhos tentados (com variantes do `_MEIPASS`) |
| 8.1 Pacote instalável | `pyproject.toml` com `[project]`: dependências, extras `playwright` e `dev`, comandos `pgn-to-html` e `pgn-to-html-gui`, fontes e CSS como dados do pacote. `requirements.txt` aponta para ele; `requirements-base` e `-optional` saíram |
| 8.3 Executável | `packaging/pgn_to_html.spec` gera `dist/PGN-To-HTML` com `PGN-To-HTML.exe` (janela) e `pgn-to-html-cli.exe` (console e filho da impressão em PDF). `tools/build_exe.py` gera a pasta. [ADR 0006](../adr/0006-executavel-com-dois-programas.md) |
| 8.2 Documentação | README refeito (estava antes de F5), [glossário](../glossario.md) com os nomes reais do código e sete [ADRs](../adr/) |
| 8.4 Planos anteriores | `PLANO_MELHORIAS.md` e `FINDINGS_REVISAO_GERAL.md` foram para [`docs/historico/`](../historico/), com nota do que os substituiu. O roadmap falava em `docs/superpowers`, que não existe neste repositório |

## Medições do portão

| Critério | Meta | Resultado |
|---|---|---|
| 8.1: instalação numa venv limpa, fora do repositório | sim | `InstalledPackageTests` (`PGN_TESTES_LENTOS=1`): wheel instalado numa venv; de outra pasta, `pgn-to-html` gera HTML e EPUB Merida, DOCX com imagens e PDF; a fonte vem do pacote instalado; `pgn-to-html-gui` existe. A venv reaproveita os pacotes do Python (`--system-site-packages`) para não baixar o PySide6 de novo; o programa entra só pelo wheel |
| 8.3: o executável converte o corpus numa máquina sem Python | sim | `ExecutableTests` (`PGN_TESTES_EXE=1`), com PATH só das pastas do Windows, sem variáveis `PYTHON*`, de uma pasta fora do repositório: `pgn-to-html-cli.exe` converte o corpus inteiro (21 PGNs, com as partidas inválidas de propósito) em HTML, EPUB, DOCX e PDF; `PGN-To-HTML.exe` abre e fica aberto. Rodado com o executável gerado do último commit |
| Tamanho do executável | — | **543 MB** (era 625 MB): sem numpy e só com as traduções pt-BR e en-US. Cerca de 300 MB são o Chromium do Qt WebEngine (preview e PDF). Geração em cerca de 2 minutos |
| CRAP ≥ 10 no núcleo | — | **2** (eram 4 em F6): saíram `_read_font_names` (12,3) e `get_diagram_font_specs` (10,3). Restam `analyze_game` e `validate_pgn` (CC 15, cobertura alta) |
| Duplicação (dryer) | — | **0 pares** |
| Mutação nos módulos mudados | ≥ 80% | `html_export` **100%**, `qt_pdf` **100%**, `chess_diagrams` **92,9%** (veja abaixo) |
| ruff F/E9 | — | **0** |
| Testes | — | **243 passed** com os lentos e o executável (`PGN_TESTES_LENTOS=1`, `PGN_TESTES_EXE=1`); **237 passed, 6 skipped** sem eles, também num checkout limpo (`git archive` do HEAD) |

### Mutação

O mutator mediu o `chess_diagrams` inteiro (o arquivo mudou bastante). As funções de F8 (`_read_font_family`, `_iter_font_search_dirs`, `generate_png`) não deixaram sobreviventes. Dos 7 sobreviventes:

- `_display_name_from_path`: `len(stem) > 5` repetia o `if suffix` seguinte. Saiu.
- Os outros 6 são do desenho Merida, anteriores a F8, e equivalentes: `(linha + coluna) % 2` e `(linha - coluna) % 2` têm a mesma paridade; a cor da caneta 0→1 não se vê; a largura da imagem no fallback do Pillow não tem teste de tamanho.

"Não cobertos" que sobram: ramos de `_font_has_required_chars` sem fontTools ou com arquivo ilegível, e linhas de continuação de chamadas em várias linhas (a cobertura só registra a primeira linha da instrução).

## O que não foi coberto

- **Máquina realmente sem Python.** O teste tira o Python do ambiente (PATH e variáveis), mas roda numa máquina que tem Python instalado. Os binários do executável vêm da pasta dele (`_internal`); uma DLL do sistema que faltasse noutra máquina não apareceria aqui. Vale testar uma vez num Windows limpo.
- **Janela do executável.** O teste confirma que ela abre e não fecha sozinha (offscreen), não que cada botão funcione. Os botões são os mesmos testados em `test_qt_app.py`.
- **Instalação com download das dependências.** A venv do teste reaproveita os pacotes já instalados.

## Pendências

- **Licença.** O repositório não tem arquivo de licença, e o `pyproject` não declara uma. É uma decisão do dono do projeto.
- **Executável sem assinatura.** O Windows SmartScreen pode avisar na primeira execução.
- **`[%diag]` aparece como texto** no livro, sem diagrama ([ADR 0007](../adr/0007-marcadores-de-diagrama.md)). Depende da decisão 3.
- **Herdadas:** 1,2 s para pôr 10 mil partidas no editor (M25); `convert_pgn(output_dir=".")` como padrão da API; botões Lichess/Chess.com impressos no PDF; diálogo de opções só com o título (6.6); DOCX sem texto alternativo nas figuras.
