# Interface Gráfica: portão do MVP

Data: 2026-12-02. Ramo: `interface/mvp`, sobre `main` (G0 já mesclado no PR #13; leitura com acentos no #14). Referências: [02-roadmap.md](02-roadmap.md) §MVP, [01-spec.md](01-spec.md), [portao-g0.md](portao-g0.md).

Decisões usadas: as do usuário registradas no G0 (D1 azul `#1F5FBF`; D3 prévia ao lado; D7 exportações sempre do modelo, com o aviso permanente; D9 sem toast, só a barra de status).

## Antes e depois

| | Antes (tag `v2-ui-antiga`) | Depois |
|---|---|---|
| Janela | ![antes](imagens/atual-janela.png) | ![1280×720](imagens/portao-mvp/janela-1280x720-previa.png) |
| Notebook 1366 px a 125% (1093×650) | Não cabia: 1963 px de largura mínima | ![1093×650](imagens/portao-mvp/janela-1093x650-previa.png) |

## Unidades do MVP

| Unidade | Estado | Onde |
|---|---|---|
| 0.0, 0.1, 0.2, 0.6 | Feitas no G0 (outra sessão) | PR #13 |
| 1.1–1.7 Ninguém perde trabalho | Feitas | `MainWindow` com guarda de fechamento; estado de edição por documento; gerar e cancelar mantêm o livro anterior; confirmações de HTML, CSS e fechamento; CSS aplicado sem apagar o desfazer; A27 corrigido; aviso permanente nas exportações (D7) |
| 1.8 Tema × comentários | Feita | `theme_presets.py`; dois combos; as 20 chaves antigas geram o mesmo CSS (40 casos por sha1) |
| 1.9 Preferências v2 | Feita | `settings_schema.py`; tema, comentários, diagramas, conteúdo, prévia, recentes e geometria lembrados |
| 1.10–1.11 Ações, menus e barra | Feitas | `ui_actions.py` (25 ações); 6 menus; barra com Abrir PGN, **Gerar livro** (único primário, vira Cancelar), Exportar (botão dividido), Abrir no navegador, chip de partidas |
| 1.12 Progresso | Feita | Barra só durante o trabalho, determinada pelo "N/M" do worker |
| 1.13 Motor | Feita | Erro no campo (texto e `accessibleDescription`) e aviso no resultado |
| 1.14 Fonte dos editores | Feita | Cascadia Mono → Consolas → monoespaçada do sistema |
| 1.15 Textos | Feita | `plural()`; sem "(s)", "!" nem "Aviso"; rótulos do glossário |
| 5.2, 5.4, 5.5, 5.6 Livro | Feitas | Sumário igual ao cabeçalho (HTML e DOCX); tamanhos relativos e regras abaixo de 600 px; foco visível, `noopener`, texto só para leitor de tela; texto alternativo com o lance e o estado (mate, afogamento, xeque) |
| 2.3 Prévia ao lado e faixas de largura | Feita (sem dock) | Painel lateral "Dados do livro / Aparência / Conteúdo e análise"; abas PGN/HTML/CSS; prévia ao lado; abaixo de ~1200 px o painel recolhe (botão "Dados do livro" e Ctrl+1), abaixo de ~1000 px a prévia vira aba |
| 2.5 Teclado, sem F6 | Parcial | Ctrl+1/2/3; Tab sai do editor de PGN; mnemônicos sem colisão com os menus; nomes acessíveis. **Falta:** `setTabOrder` explícito entre regiões e F6 |
| 3.3 Resultado no status | Feita | "Livro exportado: …" com **Abrir pasta**; sucesso sem caixa |
| 3.5 Abrir, arrastar, salvar | Feita (parcial do 3.5) | Arrastar `.pgn`/`.txt` na janela ou no editor; Salvar PGN (Ctrl+S) e Salvar como; Abrir recente; abrir outro arquivo desfaz a seleção de partidas. **Falta:** "Abrir exemplo" e o estado vazio com botões (há só o texto de orientação no editor) |

## Medições do portão

| Critério | Resultado |
|---|---|
| Testes | **509 passed, 7 skipped** (suíte inteira; os 7 são os lentos); ruff F/E9 limpo |
| Largura mínima | **974 px** com o painel aberto, **734 px** com ele recolhido (antes **1963**). O portão do G1 pedia ≤ 1024; o UI-RF-01 pede ≤ 800 e é atingido porque o painel recolhe abaixo de ~1200 px |
| Botão primário | 1 ("Gerar livro"), branco sobre `#1F5FBF` = 6,09:1. Os 5 botões abaixo de AA saíram |
| Mutação dos módulos puros novos | `theme_presets`, `settings_schema`, `ui_actions`, `ui_messages`: **54 de 54 mortos (100%)**, depois de 15 sobreviventes (72%) mortos por testes novos; dois mutantes conferidos à mão |
| CRAP ≥ 10 | Nenhuma função nova do MVP. Na janela restam 6, todas anteriores (`build_viewer_html`, `open_cover_editor`, `selecionar_partidas`, `format_html_for_editor`, `_rewrite_viewer_diagram_urls`, `copy_current_support_files`). No núcleo, 14, nenhuma do MVP: as ferramentas `tools/ui_snapshot`, `ui_perf` e `ub_summary` (rodam em subprocesso e o `coverage` não as vê), o editor de capas e três antigas (`analyze_game`, `validate_pgn`, `write_epub_file`) |
| Duplicação (dryer) | **0** candidatos |
| Desempenho (`tools/ui_perf.py`) | Abrir **0,86 s** (G0: 0,82–0,85); trocar o tema com 50 partidas **104 ms** (G0: 113–123); maior bloqueio com 300 partidas **247 ms** (G0: 259–266, meta ≤ 100 continua não cumprida) |
| Capturas | `tools/ui_snapshot.py janela` a 1280×720 e 1093×650: prévia com 313 e 206 cores (mínimo 16) |

## Achados no caminho

- **A23 confirmado pelo teste:** exportar PDF com o HTML editado agora diz que as edições não entram.
- **Caminho de arquivo solto com "/"**: o Qt entrega o caminho com barras normais, e o mesmo arquivo podia entrar duas vezes nos recentes. Corrigido com `os.path.normpath`.
- **O tema não clássico travava o estilo de diagrama:** com `css_user_modified`, escolher um tema diferente de Clássico fazia a troca de estilo de diagrama não atualizar mais o CSS. Com o estado de edição por documento, só o CSS editado à mão fica preso.
- **Legenda "Pretas jogam" numa posição de xeque-mate** (17. Rd8# da Ópera): agora "Xeque-mate".
- **O HTML de 50 partidas cresceu de 62 mil para 72,7 mil caracteres** (texto só para leitor de tela, `data-fen`, texto alternativo). Continua acima do limite de "documento grande" (45 mil), como antes.

## O que ficou fora do MVP

Painel Livro como dock, painel Problemas, diálogo novo de partidas, tokens aplicados com Fusion e modo escuro, ícones, variáveis CSS e descrição longa dos diagramas, divisão em `ui/`, F6, `setTabOrder`, "Abrir exemplo", passada completa de texto (a prévia ainda diz "Preview" no status), testes de uso e roteiro com NVDA.

## Desvio das regras

Na unidade da reestruturação (menus, barra, painel e prévia ao lado), os testes foram escritos **depois** do código: a mudança mexeu em quase todo o `_build_ui`. O comportamento antigo que importava já estava fixado pelos 80 testes de caracterização do G0, que continuam passando, com a prévia em aba nos testes que dependem dela escondida.

## Revisão humana (5 itens)

1. A janela cabe no seu monitor e no notebook, sem nada cortado?
2. "Gerar livro" é o primeiro lugar para onde o olho vai?
3. As opções do painel lateral estão onde você as procuraria?
4. Exportar PDF em dois cliques (Exportar ▸ PDF, ou o botão quando PDF já é o padrão) está bom?
5. Algum texto da janela soa estranho?
