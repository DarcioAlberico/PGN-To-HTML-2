# G0: base de medição e rede de proteção. Resultado e portão

Data: 2026-12-02. Ramo: `interface/g0-base` (worktree separado, `PGN-To-HTML-2-gui`). Roadmap: [02-roadmap.md](02-roadmap.md), fase G0.

## Decisões do usuário (0.6)

| Decisão | Escolha |
|---|---|
| D1 Cor de destaque | **Azul `#1F5FBF`** |
| D2 Ícones | Lucide (ISC), como recomendado |
| D3 Prévia ao lado por padrão | **Sim** |
| D4 Modo escuro do livro agora | Depois (fora do MVP), como recomendado |
| D5 Folha de rosto também no DOCX e no EPUB | Sim, como recomendado |
| D6 Fontes do livro | Do sistema; a licença das fontes de xadrez segue pendente (bloqueia redistribuir o executável) |
| D7 EPUB/DOCX/PDF a partir do HTML editado | **Não: sempre do modelo.** O aviso "(sem as edições do HTML)" (1.7) fica permanente, e a unidade 3.9 sai do G3 |
| D8 Marcadores no PDF | Não agora, como recomendado |
| D9 Toast | Não; só a barra de status, como recomendado |

## Entregas

| Item | O que mudou |
|---|---|
| 0.0 Pré-requisitos | `melhorias/pendencias` em `main` (PR #9). Tag `v2-ui-antiga` em `7285611` (local; vai junto com o PR). Executável atual guardado fora do repositório em `C:\Python-Chess2\PGN-To-HTML-v2-ui-antiga` (543 MB): a linha de comando responde e a janela abre. `docs/interface-grafica/` versionado. As referências a `tools/check.py` já diziam que ele não existe |
| 0.1 `conftest` robusto | Antes de qualquer import do Qt: `APPDATA` temporário (nenhum teste lê ou grava as preferências reais), offscreen, Chromium `--disable-gpu`, fontes do Windows. `shared_window()`: uma janela por sessão, nunca destruída, criada com a fonte da interface fixa; `reset_window()` entre testes. As 3 janelas que a suíte criava viraram 1; fechar a janela é testado num processo filho (`tests/janela_fechar.py`) |
| 0.2 Caracterização | `tests/test_caracterizacao_janela.py`: 80 testes em 7 classes (sincronização prévia↔HTML, montagem da prévia, prévia parcial, temas e CSS, diagrama no cursor, validação, diálogo de partidas), na janela compartilhada, com o Chromium e os diálogos substituídos. Escrito por um subagente e revisado e medido por mim. Comportamento atual estranho fica fixado com o comentário `caracterizacao: comportamento atual`. O **A27 se confirma** (inserir diagrama logo depois de clicar na prévia apaga a linha selecionada): `expectedFailure` com o comportamento certo da spec |
| 0.3 `ui_theme.py` | Tokens de §5.1–5.3, puros. `USED_PAIRS`: cada par de cores usado, com o mínimo (4,5:1 texto; 3:1 borda, foco e componente), medido nos dois esquemas. Ver achados abaixo |
| 0.4 `tools/ui_snapshot.py` | Capturas do livro (determinísticas) e da janela (para os olhos), conforme UI-RNF-08 |
| 0.5 `tools/ui_perf.py` | Medidor de UI-RNF-03, um processo por medida |

## Achados

1. **`text.disabled` da spec não cumpria a própria regra.** `#6B7480` dá 4,42:1 sobre `bg.window`; a spec pede ≥ 4,5:1. Agora `#69727E` (4,55:1).
2. **Localizar no escuro.** As cores de realce ficam entre 3,2 e 4,2:1 sobre `editor.find.match` escuro, e escurecer o fundo o confunde com a linha sincronizada (1,0:1). Decisão: dentro de um resultado de Localizar o texto vai em `text.primary`.
3. **As 10 cores de realce** (`code.*`, `pgn.*`), que a spec descrevia só como "≥ 4,5:1", foram escolhidas e medidas sobre a superfície, a linha atual e a linha sincronizada.
4. **A janela não cabe em 1280 px.** Pedida a 1280×720, ela sai com **1963 px** de largura: é o achado A01, que o G1 resolve (meta: largura mínima ≤ 1024).
5. **Capturas offscreen.** Sem `QT_QPA_FONTDIR`, os textos da janela saem como quadradinhos. No livro, a barra de rolagem mudava a largura útil em 15 px, e redimensionar depois de carregar deixava blocos sem texto que passavam por "estáveis". Corrigido na ferramenta; o teste exige duas execuções iguais byte a byte e com conteúdo.
6. **A prévia não acompanha o tema com 50 partidas.** 50 partidas dão 62 mil caracteres, acima do limite de "documento grande" (45 mil ou 900 linhas, M25); a prévia só muda com Atualizar Viewer. É cerca de 36 partidas.
7. **Dois defeitos reais na prévia, achados pela caracterização e corrigidos** (com teste): a fonte Merida nunca carregava na prévia (procurada em `<raiz>/Fonts`, que deixou de existir em F8.1 — regressão minha —, e com `format(...)` duplicado, o que invalida o `@font-face`); e escolher uma partida no combo Partida nunca rolava, porque `scroll_viewer_to_anchor` tinha uma barra dupla numa string crua e levantava `re.error` sempre.
8. **Cobertura e falha de segmentação.** Medida só com os testes de janela sob o `coverage`, o processo termina com falha de segmentação na saída (a janela nunca destruída cai no fim do interpretador) e os dados se perdem. Sem o `coverage`, ou com a suíte inteira (o que o crapper roda), a saída é limpa (código 0). Medir a cobertura sempre com a suíte inteira.

## Linha de base

### Desempenho (UI-RNF-03)

| Medida | Linha de base (2 execuções) | Meta (vale a partir do G1) |
|---|---|---|
| Abrir a janela | 0,82–0,85 s | ≤ 1,5 s (já cumpre) |
| Trocar o tema com 50 partidas | 113–123 ms, **com Atualizar Viewer** (sozinha, a prévia não muda: achado 6) | ≤ 500 ms |
| Maior bloqueio da thread da UI, 300 partidas | **259–266 ms** | ≤ 100 ms (não cumpre) |

Medido com `python tools/ui_perf.py` (cada medida num processo novo), nesta máquina, sem outra carga.

### Capturas (UI-RNF-08)

Em [`imagens/portao-g0/`](imagens/portao-g0/), geradas por `python tools/ui_snapshot.py todas`:

- `janela-1280x720-pgn.png`, `janela-1280x720-previa.png`, `janela-1093x650-pgn.png`, `janela-1093x650-previa.png`: a janela atual (pedida nesses tamanhos, ela sai com 1963 px de largura; achado 4). Prévias com 121–124 cores.
- `livro-classic-375.png` e `livro-classic-1280.png`: amostras do livro. As 40 capturas do livro (20 temas × 2 larguras, 6,9 MB) não vão para o repositório: são determinísticas e se refazem a partir da tag `v2-ui-antiga` com `python tools/ui_snapshot.py livro --out PASTA`.

## Medições do portão

| Critério | Resultado |
|---|---|
| Capturas da linha de base | 4 da janela e 40 do livro, todas com conteúdo; livro idêntico byte a byte entre execuções (`test_ui_snapshot`) |
| Caracterização ≥ 80% | **97,2%** das linhas das 42 funções caracterizadas (suíte inteira sob `coverage`); `pgn_qt_window.py` inteiro foi de 56% a **90,9%**. CRAP ≥ 10 no projeto caiu de 25 para **10** (núcleo: 2, os mesmos) |
| Tokens testados | `test_ui_theme`: 11 testes; mutação de `ui_theme` **94,4%** (o sobrevivente, `<=` por `<` no limite 0,03928, é equivalente: nenhuma cor de 8 bits cai nele); trocar um valor à mão para um que não passe derruba o teste (feito com `accent.fg` escuro: 1,00:1) |
| Decisões tomadas | D1–D9, acima |
| Testes | **359 passed, 7 skipped, 1 xfailed** (o A27), código 0. Duplicação: 0 pares. ruff F/E9: 0 |

## Revisão humana nº 1 (5 itens)

1. As capturas da janela mostram a janela atual inteira, com textos legíveis e a prévia com o livro.
2. A largura da janela a 1280 px (achado 4) é o problema que você vê no uso.
3. As cores de `ui_theme.py` (azul de destaque, cinzas) são as da proposta em `imagens/proposta-janela-*.png`.
4. As duas correções de cor (achados 1 e 2) são aceitáveis.
5. O comportamento da prévia com muitas partidas (achado 6) é o que você espera manter, ou vira uma unidade do G2.
