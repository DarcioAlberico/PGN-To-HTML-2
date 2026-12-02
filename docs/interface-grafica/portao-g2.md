# Interface Gráfica: portão do G2

Data: 2026-12-02. Ramo: `interface/g2` (PR #21), sobre `main` com o MVP (#17). Referências: [02-roadmap.md](02-roadmap.md) §G2, [portao-mvp.md](portao-mvp.md).

| Janela a 1280×720 | No notebook de referência, 1093×650 (dock recolhido, botão "Dados do livro") |
|---|---|
| ![1280](imagens/portao-g2/janela-1280x720-previa.png) | ![1093](imagens/portao-g2/janela-1093x650-previa.png) |

## Unidades

| Unidade | Estado | Resumo |
|---|---|---|
| 2.1 Texto da prévia puro | Feita | `preview_html.py`; a janela só chama |
| 2.2 Painel em dock | Feita | `BookDock` fechável e fixo; seções recolhíveis com resumo e nome "aberta/recolhida"; seções e posição do dock lembradas |
| 2.3 Estados da prévia | Feita | Faixa vazia / gerando / desatualizada / falha; `stale_reasons` e `stale_sentence` puros |
| 2.4 Inserir diagrama pelos menus | Feita | Prévia: "Inserir diagrama depois deste lance" e "Mostrar no HTML"; editor HTML: "Inserir diagrama aqui" |
| 2.5 Teclado e anúncios | Feita | F6/Shift+F6 entre regiões com memória do foco; `a11y.announce` (QAccessibleAnnouncementEvent) nos eventos do UI-RF-15; ordem de Tab fixada por teste; `PySide6>=6.8` |
| 2.6 Título | Feita no MVP | `<arquivo> (editado) — PGN → Livro de Xadrez` |
| 2.7 Pacote `ui/` | Feita | 8 mixins + `widgets`; `pgn_qt_window.py` é fachada; `pyproject` e `ub_summary` atualizados |
| 2.8 Roteiro com NVDA e Narrador | **Pendente** | Precisa de uma pessoa com leitor de tela (roteiro abaixo) |

## Medições

| Critério do portão | Resultado |
|---|---|
| `minimumSizeHint().width() ≤ 800` | **730 px** com o dock fechado; **976 px** com ele aberto. O dock fecha sozinho abaixo de ~1200 px, então a janela chega a 800. Com o dock forçado aberto (Ctrl+1), o mínimo é 976 |
| 0 controles focáveis sem nome (pela `QAccessibleInterface`) | **0** de 30, com a janela larga e um livro gerado. Exceção prevista (R3-06): o widget interno do Chromium, cujo nome é o título da página |
| Toda ação com mnemônico | Sim (teste de `ui_actions`) |
| Maior módulo de `ui/` ≤ 600 linhas | **562** (`ui/layout.py`) |
| Testes | **565 passed, 7 skipped**, código de saída 0; lentos de distribuição **16 passed**; executável refeito **21 passed** |
| Mutação | `preview_html` + `ui_actions`: **95%** (132 de 139; 7 equivalentes ou inalcançáveis) |
| CRAP ≥ 10 | Nenhuma função nova acima; `_build_book_panel` no limite (10,0, cobertura 100%). As demais vêm de antes (`format_for_editor` 15, `selecionar_partidas` 16, `open_cover_editor` 16,3, `copy_current_support_files` 10,1) |
| Desempenho | Abrir **0,88 s**; trocar o tema com 50 partidas **97 ms**; maior bloqueio com 300 partidas **242 ms** (meta de 100 ms ainda não cumprida, como no G0) |

## Achado: a saída dos testes

Com todos os testes passando, o processo terminava com violação de acesso na desmontagem do Qt. A bisseção, desfazendo um trecho da 2.5 por vez, mostrou que nenhum trecho sozinho era a causa: mudanças inofensivas mudam a ordem em que o Python desmonta os objetos do Qt da janela compartilhada (UI-RNF-09). O `conftest` agora termina a sessão com `os._exit(código do pytest)`, depois de gravar a cobertura. Uma falha de teste continua saindo com 1.

## Roteiro com leitor de tela (2.8, para você)

Com o NVDA (ou o Narrador, Win+Ctrl+Enter) ligado, só com o teclado:

1. **T1:** Ctrl+O, abrir um `.pgn`; F5; esperar "Livro gerado: N partidas"; Ctrl+Shift+P, salvar. Tem de ouvir "Livro exportado".
2. **Regiões:** F6 três vezes. Tem de passar por Livro, Fonte e Prévia, e cada uma deve se anunciar.
3. **Painel:** Ctrl+1; Tab pelos campos. Cada campo deve ter nome; Enter numa seção deve dizer "recolhida/aberta".
4. **Erro de campo:** marcar "Usar análise com motor" sem executável. Tem de ouvir o erro na hora.
5. **Prévia desatualizada:** mudar o título e sair do campo. Tem de ouvir "Prévia desatualizada: título mudou."

Anote o que não foi anunciado ou foi anunciado errado; cada item vira uma unidade.
