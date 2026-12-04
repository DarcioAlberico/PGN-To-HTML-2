# Interface Gráfica: roadmap

> **Status (2026-12-02):** roadmap aprovado pelo usuário ("começa a implementar"). G0 executado no ramo `interface/g0-base`; portão em [portao-g0.md](portao-g0.md), com as decisões D1–D9 (D7: exportações sempre do modelo, então a unidade 3.9 sai).

> **Status (2026-12-02):** G0 concluído ([portao-g0.md](portao-g0.md), PR #13). **MVP implementado** (PR #17; [portao-mvp.md](portao-mvp.md)). **G2 implementado** (PR #21, mesclado; [portao-g2.md](portao-g2.md)); falta o roteiro com leitor de tela (2.8). **G3 implementado** (PR #23, mesclado; [portao-g3.md](portao-g3.md)): painel Problemas, erros com detalhes recolhidos, estado vazio com exemplo, diálogo de partidas, exportação cancelável; avisos sem caixa modal. **G4 implementado** (PR #24, mesclado; [portao-g4.md](portao-g4.md)): Fusion e folha única, modo de cor Claro/Escuro/Seguir o Windows, anel de foco duplo, ícones Lucide, Tamanho do texto da interface sem corte até 200%. **G5 implementado** (PRs #28 a #31; [portao-g5.md](portao-g5.md)): invariante do texto das partidas e golden de página inteira, folha de rosto, partidas `h2`, EPUB `pt-BR` acessível, posição em texto dos diagramas, temas sobre variáveis `--book-*` com as 30 combinações idênticas ao anterior (0,000% de pixels diferentes); 5.9 (tema Noturno e "Adaptar ao modo escuro do leitor") feita depois, a pedido do usuário (PR #34); `epubcheck` 5.4.0 sem erros nem advertências (2026-12-04; três correções no EPUB e na figura do diagrama). **G6 em parte:** 6.4 feita (README com a janela nova, captura e o mapa "onde foi parar"); 6.5 com o executável refeito e testado localmente (6 testes do executável do F8 e os recursos do G5 conferidos), mas distribuir segue bloqueado pela licença das fontes de xadrez (D6); 6.1 feita ([textos-6-1.md](textos-6-1.md): varredura automática de 789 textos sem nenhum fora do guia, tradução do Qt em português e a tabela antes → depois); 6.2 e 6.3 precisam de pessoas. **UI-RNF-03 cumprido** (2026-12-04): o maior bloqueio da janela com 300 partidas caiu de 161–247 ms para 54–65 ms. O realce do HTML gerado era o que travava: o Qt realçava os 600 mil caracteres de uma vez (~140 ms); agora o texto entra na hora e o realce anda em lotes de 300 linhas por volta do laço de eventos. Teste lento: `tests/test_g6_desempenho.py`.

Data: 2026-12-02. Estado: **proposta para aprovação, versão 2** (depois de 5 revisões; [03-revisoes.md](03-revisoes.md)). Referências: [01-spec.md](01-spec.md) (achados `Axx`/`Bxx`, requisitos `UI-RF`/`UI-RNF`, decisões `Dx`).

## Regras de execução

As mesmas do [roadmap do produto](../engenharia/03-roadmap.md) (ub-mode):

1. **Uma unidade por vez**, verificada e com commit antes da próxima. Uma fase por vez (o G5 deixou de correr em paralelo, R5-05).
2. **Teste primeiro**, visto falhando pelo motivo esperado; mudança mínima; suíte verde.
3. **Commit pequeno** com *por quê*, *o que mudou* e *como foi provado*.
4. **Subtrair antes de somar. Fixar o comportamento antes de refatorar** (por isso o G0 escreve os testes de caracterização que hoje faltam, R5-01).
5. Cada fase termina num **portão** mensurável. Revisão humana das capturas só em 3 portões (G0, G2, G6), cada uma com uma lista de 5 itens a conferir (R5-12).

Tamanhos: **P** (≤ 2 h, 0,25 dia), **M** (≤ 1 dia), **G** (2–3 dias). Ramo por fase: `interface/gN-<nome>`.

```
G0 Base ─► G1 Não perder trabalho + ações ─► G5 Livro gerado ─► G2 Estrutura ─► G3 Feedback ─► G4 Aparência ─► G6 Verificação
                └───────────── MVP (≈ 18 dias) ─────────────┘ (G1 + partes de G0, G5 e G2; ver §MVP)
```

Ordem: o G1 resolve o que exclui usuários e o que perde trabalho; o G5 vem logo depois porque não depende da janela e entrega valor ao leitor cedo; o G2 só reestrutura a tela depois que há testes de caracterização e ações centralizadas.

---

## G0: Base de medição e rede de proteção
*Princípio: antes de mudar, saber medir e ter testes do que deve sobreviver.*

| # | Unidade | Tam. | Verificação |
|---|---|---|---|
| 0.0 | **Pré-requisitos** (R5-11, R5-13): tag `v2-ui-antiga` e o `.exe` atual guardados (base da comparação no G6); `docs/interface-grafica/` versionado; referências a `tools/check.py` trocadas pelas ferramentas reais (`ub_summary`, crapper, dryer, mutator) | P | `git tag` mostra a tag; o `.exe` antigo abre |
| 0.1 | **`conftest.py` robusto** (UI-RNF-09, R3-02, R3-07, R3-11): `QT_QPA_FONTDIR`, fonte do app fixada antes do `QApplication`, `APPDATA` temporário, `QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu`, fixture de **uma janela por sessão** com reset, nunca destruída | M | Suíte atual verde; nenhum teste lê as preferências reais; a suíte sai com código 0 |
| 0.2 | **Testes de caracterização** do que o G2 vai mover (R5-01): clique na prévia → linha do HTML; linha → rolagem; prévia parcial (M25); `build_viewer_html`; filtro e seleção do diálogo de partidas; preset → CSS; diagrama no cursor (incluindo o caso A27, que deve falhar e fica `xfail` com o ID); validação | G | Cobertura de `pgn_qt_window` ≥ 80% nas funções listadas (hoje o arquivo tem 56%) |
| 0.3 | `ui_theme.py` com os tokens de §5.1–5.3 e `tests/test_ui_theme.py` com o contraste de **cada par usado** (lista explícita), nos dois esquemas | P | Teste falha ao trocar um valor à mão |
| 0.4 | `tools/ui_snapshot.py` conforme UI-RNF-08: livro (cada tema, 375/1280 px, determinístico) e janela (para os olhos, com a verificação de "prévia não vazia") | G | Duas execuções: livro idêntico byte a byte; janela com prévia de mais de N cores |
| 0.5 | Linha de base de desempenho (UI-RNF-03: abrir, trocar tema, pulsação) | P | Números no registro do portão |
| 0.6 | Decisões **D1–D9** com o usuário | P | Respostas no registro |

**Portão G0** (revisão humana nº 1): capturas da linha de base; caracterização ≥ 80%; tokens testados; decisões tomadas.

---

## G1: Não perder trabalho e ações centralizadas
*Princípio: o que exclui ou faz perder trabalho vem antes do que embeleza — e sem investir em botões que vão sumir (R5-03).*

| # | Unidade | Tam. | Teste que falha primeiro |
|---|---|---|---|
| 1.1 | **`MainWindow(QMainWindow)`**: `App` passa a usar uma subclasse com `closeEvent` e `resizeEvent` (R3-04, R5-15). Sem mudança visível | P | Teste: fechar a janela chama o gancho de confirmação |
| 1.2 | **Estado de edição** por documento (`setModified`/`modificationChanged`) para PGN, HTML e CSS; `css_user_modified` sai | M | Editar o HTML marca modificado; trocar o tema sem editar o CSS não marca |
| 1.3 | **A09** Gerar preserva o anterior; cancelar preserva; confirmação "Substituir o HTML editado?" | M | Com HTML editado e resposta "Manter", gerar não altera o texto; cancelar no meio mantém o HTML anterior |
| 1.4 | **A24** Trocar tema com CSS editado pergunta; "Manter meu CSS" devolve o combo | P | Com CSS editado e resposta "Manter", o CSS e o combo não mudam |
| 1.5 | **A09/A26** Confirmação ao fechar com edições; título com "(editado)" | P | Teste do título e do diálogo |
| 1.6 | **A28/A27** Aplicar CSS sem `setPlainText` (desfazer preservado); inserir diagrama sem substituir seleção | P | Depois de aplicar CSS, `undo` volta à edição anterior; o `xfail` de A27 passa |
| 1.7 | **A23** Aviso "(sem as edições do HTML)" em EPUB/DOCX/PDF com HTML editado (até D7) | P | Com HTML editado, o resultado da exportação PDF traz o aviso |
| 1.8 | `split_preset`/`css_for` puros: tema × 3 comentários; golden de CSS das **20** chaves (R4-01, R5-04) | P | As 20 chaves geram o mesmo CSS de antes |
| 1.9 | `settings_schema.py` puro, versão 2 já no formato final (inclui tema+comentários, prévia, recentes, geometria em base64); migração da v1; janela lê e grava por ele | M | v1, v2, JSON corrompido e valor inválido: sem erro e com padrões; ida e volta da geometria |
| 1.10 | `ui_actions.py`: tabela única de ações (id, texto com mnemônico, atalho, **contexto**, ícone, dica, habilitada-quando) — puro | M | Sem atalho repetido no mesmo contexto; mnemônico único por menu; Esc só no contexto certo (R3-12) |
| 1.11 | **A01–A04** Menus (§4.3) e barra (Abrir PGN, Gerar livro, Exportar dividido, Abrir no navegador) a partir de `ui_actions`; os 11 botões saem; Gerar↔Cancelar com proteções (UI-RF-02). Migrar testes que usam `action_buttons`/`cancel_button` (R5-15) | G | `minimumSizeHint().width() ≤ 1024`; cada ação existente dispara a função de antes; um só botão primário |
| 1.12 | **A06/A07** Barra de progresso só durante o trabalho, determinada (`progress(texto, feito, total)` compatível) | M | Ociosa invisível; 3 partidas emitem 1/3, 2/3, 3/3; a lista de textos de `test_f2_conteudo` continua igual |
| 1.13 | **A11** Motor sem executável: erro no campo e aviso no resultado | P | Motor ligado + caminho vazio → aviso no `ResultMessage` |
| 1.14 | **A12** Editores em `font.code` | P | `QFontInfo(editor.font()).fixedPitch()` verdadeiro |
| 1.15 | **A18 (parte)** `plural()`; textos do §8.2 dos elementos que já existem; acentos | P | Teste de `plural`; varredura sem "(s)", sem "!", sem maiúsculas inteiras |

**Portão G1:** largura mínima ≤ 1024; um botão primário com contraste ≥ 4,5:1; nenhuma perda de edição sem pergunta (testes 1.3–1.6); preferências sobrevivem ao reinício; suíte verde; CRAP e mutação dos módulos puros novos nos limites.

---

## G5: Livro gerado
*Princípio: mudar a marcação sem mudar as partidas.*

| # | Unidade | Tam. | Verificação |
|---|---|---|---|
| 5.1 | Invariante: o texto de lances, comentários e NAGs de cada partida é idêntico ao golden; golden novo de **página inteira** para um caso do corpus (R5-06) | P | Visto falhando ao alterar um lance à mão |
| 5.2 | **B03** Sumário e cabeçalho com o mesmo título e data | P | "??" não aparece em nenhum golden; diferenças esperadas listadas no commit |
| 5.3 | **B01/B02/B13** Folha de rosto (HTML, EPUB, DOCX); `header > h2.game-title`; `nav` nomeado; EPUB com `h2` por capítulo, `pt-BR` e metadados de acessibilidade | M | Contagem de `h2.game-title` = partidas; DOCX começa com o título; visual da partida igual (captura) |
| 5.4 | **B04/B10/B11** Tamanhos em `%`/`em`; regras abaixo de 600 px; `pre` do Merida sem quebra | P | A 375 px `scrollWidth == innerWidth` fora do tabuleiro; tabuleiro Merida com 8 linhas de 8 casas |
| 5.5 | **B05/B06** `:focus-visible`, `.sr-only`, `rel="noopener noreferrer"`, texto extra dos botões de análise | P | Marcação nos golden |
| 5.6 | **B07** `diagram_label(fen, caption, move_san, move_number)` com mate/afogamento/xeque e SAN do livro; FEN em `data-fen`; DOCX `descr` igual (exceção registrada ao não-objetivo) | M | Testes com e sem lance, mate, afogamento, xeque |
| 5.7 | **B07** `figure`/`figcaption` e `details` "Posição em texto" (+ `descr` longo no DOCX); escondido na impressão | M | Lista de peças correta para 3 posições; impressão sem o bloco |
| 5.8 | **B08/B12** Variáveis `--book-*`; comentários como variáveis (30 combinações); avisos em classes; EPUB com variáveis resolvidas | G | Capturas de cada tema antes/depois com diferença ≤ 0,5%; as 10 combinações novas revisadas |
| 5.9 | (opcional, D4) Tema "Noturno" | M | Contraste ≥ 7:1; impressão clara |

**Portão G5:** invariante verde em todos os golden; `epubcheck` (se disponível) sem erros novos; capturas do livro determinísticas; suíte verde.

---

## G2: Estrutura da janela
*Princípio: extrair o que é puro, reorganizar a tela, e só no fim dividir o resto (R5-02).*

| # | Unidade | Tam. | Verificação |
|---|---|---|---|
| 2.1 | **Subtrair:** extrair as funções de texto da prévia (`_inject_*`, `_split_html_body`, `build_viewer_html`, `format_html_for_editor`, `merge/extract_css`) para `preview_html.py`, puro | M | Testes do G0 verdes sem mudança; testes de unidade e mutação do módulo novo |
| 2.2 | **A15/A16** Painel Livro (`QDockWidget` fechável, não flutuante) com `QFormLayout` `WrapAllRows`, seções recolhíveis, Tema + Comentários (usa 1.8), Conteúdo renomeado | G | As 20 escolhas antigas restauradas da v1 aparecem como (tema, comentários) certos; cada campo nomeado pela `QAccessibleInterface` |
| 2.3 | **A13/A25** Fonte (PGN/HTML/CSS) + Prévia, com as 4 faixas de largura e histerese (§4.2); faixas de estado da prévia; `stale_reasons` puro | G | Redimensionar a 1093/950/850 troca o arranjo; o foco na prévia sobrevive à troca (3.2.2); mudar o título marca "desatualizada" |
| 2.4 | **A14** "Inserir diagrama aqui" na barra e nos menus de contexto do HTML e da prévia | P | Com a prévia em foco, Ctrl+D insere no fim da linha correspondente |
| 2.5 | **UI-RF-03/UI-RF-15** Teclado e anúncios: F6/Shift+F6, Ctrl+1…4, `setTabOrder`, `setTabChangesFocus` no PGN, foco ao fechar dock, `announce()`; `PySide6>=6.8` no `pyproject` (anúncio e `setColorScheme`, R5-15) | M | Teste percorre F6 pelas 5 regiões e volta; teste de armadilha; `announce` chamado nos eventos de UI-RF-15 |
| 2.6 | **A19** Título com arquivo e "(editado)" (completa 1.5) | P | Teste do título |
| 2.7 | **Dividir o resto** de `pgn_qt_window.py` em `ui/` (`main_window`, `book_panel`, `preview`, `editors`, `games_dialog`), com `pyproject` (`packages` + `icons`), `UI_MARKERS` (`PGN_To_HTML_2.ui.` = interface) e os testes que fazem `patch` de constantes do módulo (R3-09) | G | Suíte completa **com os lentos** (wheel e executável); maior módulo de `ui/` ≤ 600 linhas |
| 2.8 | Roteiro **NVDA + Narrador** com T1–T5 (antecipado do G6, R5-14) | M | Registro do que foi anunciado em cada passo; achados viram unidades |

**Portão G2** (revisão humana nº 2): `minimumSizeHint().width() ≤ 800`; 0 controles focáveis sem nome (pela `QAccessibleInterface`); toda ação com mnemônico; roteiro com leitor de tela sem bloqueio; capturas a 1280 e 1093 px.

---

## G3: Feedback e fluxo
*Princípio: mostrar o estado em vez de interromper.*

| # | Unidade | Tam. | Verificação |
|---|---|---|---|
| 3.1 | **Núcleo (exceção registrada):** `parse_book` guarda o deslocamento de início de cada partida; `PgnValidationIssue` e os avisos de conversão passam a levar índice e deslocamento (R3-03, R5-08) | M | Teste: partida 3 começa no deslocamento esperado; mutação do núcleo ≥ linha de base |
| 3.2 | **A08** Painel Problemas (`QDockWidget` + `QTableView` com cabeçalhos) alimentado por `ui_messages`; ativar leva ao início da partida (e ao lance, se achado); ícones na margem do PGN e faixa resumida | G | Validação com erro na partida 3 → ativar o item põe o cursor no início da partida 3 |
| 3.3 | **A08** Sucesso na barra de status com "Abrir pasta" e menu "Abrir pasta da última exportação"; nenhum `QMessageBox` de sucesso | P | `grep` sem `QMessageBox.information` de sucesso; teste da ação |
| 3.4 | Erros no padrão o-quê/por-quê/o-que-fazer, detalhes recolhidos | P | Testes de `ui_messages` para sem permissão, inexistente, codificação |
| 3.5 | **A17/A26** Estado vazio, arrastar e soltar, Abrir exemplo, Abrir recente, **Salvar PGN** | M | Soltar um `.pgn` simulado carrega; recentes guardam 8 e descartam os inexistentes; Ctrl+S grava UTF-8 |
| 3.6 | **A21** Chip "Partidas" e diálogo novo; seleção desfeita ao abrir outro arquivo | M | Filtro, contagem, botão "Usar N partidas" desabilitado com 0, reset ao abrir |
| 3.7 | **A07** Exportação com progresso e cancelamento (`export_book` recebe `progress`/`cancel`; PDF por `Popen`) | M | Cancelar uma exportação PDF em andamento termina o subprocesso e mantém o arquivo anterior |
| 3.8 | **A22** Formatos indisponíveis habilitados com explicação ao acionar; `pip` só com pip | P | Com `HAS_DOCX` falso, acionar DOCX mostra a explicação |
| 3.9 | **D7** (se aprovada) PDF a partir do HTML editado, pelo `qt_pdf` | M | Diagrama inserido à mão aparece no PDF |

**Portão G3:** T1–T5 sem caixa modal fora das confirmações de perda; suíte verde.

---

## G4: Aparência
*Princípio: um lugar para cada valor.*

| # | Unidade | Tam. | Verificação |
|---|---|---|---|
| 4.1 | **A20 (subtrair)** Tirar os `setStyleSheet` e cores fixas (incluindo realce e moldura da prévia); Fusion + `apply_appearance` (ordem de §5); alto contraste respeitado | M | Nenhum hex em `ui/` fora de `ui_theme.py`; com alto contraste simulado, nenhuma paleta própria instalada |
| 4.2 | **UI-RF-14** Modo de cor Seguir o Windows / Claro / Escuro | M | `apply_appearance` por esquema confere o fundo de cada região e os papéis do `QPalette` |
| 4.3 | Componentes de §5.4 com todos os estados (variante por propriedade + `set_variant`) | M | Teste por variante e estado (cor de fundo e texto medidas) |
| 4.4 | **Foco** com anel duplo via `QProxyStyle` | M | Captura do botão primário focado nos dois esquemas: anel ≥ 3:1 contra o botão e contra o fundo |
| 4.5 | **D2** Ícones Lucide recoloridos, refeitos na troca de modo; licença registrada | M | Todo `QAction` da barra tem ícone; executável refeito mostra os ícones |
| 4.6 | **UI-RNF-02** Teste automático de texto cortado a 1,5 e 2,0 de escala e com Tamanho do texto 150% (Preferências) | M | Nenhum rótulo cortado |
| 4.7 | Amostra de cor por tema no combo (lê as variáveis do 5.8) | P | Cada tema gera um ícone com a cor de fundo do tema |

**Portão G4:** contraste verificado nos dois esquemas e no alto contraste; nenhum corte a 200%; licenças registradas; desempenho remedido.

---

## G6: Polimento e verificação
*Princípio: verificar com gente e com leitor de tela, não só com testes.*

| # | Unidade | Tam. | Verificação |
|---|---|---|---|
| 6.1 | Passada completa de texto (§8): tabela antes → depois de todos os textos visíveis | M | Varredura automática (acentos, "(s)", "!", termos proibidos do glossário) |
| 6.2 | Roteiro NVDA + Narrador final (T1–T5) | P | Registro; nenhum bloqueio |
| 6.3 | **Teste de uso** com 2 pessoas que nunca viram o programa, T1 e T3, comparando T1 com a versão antiga (tag do 0.0) | M | Portão: 2 de 2 concluem T1 e T3 sem ajuda; tempos registrados, não reprovam (R5-14) |
| 6.4 | README com capturas novas e mapa "onde foi parar"; `CHANGELOG.md` | P | Links e imagens conferidos |
| 6.5 | Executável refeito e testado (ícones, temas, modo de cor) — **só depois de resolvida a licença das fontes de xadrez** (D6, `10-pendencias.md`) | P | `test_f8_distribuicao.py` verde; abertura manual do `.exe` |

**Portão G6** (revisão humana nº 3): UI-RNF-01 conferido por teste e à mão; nenhum achado 🔴 aberto; registro final `docs/interface-grafica/04-portao-final.md`.

---

## G7: Requisitos da spec que ficaram sem unidade
*Achados em 2026-12-04 cruzando os requisitos da §6 da spec com o código: estavam na spec, mas nenhuma unidade do G0–G6 os pegou.*

| # | Requisito | O que faltava | Estado |
|---|---|---|---|
| 7.1 | UI-RF-09 Editores | Números de linha, linha atual destacada, Localizar numa barra embutida com "3 de 12" (era uma caixa de diálogo), Quebrar linhas por editor e lembrado, realce do PGN (tags, comentários, NAGs, números) | Feita (PR #40) |
| 7.2 | UI-RF-03 Teclado | Alternativa ao arrasto do divisor: Ver ▸ Ampliar a fonte / Ampliar a prévia / Dividir igualmente; a barra de ferramentas fora do Tab (Exportar e o chip recebiam o foco inicial) | Feita: Ver ▸ Ampliar a fonte, Ampliar a prévia, Dividir igualmente; a barra fora do Tab veio com a 7.1 |
| 7.3 | UI-RF-10 Abrir | Vários arquivos soltos são juntados na ordem, com aviso (hoje só o primeiro abre); editar o PGN até mudar o número de partidas desfaz a seleção, com aviso | Feita |
| 7.4 | UI-RF-11 Painel Livro | Dica "Vale na próxima geração" nas opções que só valem ao gerar | Feita |
| 7.5 | UI-RF-06 Não perder trabalho | Com o HTML editado, os itens EPUB, DOCX e PDF dizem "(sem as edições do HTML)" | Feita (a barra continua "Exportar PDF") |
| 7.6 | UI-RF-04 Progresso | Tempo decorrido depois de 1 s | Feita ("· 5 s", "· 1 min 15 s") |
| 7.7 | UI-RF-05 Problemas | Marca na margem do editor PGN, na linha do problema | Feita: círculo para erro, triângulo para aviso, dica com o problema; some ao editar |
| 7.8 | UI-RF-07 Preferências | Gravação adiada 500 ms | Feita, e sempre ao fechar |

## Esforço

| Fase | Unidades | Estimativa (dias) |
|---|---|---|
| G0 | 7 | 7–8 |
| G1 | 15 | 10–11 |
| G5 | 9 (8 sem a opcional) | 6,5–7,5 |
| G2 | 8 | 11–13 |
| G3 | 9 (8 sem D7) | 8–9 |
| G4 | 7 | 6–7 |
| G6 | 5 | 3–4 |
| **Total** | | **52–60 dias de trabalho**, incluindo as revisões humanas. A versão 1 deste roadmap não trazia total; a soma nominal dela dava cerca de 38 dias e deixava de fora os testes de caracterização, a migração de testes, a mudança de núcleo do painel Problemas e os itens da spec sem unidade (R5-01, R5-09) |

## MVP (≈ 18 dias)

Se o objetivo for o maior ganho no menor tempo, a ordem é esta, e cada item já está numa fase acima. A revisão 5 estimou o MVP em 11–13 dias; somando os tamanhos das unidades abaixo dá cerca de 18, porque o MVP agora inclui a caracterização (0.2) e o `conftest` (0.1), sem os quais o resto não é seguro.

1. **0.0, 0.1, 0.6** pré-requisitos, `conftest` e decisões
2. **0.2** caracterização (sem ela, nada do G2 é seguro)
3. **1.1–1.7** não perder trabalho
4. **1.8–1.9** temas e preferências no formato final
5. **1.10–1.15** ações, menus, barra, progresso, motor, fonte dos editores, textos
6. **5.2, 5.4, 5.5, 5.6** sumário coerente, leitura no celular, foco e links, texto alternativo
7. **2.3** (só a prévia ao lado e as faixas de largura, sem o painel em dock) e **2.5** sem F6
8. **3.3, 3.5 (só arrastar e Salvar PGN)**

Fica para depois do MVP: painel Livro em dock, painel Problemas, diálogo novo de partidas, tokens aplicados (Fusion, modo escuro, ícones), variáveis CSS e descrição longa dos diagramas, divisão final em `ui/`, testes de uso.

---

## Rastreabilidade

| Achado | Requisito | Unidades |
|---|---|---|
| A01–A04 | UI-RF-01, UI-RF-02, UI-RF-03 | 1.10, 1.11 |
| A05 | UI-RNF-01 | 2.2, 2.5 |
| A06, A07 | UI-RF-04 | 1.12, 3.7 |
| A08 | UI-RF-05 | 3.1–3.4 |
| A09 | UI-RF-06 | 1.1–1.3, 1.5 |
| A10 | UI-RF-07 | 1.9 |
| A11 | UI-RF-08 | 1.13 |
| A12 | UI-RF-09 | 1.14 |
| A13 | UI-RF-12 | 2.3 |
| A14 | UI-RF-09 | 2.4 |
| A15, A16 | UI-RF-11 | 1.8, 2.2 |
| A17 | UI-RF-10 | 3.5 |
| A18 | §8 | 1.15, 6.1 |
| A19 | UI-RF-10 | 1.5, 2.6 |
| A20 | UI-RF-14 | 4.1, 4.2 |
| A21 | UI-RF-13 | 3.6 |
| A22 | UI-RF-02 | 3.8 |
| A23 | UI-RF-06, D7 | 1.7, 3.9 |
| A24 | UI-RF-06 | 1.2, 1.4 |
| A25 | UI-RF-12 | 2.3 |
| A26 | UI-RF-10 | 3.5 |
| A27, A28 | UI-RF-06, UI-RF-09 | 0.2, 1.6 |
| B01, B02, B13 | UI-RF-20 | 5.3 |
| B03 | UI-RF-21 | 5.2 |
| B04, B10, B11 | UI-RF-23 | 5.4 |
| B05, B06 | UI-RF-24 | 5.5 |
| B07 | UI-RF-24 | 5.6, 5.7 |
| B08, B12 | UI-RF-22 | 5.8 |
| B09 | UI-RF-25 | 5.9 |
