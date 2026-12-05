# Pendências depois de F8. Resultado e portão

Data: 2026-12-02. Ramo: `melhorias/pendencias`. Itens que ficaram abertos nos registros de F5, F6 e F8.

## Decisões do usuário

| Pergunta | Decisão |
|---|---|
| `[%diag]` (decisão 3 da spec) | **Sinônimo de `#diagram`**; `flip` é aceito e ignorado ([ADR 0007](../adr/0007-marcadores-de-diagrama.md)) |
| Botões Lichess/Chess.com na impressão | **Escondidos** na impressão (PDF e navegador); continuam no HTML, EPUB e DOCX |
| Licença | **MIT** para o código ([LICENSE](../../LICENSE)) |

## Entregas

| Item | O que mudou |
|---|---|
| `[%diag]` | Antes aparecia como texto no livro. Agora desenha o diagrama, como `#diagram`, `[%diagram]` e `[#]` |
| Botões fora da impressão | `@media print` nas regras de layout que todo tema recebe |
| Licença e avisos de terceiros | `LICENSE` (MIT), `license = "MIT"` no `pyproject`, e [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md) com a licença de cada biblioteca (lida dos metadados) e o que cada fonte diz de si. Os dois arquivos vão no wheel e no executável |
| DOCX com texto alternativo (RNF-09) | A figura do diagrama tem `descr` igual ao `alt` do HTML (`chess_diagrams.diagram_label`, um lugar só) |
| `convert_pgn` exige a pasta | Sem o padrão `"."`, que deixava `Diagrams/` na pasta corrente. Todos os chamadores do programa já passavam a pasta; 54 chamadas dos testes não, e enchiam a raiz do repositório |
| Opções do livro (6.6, M39) | `models.BookInfo` (título, autor, rodapé) vai inteiro para os quatro formatos; antes o título ia solto, e o DOCX não o recebia. Limite do comentário em linha na conversão. Janela: linha com Autor, Rodapé e "Comentário em linha até N caracteres", nas preferências. Linha de comando: `--author`, `--footer`, `--inline-limit`, e o PDF passou a receber título e `--no-timestamp` |
| Editor com 10 mil partidas (M25) | Medido por etapa: 1,4 s dos 1,5 s eram o realce de sintaxe. Acima de 1 milhão de caracteres (umas 2.500 partidas) o HTML vai para o editor sem cores: **1,64 s → 0,23 s** |
| Realce do editor (achado) | Os padrões do realce eram strings cruas com barra dupla: só o primeiro caractere da tag era colorido, nenhum atributo, e o CSS nunca. Corrigido, com teste |

## O que precisa da sua atenção

- **O executável contém código GPL e AGPL.** python-chess é GPL-3.0+ e EbookLib (EPUB) é AGPL-3.0+. O código do repositório pode ser MIT, mas quem distribuir o executável precisa cumprir essas licenças (oferecer o código-fonte e incluir os textos). Está explicado em `THIRD_PARTY_NOTICES.md`.
- **As fontes de xadrez não são do projeto.** `ChessAdventurer.ttf` diz "© 2000 by M@rroquin Design - Mexico. All rights reserved."; Merida e Leipzig não trazem licença no arquivo. A licença MIT não as cobre, e os termos de redistribuição não foram confirmados.

## Medições do portão

| Critério | Resultado |
|---|---|
| CRAP ≥ 10 no núcleo | **2** (`analyze_game`, `validate_pgn`, os mesmos de F8). `write_docx_file` chegou a 10,0 com as opções do livro e foi dividida |
| Duplicação (dryer) | **0 pares** |
| Mutação nos módulos mudados | `html_export`, `docx_export`, `epub_export`, `cli` **100%**; `converter` **98,4%**; `pgn_parsing` **98%**; `models` e `pdf_export` com 1 sobrevivente cada, mortos por testes novos (veja abaixo) |
| ruff F/E9 | **0** |
| Testes | **268 passed** com os lentos e o executável refeito (que agora leva `LICENSE` e `THIRD_PARTY_NOTICES.md`); **261 passed, 7 skipped** sem eles, também num checkout limpo, que termina sem `Diagrams/` na raiz |

### Sobreviventes

- `models.MoveAnalysis.display_score`: `value > 0` trocado por `>= 0` sobrevivia; nenhum teste tinha avaliação exatamente zero (sairia "+0.00"). Teste novo, visto falhando com o mutante aplicado à mão.
- `pdf_export.write_pdf_file`: o padrão `timestamp=True` sobrevivia; nenhum teste olhava a data no PDF. Teste novo, idem.
- `pgn_parsing` (`in_variation = False` em `begin_game`) e `converter.infer_fen_from_html_cursor` (`cursor_offset or 0` por `or 1`, mesmo diagrama no cursor 0 ou 1): anteriores a esta rodada e sem efeito observável.

## Pendências

- ~~**Fontes de xadrez:** confirmar a licença ou trocar por fontes com licença conhecida.~~ Resolvida em 2026-12-04: trocadas pelas de Sam Trenholme (Unlicense ou BSD0); veja [11-fontes-de-xadrez.md](11-fontes-de-xadrez.md).
- **Executável sem assinatura** (SmartScreen).
- ~~**DOCX em estilo Merida:** o diagrama é texto na fonte de xadrez, sem texto alternativo possível.~~ Resolvida em 2026-12-04 (veja abaixo).
- **Máquina sem Python:** reduzida em 2026-12-04 (veja abaixo). Falta abrir o `.exe` numa máquina limpa de verdade; esta não tem o Windows Sandbox.
- ~~**Instalador: "Abrir com" e atualização sem teste real.**~~ Resolvida em 2026-12-05 (veja o fim).
- **Leitor de tela (NVDA, Narrador) e teste de uso com pessoas:** precisam de gente.

## 2026-12-04: Merida no DOCX e DLLs do executável

| Item | O que mudou | Como foi provado |
|---|---|---|
| DOCX em estilo Merida | O diagrama em fonte vai numa tabela 1×1 sem bordas, centrada. Parágrafo não tem texto alternativo no Word; tabela tem (`w:tblCaption` e `w:tblDescription`, em Propriedades da tabela ▸ Texto Alt). Título = o `alt` do HTML; descrição = o mesmo texto seguido da posição em texto, igual à imagem do estilo clássico. O desenho em PNG de reserva também ganhou a descrição | `test_font_diagram_table_has_alt_text`, que falha sem a mudança. Aberto no Word: `Title` e `Descr` lidos de cada tabela, sem bordas, centrada, 10 linhas (o tabuleiro não quebra). Os três golden `.merida.docx.txt` mudam só pela linha `[tabela] alt=…` e pelos dois espaços que marcam o parágrafo dentro da tabela; o parágrafo é o mesmo |
| Máquina sem Python | Tirar o Python do `PATH` não prova o que falta numa máquina limpa, porque o `System32` daqui tem o que o Visual C++ e o Python instalaram. `test_every_dll_is_bundled_or_part_of_windows` lê a tabela de importação (e a adiada) dos 416 `.exe`, `.dll` e `.pyd` do executável e exige que cada DLL esteja onde o Windows a procura dentro do pacote (a pasta do binário, `_internal`, a pasta do executável e, para os binários do PySide6, as pastas que ele registra) ou seja do próprio Windows, e nunca do Visual C++ ou do Python vindos de fora | Passa no executável atual. Escondendo `_internal/VCRUNTIME140.dll`, falha e aponta `libcrypto-3.dll` e os outros que a usam (a cópia do PySide6 não vale para eles, que carregam antes) |

## 2026-12-05: instalador em "Abrir com" e atualização

`tests/test_instalador_real.py` (com `PGN_INSTALADOR`, do PowerShell) compila dois instaladores do executável de `dist/` com o mesmo `.iss`, trocando só `AppIdGuid`, `AppName`, `ProgId` e a compressão. O programa instalado nesta máquina (pelo usuário, com "Abrir com") ficou intocado: a mesma entrada de desinstalação, o mesmo atalho e o mesmo `PGNToHTML.pgn` antes e depois.

| Item | Como foi provado |
|---|---|
| "Abrir com" | Instalado com a tarefa `openwith`: `Software\Classes\<ProgID>\shell\open\command` é `"<pasta>\PGN-To-HTML.exe" "%1"`, o ícone aponta para o executável, e `.pgn\OpenWithProgids` ganha o ProgID. O programa padrão do `.pgn` e os outros da lista ficam iguais. O comando registrado, rodado como o Windows roda, abre a janela com o título `abrir-com teste.pgn — …`. Desinstalado, o ProgID e o valor saem, e a associação do usuário é a de antes |
| Atualização | Instala a 1.9.0 com "Abrir com" e põe um arquivo em `_internal` que só ela teria. A versão atual, sem `/DIR` nem `/TASKS`, acha a mesma pasta e as mesmas escolhas; a entrada de desinstalação passa a 2.0.0; o arquivo antigo some (`InstallDelete`); fica um desinstalador só (`unins000`); o programa atualizado converte um PGN |
| Achado | Ao tornar o `AppId` configurável, faltou a `}` final: a entrada de desinstalação saía como `{GUID_is1`, e a versão seguinte não acharia a anterior. Só o teste de atualização pegou; agora toda instalação do teste confere o nome da entrada |
| Achado fora do instalador | Rodando os testes do PowerShell, o erro da impressão em PDF chegava como "nÃ£o conseguiu abrir": o filho escrevia em UTF-8 e a janela lia em cp1252. O filho escreve os bytes em UTF-8 e o pai lê em UTF-8; teste novo força `PYTHONIOENCODING` em utf-8 e em cp1252 no filho e falha sem a correção |
