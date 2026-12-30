# Interface Gráfica: especificação

Data: 2026-12-02. Estado: **proposta para aprovação, versão 2** (depois de 5 revisões; cada mudança cita o achado `Rn-xx` que a motivou, registrado em [03-revisoes.md](03-revisoes.md)). Execução: [02-roadmap.md](02-roadmap.md). Spec do produto: [../engenharia/02-spec.md](../engenharia/02-spec.md).

Escopo: **o programa inteiro**, nas duas superfícies que o usuário vê:

1. **A janela** (`PGN_To_HTML_2/pgn_qt_window.py`, PySide6 6.11): onde se cola o PGN, se escolhe o tema e se exporta.
2. **O livro gerado** (`html_export.CSS`, `styles/*.css`, `page.py`, `chess_diagrams.py`, `epub_export.py`): o que o leitor vê no navegador, no EPUB e no PDF.

A linha de comando (`cli.py`) fica de fora, salvo onde compartilha textos ou opções com a janela.

---

## 1. Objetivo

Fazer o caminho principal (**abrir → gerar → exportar**) ser óbvio na primeira vez e rápido na centésima, numa janela que caiba num notebook comum, que funcione só com o teclado e com leitor de tela, que siga o modo de cor do Windows e **em que ninguém perca trabalho**. O livro gerado ganha folha de rosto, títulos de verdade, descrição dos diagramas para quem não vê e temas feitos sobre um conjunto único de variáveis.

Prioridade herdada da spec do produto: **fidelidade > clareza > aparência > velocidade**. Nenhuma mudança visual altera os lances, comentários e NAGs do livro.

### Princípios de design

| # | Princípio | Consequência prática |
|---|---|---|
| P1 | **Uma ação principal por tela** | Só "Gerar livro" tem a cor de destaque. O resto é neutro |
| P2 | **Mostrar o estado, não interromper** | Progresso, avisos e "prévia desatualizada" ficam na janela; caixa modal só para confirmar perda de trabalho ou para erro que impede a ação |
| P3 | **Ninguém perde trabalho** | Nenhuma ação apaga PGN, HTML ou CSS editados sem pergunta; gerar e cancelar preservam o livro anterior |
| P4 | **O teclado chega a tudo** | Toda ação está num menu com mnemônico; as frequentes têm atalho; regiões alcançáveis por F6 e Ctrl+1…4 |
| P5 | **Um lugar para cada valor** | Cores, espaços e fontes vêm de tokens (`ui_theme.py` na janela, variáveis `--book-*` no livro); ações vêm de uma tabela (`ui_actions.py`) |
| P6 | **Português claro e consistente** | Um termo para cada coisa (glossário do §8); verbos nos botões; caixa de sentença; sem "!" |

### Não-objetivos

- Trocar o Qt por uma interface web ou outro toolkit.
- Mudar o conversor ou o modelo além das duas exceções registradas: **posição de cada partida no texto PGN** (UI-RF-05) e **assinatura de `diagram_label`** (UI-RF-24). (R3-03, R2-11)
- Tradução para outros idiomas. Os textos novos passam por uma função `tr()` única em `ui_messages.py` para não fechar a porta, mas nenhum `.ts` é gerado. (R3-04: `self.tr` não existe fora de `QObject`)
- Editor visual WYSIWYG. A edição continua no PGN, HTML e CSS.
- Aplicativo para celular. O **livro** é que precisa funcionar no celular.
- Marcadores (contorno) no PDF: o `printToPdf` do Qt WebEngine 6.11 não os gera, nem com `--generate-pdf-document-outline` (verificado, R3-10). Fica como limitação; pós-processamento é a decisão D8.

## 2. Quem usa e para quê

| Perfil | Tarefa principal | O que mais atrapalha hoje |
|---|---|---|
| **Autor/professor** que monta apostilas | Colar dezenas de partidas comentadas, escolher tema, exportar PDF e DOCX | 11 botões coloridos de mesmo peso; avisos em caixa modal que some; opções esquecidas entre sessões |
| **Jogador** que quer imprimir as próprias partidas | Abrir um `.pgn`, exportar PDF | Não sabe por onde começar; a janela é maior que a tela do notebook |
| **Editor caprichoso** | Ajustar CSS, inserir diagramas à mão, revisar o HTML, corrigir o PGN | Editor de HTML em fonte serifada; reprocessar e trocar de tema apagam edições sem aviso; edições do HTML não chegam ao PDF; não há como salvar o PGN corrigido |

Tarefas de referência (testes de uso do G6 e roteiro com leitor de tela): **T1** abrir um PGN e exportar o PDF; **T2** escolher só as partidas de um jogador; **T3** achar a partida com erro, corrigir e salvar o PGN; **T4** comparar temas na prévia; **T5** inserir um diagrama depois de um lance e exportar.

## 3. Auditoria do estado atual

Método: leitura do código; janela de verdade em modo offscreen com fontes do Windows (`QT_QPA_FONTDIR=C:/Windows/Fonts` e fonte do aplicativo fixada em Segoe UI 9, porque sem isso a família resolvida é uma fonte de xadrez, R3-01), capturada com `QWidget.grab()`; livro gerado pela CLI e aberto no navegador a 1280 e 375 px; contraste pela fórmula da WCAG 2.2; APIs do PySide6 6.11.1 verificadas executando código (R3). Captura: [imagens/atual-janela.png](imagens/atual-janela.png).

Gravidade: **🔴 crítico** (impede a tarefa, exclui usuários ou perde trabalho), **🟡 moderado**, **🟢 menor**.

### 3.1 Janela

| ID | Achado | Evidência | Grav. |
|---|---|---|---|
| A01 | **A janela não cabe na tela.** Largura mínima 1963 px (11 botões × `setMinimumSize(165, 48)`). Num notebook 1366 px a 125% (1093 px lógicos) "Cancelar" e "Salvar PDF" ficam fora da tela | `minimumSizeHint().width() == 1963` (a altura varia com as fontes: 380–402); `_make_button` (`pgn_qt_window.py:524`) | 🔴 |
| A02 | **Contraste insuficiente em 5 botões** (texto branco 9 pt, mínimo 4,5:1): Abrir 3,15; Processar 2,87; Ver no Navegador 2,85; Salvar EPUB 2,41; Validar 4,37 | Cores em `_build_ui` (`:313`) | 🔴 |
| A03 | **Sem hierarquia de ações:** 11 botões do mesmo tamanho, cada um de uma cor, sem relação entre cor e significado | Captura | 🟡 |
| A04 | **Nenhum atalho, menu ou mnemônico:** 0 atalhos; 0 rótulos com `setBuddy` | Inspeção | 🔴 |
| A05 | **Controles sem nome acessível:** pela `QAccessibleInterface`, combos e campos com rótulo solto ao lado não são nomeados (só `QFormLayout.addRow` nomeia sozinho, R3-06) | Inspeção | 🔴 |
| A06 | **Barra de progresso parada aparece cheia** (`setRange(0,1); setValue(1)`) | `set_busy` (`:1565`) | 🟡 |
| A07 | **Progresso indeterminado** embora o conversor saiba "partida N/M"; exportar reconvertendo não tem progresso nem cancelamento; o PDF roda em `subprocess.run(timeout=180)` e não cancela | `converter.py:380`; `_export` (`:1659`); `qt_pdf.py` (R3-08) | 🟡 |
| A08 | **Resultados em caixas modais**; a lista de avisos da validação some ao fechar a caixa | `validar_pgn` (`:1392`), `salvar_html` (`:1711`) | 🟡 |
| A09 | **Gerar apaga o livro anterior antes de terminar:** `set_html_text("")` antes de enviar o trabalho; cancelar deixa a janela sem livro; edições no HTML somem sem pergunta; fechar a janela também | `iniciar_processamento` (`:1621`); sem `closeEvent` (`App` não herda de `QMainWindow`, `:238`) (R1-02, R3-04) | 🔴 |
| A10 | **Opções não lembradas:** tema, diagramas, exercícios, prévia, geometria | `settings_data` (`:604`) | 🟡 |
| A11 | **Motor ligado sem caminho é ignorado em silêncio** | `get_engine_options` (`:673`) | 🟡 |
| A12 | **Editor de HTML em Georgia 12** (serifada proporcional) | `_build_html_panel` (`:517`) | 🟡 |
| A13 | **Prévia e PGN dividem a mesma área de abas** | `_build_tabs` | 🟡 |
| A14 | **"Gerar Diagrama" no canto das abas da esquerda, mas age no editor da direita** | `_build_tabs_corner_actions` | 🟡 |
| A15 | **Três linhas de opções centralizadas no topo**, rótulos e campos desalinhados | Captura | 🟡 |
| A16 | **20 temas numa lista só**: 10 temas × 3 estilos de comentário (padrão; "comentários limpos" = `comments-flat.css`, sem recuo e com fundo, em 5 temas; "sem fundo" = `comments-plain.css`, com recuo e sem fundo, nos outros 5). Das 30 combinações, 20 existem como entrada de lista (R4-01, R5-04) | `STYLE_PRESETS` (`html_export.py:17-38`) | 🟢 |
| A17 | **Estado vazio mudo** | `_build_tabs` | 🟡 |
| A18 | **Textos inconsistentes:** "SALVAR HTML"; "HTML Viewer"; "OK!"; "Aviso"; "…primeiro!"; "Vex. python-chess"; "Limpar Cache"; "partida(s)"; "padrao" e "secao" sem acento | Vários | 🟢 |
| A19 | **Título da janela não mostra o arquivo** nem edição pendente | `:243` | 🟢 |
| A20 | **Cores fixas espalhadas** (`setStyleSheet` com 20 hex; realce de sintaxe com 9 cores fixas que no escuro dariam 1,6–3,1:1; moldura da prévia com 3 cores fixas) | `:134-142`, `:970-982`, `:1285` (R4-09, R3-05) | 🟡 |
| A21 | **Diálogo "Selecionar Partidas"**: filtros só com placeholder, sem contagem nem ordenação, OK genérico; a seleção não é desfeita ao abrir outro arquivo | `selecionar_partidas` (`:1409`); `abrir` (`:1378`) (R1-12) | 🟢 |
| A22 | **DOCX indisponível só explica no clique**, com um comando `pip` | `salvar_docx` (`:1739`) | 🟢 |
| A23 | **Edições do HTML só vão para a exportação HTML.** EPUB, DOCX e PDF reconvertem o PGN ou usam `conversion_result`: um diagrama inserido à mão some do PDF sem aviso | `_export` (`:1659-1669`); `pdf_export.py:78`, `epub_export.py:34`, `docx_export.py:288` (R1-01, R4-02) | 🔴 |
| A24 | **Trocar o tema apaga o CSS editado sem pergunta**, e `css_user_modified` fica verdadeira só por escolher um tema diferente de Clássico (não distingue edição) | `on_css_preset_changed` (`:705-710`) (R1-04, R4-03) | 🔴 |
| A25 | **Opções "ao vivo" e "na próxima geração" misturadas sem aviso:** o tema aplica na hora; título, autor, rodapé, diagramas, exercícios e motor só valem ao gerar de novo. EPUB e PDF leem o título atual, o HTML exportado leva o antigo: os formatos saem diferentes | `:705`, `:1647`, `:1731`, `:1785` (R1-03) | 🔴 |
| A26 | **Não há como salvar o PGN** corrigido no editor | Só existe `abrir` (`:1378`) (R1-10, R4-03) | 🟡 |
| A27 | **Inserir diagrama logo depois de clicar na prévia provavelmente substitui a linha selecionada:** `highlight_html_line` seleciona a linha inteira (`KeepAnchor`) e `insertText` troca a seleção. Confirmar com teste | `:1281-1288`, `:1358` (R1-07) | 🟡 |
| A28 | **Aplicar CSS reescreve o editor de HTML com `setPlainText`**, apagando o histórico de desfazer | `apply_css_changes` (`:920`) (R3-04) | 🟡 |

### 3.2 Livro gerado

| ID | Achado | Evidência | Grav. |
|---|---|---|---|
| B01 | **Sem folha de rosto:** o título do livro só existe em `<title>` | `h1` único = "Sumário" | 🟡 |
| B02 | **Partidas não são títulos** (`<div class="headers">`); no EPUB, cada capítulo começa sem título dentro do arquivo (o `nav` já lista as partidas: `book.toc = chapters`, `epub_export.py:82`) | `page.py:210`; `epub_export.py:75` (R2-13, R3-10) | 🟡 |
| B03 | **Sumário e cabeçalho divergem:** hífen × meia-risca; "1858.??.??" × "1858" | Página gerada | 🟢 |
| B04 | **Texto justificado no celular** abre rios; margens comem 30% da largura a 375 px | Captura a 375 px | 🟡 |
| B05 | **Sem estilo de foco** nos links | Nenhuma regra `:focus` | 🟡 |
| B06 | **Links externos com `target="_blank"` sem `rel="noopener"`** nem aviso de nova aba; nome "Lichess" repetido sem dizer qual posição | `page.py:132-133` | 🟢 |
| B07 | **Texto alternativo com o FEN cru**, soletrado pelo leitor de tela; a posição em si não é descrita | `chess_diagrams.diagram_label` (`:695`) | 🟡 |
| B08 | **Temas copiam valores em vez de variáveis** | `styles/*.css` | 🟢 |
| B09 | **Sem modo escuro** | Nenhum `prefers-color-scheme` | 🟢 |
| B10 | **Tamanhos em px** (`body` 18 px, botões 14 px) ignoram o tamanho de texto escolhido pelo leitor | `html_export.py:69`, `:157` (R2-14) | 🟡 |
| B11 | **O tabuleiro Merida (`pre`) quebra linha em tela estreita** por causa da regra global `pre { white-space: pre-wrap }` | `html_export.py:393` (R2-14) | 🟡 |
| B12 | **Avisos do livro com `style` inline** (fora dos temas), contraste no limite (4,53–4,54:1) | `page.py:161-173` (R2-14) | 🟢 |
| B13 | **Idioma do EPUB `pt`**, do HTML `pt-BR`; EPUB sem metadados de acessibilidade | `epub_export.py:59`, `:74` (R2-13) | 🟢 |

**O que já funciona e deve ser preservado:** sincronização clique-na-prévia ↔ linha do HTML; prévia parcial para documentos grandes (M25); um único worker com cancelamento; `lang="pt-BR"`; nenhuma rolagem horizontal a 375 px; temas com texto ≥ 7:1; `@media print` sem botões de análise; `details/summary` nos exercícios; `role="img"` no Merida; mensagens de resultado puras e testadas (`ui_messages.py`).

## 4. Arquitetura de informação proposta

![Proposta da janela a 1280×720](imagens/proposta-janela-1280x720.png)

![Proposta no notebook de referência, 1093×650 lógicos](imagens/proposta-janela-1093x650.png)

Wireframes no FigCraft (`imagens/interface-grafica.figcraft`). São de estrutura: cores e espaços valem os tokens de §5. As barras próprias de cada editor (§4.1) não estão desenhadas.

### 4.1 Regiões

| Região | Widget Qt | Conteúdo |
|---|---|---|
| Barra de menus | `QMenuBar` | Todas as ações, com mnemônico; atalho visível no menu (§4.3) |
| Barra de ferramentas | `QToolBar` fixa, ícone + texto, transbordo `»` nativo (nome acessível "Mais ações") | **Abrir PGN…**; **Gerar livro** (único botão de destaque); **Exportar** (botão dividido: a parte principal repete o último formato, "Exportar PDF…" no primeiro uso; a seta abre HTML, EPUB, DOCX, PDF); **Abrir no navegador**; à direita, o chip **Partidas: N de M**. Os atalhos ficam na dica, não no rótulo |
| Painel Livro | `QDockWidget` à esquerda (fechável, **não** flutuante nem móvel), 260–320 px | Seções recolhíveis em `QFormLayout` com `WrapAllRows` (rótulo acima do campo): **Dados do livro** (título, autor, rodapé); **Aparência** (tema, comentários, diagramas, adaptar ao modo escuro do leitor); **Conteúdo** (o que entra: partidas comentadas, só exercícios, partidas e exercícios; comentário curto na mesma linha até N caracteres); **Análise com motor** (ligar, executável, profundidade). Seção fechada mostra o resumo ("desligada") |
| Fonte | `QTabWidget` central | Abas **PGN**, **HTML**, **CSS**, cada editor com barra própria: PGN (Validar, Salvar); HTML (Inserir diagrama); CSS (Abrir CSS…, Salvar CSS…, Restaurar o tema) |
| Prévia | Do lado direito do `QSplitter` | Barra: **Ir para ▾** (partida), **Simular: Navegador / Folha impressa / Tela estreita**, zoom − 100% +, **Atualizar** com alternância visível "Automático". Faixas de estado na própria prévia (§UI-RF-12) |
| Barra de status | `QStatusBar` | Mensagem atual com ação ("Livro exportado: partidas.pdf · Abrir pasta"); chip de avisos (abre Problemas); progresso determinado durante o trabalho; à direita, linha e coluna do editor |
| Problemas | `QDockWidget` inferior, fechado por padrão | Erros e avisos da validação e da conversão, com partida, linha de início da partida e gravidade |

### 4.2 Largura disponível (R1-05, R4-12)

Medida pela largura da janela, com histerese de 40 px para não oscilar:

| Faixa | Painel Livro | Fonte e Prévia | Barra de ferramentas |
|---|---|---|---|
| ≥ 1200 px | Aberto | Lado a lado | Ícone + texto |
| 1000–1199 px (o notebook 1093 px) | Trilho de 44 px; abre por cima ao clicar ou com Ctrl+1 | Lado a lado | Ícone + texto |
| 900–999 px | Trilho | Prévia **abaixo** da Fonte (divisória vertical) ou em aba, conforme Ver ▸ Prévia, lembrado | Ícone + texto |
| < 900 px | Trilho | Como a faixa anterior | Só ícone, com dica |

Largura mínima da janela: **800 px**. Uma escolha manual (abrir o painel, mover a divisória) vence a automática até o próximo redimensionamento. Mover o `QWebEngineView` entre divisória e aba preserva conteúdo e estado (verificado, R3).

### 4.3 Menus e atalhos

Toda ação tem mnemônico. Atalho só nas frequentes; sem conflitos com os atalhos de edição de texto (R4-14, R3-12).

| Menu | Itens (atalho) |
|---|---|
| **Arquivo** | Abrir PGN… (Ctrl+O) · Abrir recente ▸ (últimos 8) · Abrir exemplo · Salvar PGN (Ctrl+S) · Salvar PGN como… (Ctrl+Shift+S) · — · Exportar ▸ HTML… (Ctrl+Shift+H), EPUB…, DOCX…, PDF… (Ctrl+Shift+P) · Abrir no navegador (Ctrl+Shift+B) · Abrir pasta da última exportação · — · Sair (Ctrl+Q) |
| **Editar** | Desfazer/Refazer (do editor em foco) · Localizar… (Ctrl+F) · Ir para a linha… (Ctrl+G) |
| **Ver** | Ir para o painel Livro (Ctrl+1) · Fonte (Ctrl+2) · Prévia (Ctrl+3) · Problemas (Ctrl+4) · Próxima região (F6) / anterior (Shift+F6) · — · Mostrar painel Livro · Mostrar Prévia ▸ ao lado / abaixo / em aba · Mostrar Problemas · Quebrar linhas · — · Modo de cor ▸ Seguir o Windows / Claro / Escuro · Zoom da prévia ▸ (Ctrl+= / Ctrl+− / Ctrl+0, com a prévia em foco) |
| **Livro** | Gerar livro (F5 e Ctrl+Enter) · Cancelar (Esc, ver contextos) · Validar PGN (F7) · Escolher partidas… · Inserir diagrama aqui (Ctrl+D, com o HTML ou a prévia em foco) |
| **Ferramentas** | Limpar diagramas temporários · Preferências… |
| **Ajuda** | Atalhos de teclado (F1) · Sobre · Licenças de terceiros |

**Contexto de cada atalho** (coluna `contexto` em `ui_actions.py`; o Qt não dispara nenhuma de duas ações com o mesmo atalho no mesmo contexto, R3-12): Esc fecha, nesta ordem, o menu ou popup aberto, a barra Localizar, o painel recolhido aberto por cima; só depois cancela o trabalho em andamento. Nunca fecha a janela principal.

## 5. Sistema de design da janela

Tokens em `PGN_To_HTML_2/ui_theme.py`: dados puros (dataclasses congeladas), sem Qt, testáveis. `build_palette(scheme)` gera o `QPalette`; `build_stylesheet(scheme)` gera **uma** folha QSS aplicada em `QApplication`; `apply_appearance(app, scheme)` aplica na ordem que funciona: `styleHints().setColorScheme` (ou `unsetColorScheme` para seguir o Windows) → `setPalette` → **reaplicar** `setStyleSheet` (com QSS ativa, `setPalette` sozinho não chega aos widgets, R3-05). Nenhum outro `setStyleSheet` com cor fixa no código.

Estilo base: **Fusion**. **Alto contraste do Windows** ligado (`SystemParametersInfoW(SPI_GETHIGHCONTRAST)` via `ctypes`): não instalar paleta nem QSS próprias, deixar o tema do sistema. (R2-07)

### 5.1 Cores

Nome no padrão `<papel>.<parte>[.<estado>]` (R4-09). Valores iniciais; o teste calcula **cada par usado de fato** (R4-10, R2-05).

| Token | Claro | Escuro | Uso |
|---|---|---|---|
| `bg.window` | `#F6F7F9` | `#1B1F24` | Fundo da janela e de diálogos |
| `bg.surface` | `#FFFFFF` | `#23282F` | Editores, painéis, barras |
| `bg.subtle` | `#EEF1F5` | `#2B313A` | Mesa da prévia |
| `border.default` | `#D9DEE5` | `#3A424D` | Divisórias (decorativas) |
| `border.control` | `#7A8493` | `#7A8493` | Borda de campo, combo, botão secundário, controle de opções — ≥ 3:1 sobre `window`, `surface` e `subtle` |
| `text.primary` | `#1B2430` | `#E6EAF0` | Texto |
| `text.secondary` | `#5B6675` | `#A9B3C1` | Rótulos de seção, status, placeholder (papel `PlaceholderText`, que o Qt desenharia com alfa 50%) |
| `text.disabled` | `#6B7480` | `#8C95A3` | Texto desabilitado (≥ 4,5:1 mesmo não sendo exigido, para ler o motivo) |
| `accent.bg` / `accent.fg` | `#1F5FBF` / `#FFFFFF` | `#5B9BFF` / `#0B1422` | Botão primário |
| `accent.subtle` | `#E8F0FC` | `#1E2D45` | Fundo de item selecionado e chip; **sempre com barra lateral ou borda `accent.bg` de 2 px** (o fundo sozinho dá 1,1:1) |
| `state.hover` / `state.pressed` | `#EEF1F5` / `#E2E7EE` | `#2B313A` / `#333A45` | Fundo em hover e pressionado de botões neutros e linhas |
| `selection.bg` / `selection.bg.inactive` | `#CFE0FA` / `#E2E7EE` | `#2C4A78` / `#333A45` | Seleção com e sem foco (grupo `Inactive` do `QPalette`) |
| `focus.ring` / `focus.gap` | `#1F5FBF` / `#FFFFFF` | `#8AB8FF` / `#1B1F24` | Anel de foco **duplo**: 1 px `focus.gap` colado ao controle + 2 px `focus.ring`. Garante ≥ 3:1 também sobre o botão primário (R2-03) |
| `success.fg` / `success.bg` | `#1E7A46` / `#E6F4EC` | `#5FD08F` / `#16301F` | "Livro gerado" |
| `warning.fg` / `warning.bg` | `#6B4700` / `#FFF4D6` | `#FFD27A` / `#3A2E12` | Avisos |
| `danger.fg` / `danger.bg` | `#A3261B` / `#FDECEA` | `#FF8A7F` / `#3D1A17` | Erros, botão Cancelar |
| `tooltip.bg` / `tooltip.fg` | `#1B2430` / `#FFFFFF` | `#E6EAF0` / `#1B2430` | Dicas |
| `editor.line.current` | `#F3F6FA` | `#2A3038` | Linha do cursor |
| `editor.line.sync` | `#FFF1B8` | `#4A3F14` | Linha ligada ao clique na prévia (hoje `#fff3a3` fixo) |
| `editor.find.match` | `#FFE08A` | `#6B5410` | Resultado de Localizar |
| `editor.gutter.fg` | `#6B7480` | `#8C95A3` | Números de linha |
| `code.tag`, `code.attr`, `code.value`, `code.comment`, `code.css.selector`, `code.css.property` | 6 cores ≥ 4,5:1 sobre `bg.surface` | idem no escuro | Realce do HTML/CSS (substitui as 9 cores fixas de `HtmlEditorHighlighter`) |
| `pgn.tag`, `pgn.comment`, `pgn.nag`, `pgn.moveno` | 4 cores ≥ 4,5:1 | idem | Realce do PGN |
| `preview.desk` / `preview.sync.outline` | `#9AA5B1` / `#B7791F` | `#3A424D` / `#E0A43A` | Mesa do modo Folha A4; contorno do trecho sincronizado na prévia |

Regras: **significado nunca só por cor** (ícone e palavra para erro e aviso; barra lateral na seleção). Os papéis de `QPalette` (`Window`, `Base`, `Text`, `Button`, `Highlight`, `HighlightedText`, `PlaceholderText`, `ToolTipBase`, `ToolTipText`, `Link`, grupo `Disabled`) vêm todos destes tokens, e o teste instancia `build_palette` e mede os papéis reais.

### 5.2 Tipografia

| Token | Valor | Uso |
|---|---|---|
| `font.ui` | Fonte do sistema (Segoe UI Variable/Segoe UI), 9 pt | Interface |
| `font.ui.strong` | 9 pt, peso 600 | Botão primário, aba ativa |
| `font.section` | 9 pt, peso 600, `text.secondary`, **caixa de sentença** | Título de seção do painel ("Dados do livro") (R4-11) |
| `font.title` | 12 pt, peso 600 | Título do estado vazio e de diálogos |
| `font.code` | Cascadia Mono → Consolas → `QFontDatabase.FixedFont`, 10 pt | Editores PGN, HTML e CSS |

Tamanhos em pt. O "Tamanho do texto" de acessibilidade do Windows **não** é aplicado pelo Qt a aplicativos Win32; o programa oferece em Preferências **Tamanho do texto da interface** (100–200%), que multiplica `font.ui` e `font.code` via `QApplication.setFont`. (R2-07)

### 5.3 Espaço, forma, elevação e movimento

- Espaçamento em múltiplos de 4: `4, 8, 12, 16, 24`. Margem das regiões 12; rótulo→campo 4; entre campos 12; entre seções 16.
- Raio 6 px em botões, campos e chips; 4 px em itens internos; anel de foco com raio 8 (6 + 2, concêntrico).
- Alturas de controles como **mínimo** calculado (altura da fonte + 2 × 6 px), nunca fixas, para não cortar texto a 150–200%. Alvo de clique ≥ 24×24.
- Elevação: só bordas; sombra em menus e dicas (do Qt).
- Movimento: nenhum obrigatório. Animações desligadas quando o Windows desligar as animações (`SPI_GETCLIENTAREAANIMATION` via `ctypes`; `QStyleHints` não expõe isso, R2-08).

### 5.4 Componentes

Todo componente é montado sobre um widget nativo cujo papel acessível já é o correto: em PySide6 não dá para escrever `QAccessibleInterface` própria de modo prático. Só nome e descrição são nossos. (R2-06)

| Componente | Widget base | Variantes / estados |
|---|---|---|
| Botão | `QPushButton`/`QToolButton` com propriedade `variant` (`primary`, `secondary`, `ghost`, `danger`); helper `set_variant()` faz `unpolish/polish` (R3-05) | normal, hover, pressionado, foco (anel duplo, desenhado por `QProxyStyle.drawPrimitive(PE_FrameFocusRect)`), desabilitado (`text.disabled`), ocupado |
| Campo / combo / número | `QLineEdit`, `QComboBox`, `QSpinBox` | normal, foco, erro (borda `danger.fg` + mensagem abaixo com ícone; o texto do erro também em `accessibleDescription`; diz como corrigir), desabilitado. Faixa visível no rótulo quando houver ("Profundidade (1 a 30)") |
| Opções exclusivas (2–3) | `QRadioButton` em `QButtonGroup` | Setas mudam a opção (nativo). Usado só onde as opções são fixas e poucas. **Diagramas é combo** (a lista é dinâmica: imagem + uma por fonte em `Fonts/`, hoje 4, R1-13, R4-05) |
| Seção recolhível | `QToolButton` checável com seta | `accessibleName` atualizado ("Aparência, recolhida"); estado lembrado |
| Chip | `QPushButton` achatado | Nome acessível **contém** o texto visível ("1 aviso. Abrir a lista de problemas") (2.5.3) |
| Faixa de estado | `QFrame` com ícone, texto e ação | Usada na prévia e no editor PGN; nunca esconde o foco |
| Toast (opcional, ver D9) | `QFrame` sem foco | Só reforço visual: todo texto e ação também estão na barra de status e no menu. Duração ≥ 6 s, conta só com a janela ativa, pausa com mouse ou foco, nunca cobre o controle com foco; nunca para erro |

### 5.5 Ícones

Conjunto único em SVG monocromático: **Lucide** (licença ISC), decisão D2. O SVG traz `currentColor`, substituído pela cor da paleta e renderizado com `QSvgRenderer` no `devicePixelRatio` da tela; os ícones são refeitos na troca de modo de cor. `QIcon.fromTheme(QIcon.ThemeIcon.*)` funciona no Windows real mas devolve nulo offscreen (R3-14), por isso não serve como base testável. Licença em `THIRD_PARTY_NOTICES.md`; arquivos em `PGN_To_HTML_2/icons/` (entra no `package-data`; o PyInstaller já coleta por `collect_data_files` e já leva `qsvg`).

## 6. Requisitos funcionais da janela

Notação Dado / Quando / Então. Cada item vira pelo menos um teste: puro (`tests/test_ui_*.py`) ou Qt offscreen (`tests/test_qt_app.py`, uma janela por sessão).

### UI-RF-01: Cabe na tela (A01)
- `minimumSizeHint().width() ≤ 800` e `height() ≤ 560`.
- A 1093×650 (tela offscreen configurada, R3-01) todas as ações estão visíveis ou no `»`, e nenhum rótulo é cortado (teste automático: `fontMetrics().horizontalAdvance(texto) ≤ contentsRect().width()` em todo `QLabel`/`QAbstractButton` visível).
- Primeira abertura: 85% da área útil da tela, **no mínimo 800×560**, centralizada; depois, `saveGeometry`/`saveState` (com `objectName` em docks e barras).

### UI-RF-02: Hierarquia de ações e disponibilidade (A03, A22)
- Exatamente **um** botão primário visível ("Gerar livro").
- Durante o trabalho, ele vira **Cancelar** (variante perigo) no mesmo lugar, com estas proteções (R1-09): cliques nos primeiros 600 ms depois da troca são ignorados; F5 e Ctrl+Enter durante o trabalho não fazem nada e o status diz "Já em andamento. Esc cancela."; clicado, vira "Cancelando…" desabilitado até a etapa terminar; numa exportação, o rótulo é "Cancelar exportação".
- **Nenhum motivo de indisponibilidade só em dica** (controle desabilitado não recebe foco; dica some com o mouse; WCAG 1.4.13, R2-01): "Gerar livro" fica sempre habilitado; com PGN vazio, acioná-lo põe o foco no editor PGN e anuncia "Abra ou cole um PGN para gerar o livro." Formatos indisponíveis (DOCX sem `python-docx`, EPUB sem `ebooklib`) ficam habilitados no menu e, acionados, explicam numa caixa: "Esta instalação não tem suporte a DOCX." A instrução com `pip` aparece só se o programa roda de um Python com pip.
- **Exportar** fica habilitado sempre que há PGN e, se o livro não foi gerado ou está desatualizado, gera antes (como hoje). O diálogo de salvar sempre aparece, com a última pasta e o nome derivado do PGN (`partidas.pgn` → `partidas.pdf`). (R1-08)

### UI-RF-03: Teclado (A04)
- Toda ação de §4.3 tem mnemônico; as frequentes têm atalho; os atalhos aparecem no menu e na dica ("Gerar livro (F5)"). **F1** mostra a lista, gerada da mesma tabela `ui_actions.py`.
- Todo rótulo de campo nomeia o campo (via `QFormLayout.addRow` ou `setBuddy`) e tem mnemônico único na região.
- Ordem de Tab = ordem de leitura dentro de cada região (`setTabOrder` explícito entre docks e área central). A **barra de ferramentas não entra no Tab** (padrão do Windows; os botões de `QToolBar` nascem `NoFocus`); tudo que está nela está nos menus. (R3-06)
- **F6/Shift+F6** percorrem as regiões (painel Livro → Fonte → Prévia → Problemas → barra de status) devolvendo o foco ao último widget focado de cada uma; **Ctrl+1…4** vão direto. O Qt não tem F6 nativo: é uma `QAction` de janela. A prévia (`QWebEngineView`) é testada à parte: F6 e Tab precisam sair dela. (R2-04)
- **Sem armadilha de foco** (2.1.2): o editor PGN usa `setTabChangesFocus(True)`; HTML e CSS mantêm Tab como tabulação e dizem em `accessibleDescription` "Tab insere tabulação. Ctrl+2 ou F6 sai do editor."
- Fechar um dock que tem o foco devolve o foco à região anterior.
- Alternativa ao arrasto (2.5.7) para divisórias: Ver ▸ "Ampliar a Fonte" / "Ampliar a Prévia" / "Dividir igualmente".

### UI-RF-04: Progresso (A06, A07)
- Ociosa, a barra de progresso **não aparece**.
- O callback de progresso passa a ser `progress(texto, feito=None, total=None)` (compatível com os testes que comparam a lista de textos, `test_f2_conteudo.py:99`); o worker emite `("progress", job_id, (feito, total, texto))` quando há contagem. Dois níveis quando o motor está ligado: partida e lance (`engine_analysis.py:56`). (R3-08)
- Barra determinada na barra de status ("Partida 12 de 300"); indeterminada só sem contagem. Tempo decorrido depois de 1 s.
- Exportar recebe `progress` e `cancel` também no caminho que reconverte (`export_book`); o PDF passa a `Popen` com consulta periódica do cancelamento.
- Anúncio ao leitor de tela só no início, a cada 25% e no fim (um por partida inundaria o leitor). (R2-02)

### UI-RF-05: Resultados sem modal; painel Problemas (A08)
- Sucesso de geração ou exportação: mensagem na barra de status com ação ("Livro exportado: partidas.pdf · **Abrir pasta**"), anunciada; a mesma ação em Arquivo ▸ Abrir pasta da última exportação. Sem `QMessageBox` de sucesso.
- Avisos e erros vão para o painel **Problemas** (gravidade com ícone e palavra, partida, linha, mensagem); o chip "⚠ N avisos" o abre. **Validar (F7)** abre o painel com o foco no primeiro item; sem problemas, o status diz "Nenhum problema encontrado." (R1-11)
- **Linha:** o python-chess não informa a linha do erro, e `PgnValidationIssue` não a tem (R3-03, R5-08). Exceção registrada ao não-objetivo: `parse_book` guarda o **deslocamento de início de cada partida** no texto. O painel leva à **linha de início da partida** e, se achar o SAN citado no aviso dentro da partida, à linha desse lance (heurística, anunciada como "provável").
- No editor PGN, problemas aparecem como ícone na margem da linha (com dica) e uma única faixa resumida no topo ("3 avisos. Ver a lista"), não no meio do texto. Ao editar o PGN, os itens ficam marcados "pode estar desatualizado" até a próxima validação ou geração.
- `QMessageBox` só para erro que impede a ação e para confirmar perda de trabalho (UI-RF-06). Erros no padrão **o que aconteceu + por quê + o que fazer**, detalhes técnicos recolhidos (§8).
- `ui_messages.py` continua sendo a fonte dos textos e ganha a lista estruturada de problemas (gravidade, partida, deslocamento, texto).

### UI-RF-06: Ninguém perde trabalho (A09, A23, A24, A26, A28)
- **Estado de edição** por documento: `QTextDocument.setModified`/`modificationChanged` para PGN, HTML e CSS (não o `css_user_modified` atual). O CSS conta como editado só quando difere do CSS do tema e estilo de comentários escolhidos.
- **Gerar preserva o anterior** (R1-02): durante a geração, HTML e prévia mantêm a versão anterior, com a faixa "Gerando… A prévia mostra a versão anterior."; o resultado só substitui ao concluir. **Cancelar** mantém a versão anterior intacta: "Geração cancelada. O livro anterior foi mantido."
- Dado **HTML editado**, ao pedir Gerar: "Substituir o HTML editado?" — **Substituir** / **Manter edição** (padrão: Manter).
- Dado **CSS editado**, ao trocar Tema ou Comentários: "Trocar o tema e descartar o CSS editado?" — **Trocar tema** / **Manter meu CSS** (padrão: Manter; o combo volta ao valor anterior). Sem CSS editado, a troca aplica direto, inclusive ao percorrer com as setas.
- **Edições do HTML só vão para a exportação HTML** enquanto a decisão D7 não mudar isso: com HTML editado, os itens EPUB, DOCX e PDF de Exportar dizem "(sem as edições do HTML)" e, ao concluir, o status diz "O PDF foi feito a partir do PGN; as edições do HTML não entram nele."
- Ao **fechar** com PGN, HTML ou CSS editados e não salvos/exportados: "Fechar e descartar as edições?" listando o que se perde, com **Descartar e fechar** / **Cancelar**. (Exportar a partir desse diálogo exigiria esperar o worker; fica de fora, R3-04.) Requer `MainWindow(QMainWindow)` com `closeEvent`.
- O título mostra **"(editado)"** com edição pendente: `partidas.pgn (editado) — PGN → Livro de Xadrez` (o `*` de `setWindowModified` é lido como "asterisco", R2-10).
- Aplicar CSS ao HTML não usa mais `setPlainText` no editor inteiro: substitui só o bloco `<style>` com `QTextCursor`, preservando o desfazer. (R3-04)
- Inserir diagrama nunca substitui uma seleção: o cursor vai para o fim da linha selecionada antes de inserir. (A27)

### UI-RF-07: Preferências lembradas (A10)
- Persistidos: tudo que já existe, mais tema, estilo de comentários, estilo de diagrama, conteúdo (exercícios), modo e zoom da prévia, "Automático", seções abertas, modo de cor, tamanho do texto, quebra de linha por editor, arquivos recentes (até 8, só os que existem), posição da prévia, geometria e estado (base64).
- Módulo puro `settings_schema.py`: versão 2, migração da 1, validação campo a campo (valor inválido volta ao padrão; chave desconhecida é ignorada; `restoreGeometry` que devolve `False` é ignorado). Testado sem Qt. (R3-11)
- Gravação adiada 500 ms e sempre no fechamento. Os testes apontam `APPDATA` para uma pasta temporária (hoje `App.__init__` lê as preferências reais do usuário).

### UI-RF-08: Análise com motor validada (A11)
- Ligar sem executável válido: erro no campo ("Escolha o executável do Stockfish, por exemplo stockfish.exe."), em `accessibleDescription` e anunciado; ao gerar, o painel Problemas registra "Análise com motor pulada: executável não encontrado." Nunca em silêncio.
- Validação ao sair do campo (existe, é arquivo). Resumo da seção quando válido: "Stockfish, profundidade 12".

### UI-RF-09: Editores (A12, A14, A27)
- PGN, HTML e CSS em `font.code` (verificado com `QFontInfo(f).fixedPitch()`; `QFont.fixedPitch()` dá falso para Consolas, R3-07), número de linha, linha atual destacada, Quebrar linhas por editor.
- Localizar (Ctrl+F) em barra embutida, com "3 de 12"; Ir para a linha (Ctrl+G).
- Realce do PGN (tags, comentários, NAGs, números) com tokens `pgn.*` e o mesmo limite de tamanho do HTML. *Prioridade baixa (R5-10).*
- **Inserir diagrama aqui** (Ctrl+D): na barra do editor HTML, no menu de contexto do editor HTML e no menu de contexto da prévia ("Inserir diagrama depois deste lance", que insere no fim da linha correspondente do HTML). Funciona com o HTML **ou** a prévia em foco. (R1-07)

### UI-RF-10: Estado vazio, abrir, salvar e recentes (A17, A19, A26)
- PGN vazio: estado vazio centralizado com título "Comece com um arquivo PGN", texto "Abra, cole ou arraste um arquivo .pgn para cá.", botões **Abrir PGN…** e **Abrir exemplo**.
- Arrastar `.pgn`/`.txt` abre; outro tipo: "Só arquivos .pgn ou .txt." no status. Vários: concatenados na ordem, com aviso.
- Abrir outro arquivo desfaz a seleção de partidas; se a edição do PGN mudar o número de partidas, a seleção é desfeita com aviso no status. (R1-12)
- **Salvar PGN** grava em UTF-8 no arquivo aberto (Salvar como… se colado). O exemplo é um PGN do corpus de testes.
- Título: `<arquivo> — PGN → Livro de Xadrez`; sem arquivo, `PGN → Livro de Xadrez`; "(editado)" conforme UI-RF-06.

### UI-RF-11: Painel Livro (A15, A16)
- `QFormLayout` com `RowWrapPolicy.WrapAllRows` (rótulo acima do campo). (R4-12)
- **Tema** (10) e **Comentários** com **3** valores: "Em caixa (padrão)", "Faixa sem recuo" (`comments-flat`), "Recuo sem fundo" (`comments-plain`). Função pura `split_preset(chave) → (tema, comentarios)` e `css_for(tema, comentarios)`: as **20** chaves antigas geram exatamente o CSS de antes (teste golden de CSS); as 10 combinações novas são revisadas por captura. (R4-01, R5-04)
- Cada tema no combo tem uma amostra (fundo e destaque do tema), lida das variáveis de UI-RF-22.
- Opções que só valem na próxima geração têm a dica "Vale na próxima geração" e alimentam o estado "desatualizada" (UI-RF-12).
- **Conteúdo:** "Partidas comentadas", "Só exercícios", "Partidas e exercícios" (substitui "Livro completo / Somente exercícios / Livro + exercícios"); o status acompanha ("Livro gerado: 3 partidas e 12 exercícios"). (R4-08)

### UI-RF-12: Prévia (A13, A25)
- Estados próprios, numa faixa dentro da prévia (R1-14): **vazia** ("O livro aparece aqui depois de Gerar livro (F5)."); **gerando** (UI-RF-06); **desatualizada** (R1-03): quando muda, depois da última geração, uma opção que exige gerar de novo — "Prévia desatualizada: título e diagramas mudaram. [Gerar livro]", calculado por `stale_reasons(opções_atuais, opções_da_geração)` em `ui_actions.py`; **parcial** ("Mostrando só a seção atual (documento grande). [Carregar o documento inteiro]"); **carregando**; **falha** ("Não foi possível mostrar a prévia. [Tentar de novo] [Detalhes]", sem a exceção crua).
- **Ir para ▾** navega; o chip "Partidas" decide o que entra no livro (nomes diferentes de propósito, R1-12).
- **Simular:** Navegador / Folha impressa / Tela estreita (não confunde com os temas "Impressão A4" e "Leitor de e-book", R4-06; a revisão propôs "Leitor de e-book" também aqui, o que recriaria a colisão com o tema renomeado).
- Atualização automática vale sempre que a prévia está visível, qualquer que seja a aba da Fonte; em documentos grandes continua manual (M25), com a faixa de estado.
- **Sincronização** (R1-06): clique na prévia com a aba HTML ativa seleciona a linha (sem trocar de aba nunca); com outra aba, só marca a posição, e o menu de contexto oferece **Mostrar no HTML**. A prévia parcial segue a partida de "Ir para"; segue o cursor do HTML só com a aba HTML ativa.
- Os testes de sincronização e de prévia parcial **são escritos no G0** (hoje não existem, R5-01).

### UI-RF-13: Escolher partidas (A21)
- Chip "Partidas: N de M" abre o diálogo. Campo único **Filtrar** (jogador, evento, ECO, resultado), tabela ordenável, coluna de marcação por teclado (Espaço), "Mostrando 12 de 300 · 40 marcadas", **Marcar visíveis** / **Desmarcar visíveis**, confirmação **Usar 40 partidas** (desabilitada com 0, e a contagem visível explica: "Nenhuma partida marcada").

### UI-RF-14: Modo de cor (A20)
- Ver ▸ Modo de cor: **Seguir o Windows** (padrão), Claro, Escuro, via `apply_appearance` (§5). Reage a `colorSchemeChanged` na plataforma Windows; o teste chama `apply_appearance` direto (offscreen, `colorScheme()` fica `Unknown`, R3-05).
- A prévia mostra o livro como ele será: o modo da janela não escurece o livro.
- Nenhum widget com fundo fixo claro no escuro (teste varre `styleSheet()`).

### UI-RF-15: Anúncios ao leitor de tela (4.1.3) (R2-02, R3-06)
- `ui/a11y.py` com `announce(widget, texto, assertive=False)`, que dispara `QAccessibleAnnouncementEvent` (existe no PySide6 6.11, com `setPoliteness`) e atualiza o nome acessível da mensagem de status (plano B se o NVDA não ler o evento).
- Anunciados: conclusão e falha de trabalho (falha: assertive), troca Gerar↔Cancelar, abertura do painel Problemas, erro de campo, faixas de estado da prévia, progresso a cada 25%.
- Teste com `patch` de `QAccessible.updateAccessibility` (offscreen, `QAccessible.isActive()` é falso). Roteiro com NVDA e Narrador no portão do G2 e no G6.

## 7. Requisitos do livro gerado

Toda mudança no HTML atualiza os golden **no mesmo commit**, com o diff explicado. Invariante (R5-06): o **texto de lances, comentários e NAGs dentro de cada partida** é idêntico antes e depois; as mudanças esperadas de texto (folha de rosto, data e separador do sumário) são listadas em cada unidade. Um golden de **página inteira** (com folha de rosto e sumário) é acrescentado para um caso do corpus.

### UI-RF-20: Folha de rosto e títulos (B01, B02, B13)
- Folha de rosto: `<header class="book-title"><h1>Título</h1><p class="book-author">Autor</p><p class="book-meta">3 partidas</p></header>`; autor e meta somem se vazios. Também no DOCX e no EPUB (D5).
- Sumário: `<nav aria-labelledby="toc-title"><h2 id="toc-title">Sumário</h2>…`.
- Partida (R2-13; mantém as classes para o CSS existente e o do usuário):
  ```html
  <header class="headers game-header">
    <h2 class="game-title" id="…">Morphy, Paul – Duke Karl / Count Isouard [C41]</h2>
    <p class="info">Paris • 1858</p>
  </header>
  ```
  com `h2.game-title { font: inherit; margin: 0 }` para não mudar o visual. Exercícios `h3`. Hierarquia sem saltos.
- EPUB: `h2` no início de cada capítulo; idioma `pt-BR` no pacote e nos capítulos; metadados de acessibilidade (`schema:accessMode`, `accessibilityFeature` = `alternativeText`, `tableOfContents`, `readingOrder`; `accessibilitySummary`).
- Teste que falha primeiro: número de `h2.game-title` = número de partidas (o `nav` do EPUB já lista as partidas hoje, então não serve, R3-10).

### UI-RF-21: Sumário consistente (B03)
- Sumário e cabeçalho usam a mesma função de título e a mesma data normalizada ("1858", "1858-05" ou completa; "??" nunca aparece); separador " – " nos dois.

### UI-RF-22: Temas sobre variáveis (B08, B12)
- Variáveis em `:root`, todas `--book-*`: `bg`, `ink`, `muted`, `caption`, `rule`, `accent`, `comment-bg`, `comment-border`, `comment-indent`, `comment-pad`, `variant-bg`, `variant-border`, `exercise-bg`, `exercise-border`, `diagram-border`, `notice-warning-fg/-bg/-border`, `notice-error-*`, `notice-info-*`, `font-body`, `font-ui`, `measure`, `space`. (R4-09)
- Os estilos de comentário viram valores de `comment-indent/-pad/-bg/-border`, o que faz as 30 combinações tema × comentários funcionarem.
- Avisos do livro passam de `style` inline a classes `notice notice--warning|error|info`, com contraste ≥ 5:1. (R2-14)
- Resultado renderizado de cada tema igual ao de antes (captura do livro pelo Chromium com `timestamp=False`, diferença ≤ 0,5% dos pixels; Pillow entra no extra `dev`). EPUB recebe o CSS com as variáveis resolvidas.

### UI-RF-23: Leitura em qualquer tela e tamanho de texto (B04, B10, B11)
- `body { font-size: 112.5% }` (os 18 px de hoje) e demais tamanhos em `em`/`rem`, para respeitar o tamanho escolhido pelo leitor (1.4.4).
- Abaixo de 600 px: sem justificar, `hyphens: auto`, margem lateral `clamp(16px, 5vw, 30px)`, recuo de comentários 12 px, margem superior 24 px. Acima: justificado com `hyphens: auto`.
- `.chess-merida-diagram { white-space: pre; overflow-x: auto; max-width: 100% }` **depois** da regra global de `pre` (tabuleiro é conteúdo bidimensional e pode rolar, 1.4.10).
- `font-variant-numeric: tabular-nums` em avaliações; `text-wrap: balance` em títulos.

### UI-RF-24: Foco, links e descrição dos diagramas (B05, B06, B07)
- `:focus-visible { outline: 2px solid var(--book-accent); outline-offset: 2px; }`; classe `.sr-only` no CSS base.
- Botões de análise mantêm o texto visível e ganham texto só para leitor de tela (R2-15): `Lichess<span class="sr-only"> (analisar a posição após 17.Rd8#, abre em nova aba)</span>`, com `rel="noopener noreferrer"`.
- **Texto alternativo curto** (R2-11): `diagram_label(fen, caption=None, move_san=None, move_number=None)`, na **mesma notação SAN do livro** (inglesa): "Diagrama após 17.Rd8#. Xeque-mate das brancas." Estado: `is_checkmate()` → "xeque-mate das brancas/pretas"; `is_stalemate()` → "empate por afogamento"; `is_check()` → "xeque; pretas jogam"; senão "brancas/pretas jogam". Sem lance: "Diagrama da posição inicial da partida. Brancas jogam." FEN só em `data-fen`, nunca em `alt` ou `title`. A legenda do usuário é a `figcaption`; o `alt` não a repete. O DOCX continua usando a mesma função para `descr`.
- **Descrição longa** (R2-12): o diagrama vira `figure` com `figcaption` e um `details` "Posição em texto" listando as peças (por cor, na ordem rei, dama, torres, bispos, cavalos, peões; casas em minúsculas). Escondido na impressão; o mesmo texto vai para o `descr` longo do DOCX.

### UI-RF-25: Modo escuro do livro (B09), opcional (D4)
- Tema **"Noturno"**; nos demais, `@media (prefers-color-scheme: dark)` só com a opção "Adaptar ao modo escuro do leitor". Tabuleiro mantém as cores, com borda clara de 1 px. Impressão sempre clara.

## 8. Guia de texto (UX copy)

### 8.1 Glossário

| Use | Não use | Observação |
|---|---|---|
| **Gerar livro** | Processar PGN | A saída sempre é um livro (folha de rosto, título), mesmo com "Só exercícios" |
| **Prévia** | HTML Viewer, Viewer, Preview | |
| **Salvar** | — | Para o que o usuário edita: PGN, CSS (Ctrl+S) |
| **Exportar** | Salvar | Para o que o programa gera: HTML, EPUB, DOCX, PDF (convenção do Office) |
| **Abrir PGN…**, **Abrir CSS…**, **Abrir exemplo** | Carregar | Mesmo rótulo em barra, menu e estado vazio |
| **Partidas** | Jogos, games | |
| **Problemas** / **erro** / **aviso** | Issues, falha | Gravidade sempre por palavra e ícone |
| **Diagramas temporários** | Cache | |
| **Análise com motor** | Análise Stockfish | |
| **Modo de cor** | Aparência, tema (da janela) | Termo das Configurações do Windows 11; "Aparência" e "Tema" ficam para o livro |
| **Dados do livro** | Livro (seção) | "Livro" é o menu |
| **Comentários** (estilo visual) / **Comentário curto na mesma linha** (limite) | Comentário em linha | Dois controles, dois nomes |
| **Conteúdo** | Exercícios (rótulo do campo) | Partidas comentadas / Só exercícios / Partidas e exercícios |
| **Simular: Navegador, Folha impressa, Tela estreita** | Modo: Normal, A4, E-reader | Não colide com os temas |
| **Leitor de e-book** (nome do tema) | E-reader | A chave `ereader` não muda |

### 8.2 Antes → depois (amostra; a tabela completa entra no G6)

| Onde | Hoje | Proposta |
|---|---|---|
| Botão | SALVAR HTML | Exportar ▸ HTML… |
| Botão | Processar PGN | Gerar livro |
| Aviso | "Cole ou abra um arquivo PGN primeiro!" (título "Aviso") | Foco vai ao editor e o status diz "Abra ou cole um PGN para gerar o livro." |
| Sucesso | "OK!" / "HTML + CSS salvos com sucesso!" | Status: "Livro exportado: partidas.html · Abrir pasta" |
| Erro | "Não foi possível ler o arquivo: [Errno 13] …" | "Não foi possível abrir partidas.pgn. O arquivo está em uso ou sem permissão de leitura. Feche-o em outros programas e tente de novo." [Detalhes] |
| Aviso de partida | "1 com erro de PGN (texto original preservado)" | "Partida 3: lance ilegal 2. Bh6. Ela entra no livro só como texto, sem tabuleiros. Corrija o lance e gere o livro de novo." [Ir para a partida 3] |
| Status inicial | "Aguardando arquivo..." | "Abra, cole ou arraste um PGN para começar." |
| Prévia grande | "Preview pendente. HTML grande: 'Atualizar Viewer' carrega a secao atual; …" | "Mostrando só a seção atual (documento grande)." [Carregar o documento inteiro] |
| Título | "PGN → Livro de Xadrez (Vex. python-chess)" | "partidas.pgn — PGN → Livro de Xadrez" |
| Diagramas | "PNG/SVG padrao", "ChessMerida" | "Imagem (padrão)", "Fonte Merida" |

Regras: caixa de sentença (também nos títulos de seção); reticências só em ações que abrem diálogo; sem "!"; plural certo via `plural(n, singular, plural)` ("1 aviso", "2 avisos", nunca "aviso(s)"); acentuação completa; mensagens de erro sempre o-quê + por-quê + o-que-fazer.

## 9. Requisitos não funcionais

| ID | Requisito | Verificação |
|---|---|---|
| UI-RNF-01 | **Acessibilidade WCAG 2.2 AA adaptada ao desktop:** 1.3.1 (rótulos ligados, grupos nomeados, cabeçalhos da tabela de Problemas); 1.4.1; 1.4.3 e 1.4.11 (contraste por par usado); 1.4.4 (texto até 200%, §5.2); 1.4.13 (nada só em dica); 2.1.1, 2.1.2 (UI-RF-03); 2.2.1 (nada com tempo, §5.4); 2.4.3 (ordem de foco); 2.4.6 (docks com título, campos com rótulo); 2.4.7, 2.4.11 (foco visível e não encoberto); 2.5.3 (nome contém o texto visível); 2.5.7 (alternativa ao arrasto); 2.5.8 (alvo ≥ 24×24); 3.2.1/3.2.2 (mudar de faixa de largura não perde o foco: se ele estava na prévia, vai para a aba da prévia); 3.2.6 (Ajuda sempre no mesmo lugar); 3.3.1–3.3.3 (erros de campo); 4.1.2 (nome, papel, valor); 4.1.3 (UI-RF-15). Alto contraste do Windows respeitado | Testes pela `QAccessibleInterface` (não por `accessibleName()`, R3-06): cadeia de foco percorrida com nome e visibilidade em cada parada (prévia tratada à parte); `test_ui_theme_contrast` com os papéis reais do `QPalette`; teste de armadilha (Tab a partir de cada widget sai em N passos); roteiro NVDA + Narrador nos portões do G2 e do G6 |
| UI-RNF-02 | **Escala:** 100/125/150/200% de DPI e Tamanho do texto da interface em 150% sem corte | Teste automático de texto cortado (UI-RF-01) com `QT_SCALE_FACTOR` e tela offscreen configurada (`offscreen:configfile=…`); capturas para os olhos |
| UI-RNF-03 | **Desempenho:** abrir a janela ≤ 1,5 s (base no G0); troca de tema na prévia ≤ 500 ms com 50 partidas; para livros de até 300 partidas, nenhuma ação bloqueia a thread da UI por mais de 100 ms, medido por um `QTimer` de pulsação (maior intervalo). Acima disso vale o limite já aceito em `test_desempenho.py` (0,6 s para 10 mil partidas) (R3-13) | `test_desempenho.py` estendido; remedido em todo portão |
| UI-RNF-04 | **Tamanho mínimo** 800×560; conforto a 1093×650 | UI-RF-01 |
| UI-RNF-05 | **Testabilidade:** decisões sem Qt em módulos puros (`ui_theme`, `ui_actions`, `ui_messages`, `settings_schema`, `preview_html`), medidos por CRAP e mutação como o núcleo; `tools/ub_summary.py` passa a marcar `PGN_To_HTML_2.ui.` como interface | Ferramentas atuais (crapper, dryer, mutator, `ub_summary`); `tools/check.py` não existe |
| UI-RNF-06 | **Sem regressão:** golden, CLI e exportações idênticos, salvo as diferenças declaradas no G5 | Suíte completa em cada portão |
| UI-RNF-07 | **Licenças:** ícones e fontes novos com licença compatível, em `THIRD_PARTY_NOTICES.md` | Portão do G4 |
| UI-RNF-08 | **Capturas de referência** por `tools/ui_snapshot.py`. As do **livro** são determinísticas (Chromium, `timestamp=False`, mesma máquina) e comparáveis por pixel. As da **janela** servem para os olhos: offscreen com `QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu` (sem isso a prévia sai em branco), fonte do app fixa, `APPDATA` temporário, relógio injetável, `setCursorFlashTime(0)`, tela configurada, um processo por captura; e a prévia precisa ter mais de N cores distintas (senão a captura falhou) (R3-01) | `docs/interface-grafica/imagens/portao-gN/` |
| UI-RNF-09 | **Robustez dos testes de janela:** nunca destruir uma janela com `QWebEngineView` no processo de teste (destruir dá segfault na saída; criar várias e mantê-las vivas não, R3-02). Uma janela por sessão (fixture no `conftest` com reset); testes que exigem "nova janela" vão para módulo puro ou subprocesso | `conftest.py` |

## 10. Decisões em aberto

| # | Pergunta | Recomendação |
|---|---|---|
| D1 | Cor de destaque | Azul `#1F5FBF`. Alternativa: verde `#2E6B3F` |
| D2 | Ícones | Lucide (ISC) |
| D3 | Prévia ao lado por padrão | Sim (§4.2) |
| D4 | Modo escuro do livro agora | Depois (fora do MVP) |
| D5 | Folha de rosto também no DOCX e no EPUB | Sim |
| D6 | Fontes do livro | Manter as do sistema; resolver antes a licença das fontes de xadrez (pendência de `10-pendencias.md`), que bloqueia redistribuir o executável |
| D7 | **EPUB/DOCX/PDF a partir do HTML editado?** (A23) | Para o PDF é viável (o Qt WebEngine já renderiza esse HTML na prévia; `qt_pdf` imprime HTML). EPUB e DOCX continuam do modelo. Decidir antes do G3; até lá, o aviso de UI-RF-06 |
| D8 | Marcadores no PDF por pós-processamento | Não agora: exigiria `pypdf` (nova dependência) ou PyMuPDF (AGPL) |
| D9 | Toast visual além da barra de status | Não no MVP: a barra de status com "Abrir pasta" entrega quase todo o valor (R5-10) |

## 11. Riscos

| Risco | Efeito | Mitigação |
|---|---|---|
| Destruir janela com QtWebEngine no processo de teste | Segfault na saída da suíte | UI-RNF-09 |
| Capturas offscreen enganosas (prévia em branco, fonte errada, relógio) | Portão aprova captura quebrada | UI-RNF-08 |
| `pgn_qt_window.py` (1.834 linhas, 56% coberto) dividido sem rede | Regressão silenciosa | Testes de caracterização no G0 (≥ 80% das funções que serão movidas); extrair primeiro o código puro da prévia (`preview_html.py`) |
| Subpacote `ui/` fora do wheel (`packages = ["PGN_To_HTML_2"]` explícito) e contado como núcleo pelo `ub_summary` | Executável quebrado; portão de CRAP reprovado | A unidade que cria `ui/` ajusta `pyproject`, `UI_MARKERS` e roda a suíte lenta |
| Golden mudam no G5 | Diff grande esconde mudança de conteúdo | Invariante de texto das partidas e um golden de página inteira |
| Usuário acostumado aos 11 botões | Estranhamento | Mapa "onde foi parar" no `CHANGELOG.md` e no README; tag e executável da versão antiga guardados |
