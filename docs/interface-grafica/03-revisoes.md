# Interface Gráfica: registro das 5 revisões

Data: 2026-12-02. Objeto: a versão 1 de [01-spec.md](01-spec.md) e [02-roadmap.md](02-roadmap.md). Resultado: a versão 2 dos dois documentos, que cita em cada mudança o achado `Rn-xx` que a motivou.

## Método

Cinco revisões independentes, feitas em paralelo, cada uma com uma lente e sem ver as conclusões das outras (para não ancorar). Todas receberam os dois documentos, os wireframes e o código, com a instrução de conferir cada afirmação da spec contra o código e citar arquivo:linha.

| # | Lente | Base | O que executou |
|---|---|---|---|
| R1 | Usabilidade e fluxo (T1–T5 passo a passo, estados, responsividade) | Skill de crítica de design | Leitura do código e dos wireframes |
| R2 | Acessibilidade WCAG 2.2 AA (janela Qt no Windows e livro HTML/EPUB) | Agente de acessibilidade + skill WCAG 2.2 | Contrastes calculados à mão para todos os tokens |
| R3 | Viabilidade técnica PySide6 6.11 e testabilidade | Engenharia Qt | Cerca de 70 verificações executadas: APIs, capturas offscreen, segfault do WebEngine, `printToPdf`, `QAccessibleInterface`, `restoreGeometry`, atalhos |
| R4 | Sistema de design, texto da interface (pt-BR) e coerência interna | Skills de design system e UX copy | Contrastes dos pares usados de fato; conferência de `STYLE_PRESETS` e `chess_diagrams` |
| R5 | Plano: sequência, tamanho, portões, riscos e MVP | Revisão adversarial | Cobertura medida de `pgn_qt_window.py` (56%); estado do Git; `pyproject` e `ub_summary` |

Depois das revisões, cada afirmação factual decisiva foi reconferida no repositório antes de entrar na versão 2: as 20 chaves de `STYLE_PRESETS` e os dois CSS de comentário, a inexistência de `tools/check.py`, `packages = ["PGN_To_HTML_2"]`, `UI_MARKERS` e o caminho de `insertText` sobre a seleção.

## Resumo

| Revisão | 🔴 | 🟡 | 🟢 | Aceitos | Parciais | Rejeitados |
|---|---|---|---|---|---|---|
| R1 Usabilidade | 5 | 9 | 1 | 14 | 1 | 0 |
| R2 Acessibilidade | 5 | 9 | 1 | 13 | 2 | 0 |
| R3 Viabilidade | 3 | 10 | 2 | 15 | 0 | 0 |
| R4 Design e texto | 3 | 11 | 1 | 13 | 2 | 0 |
| R5 Plano | 5 | 8 | 2 | 12 | 3 | 0 |
| **Total** | **21** | **47** | **7** | **67** | **8** | **0** |

Contando os achados repetidos entre revisões (abaixo) uma vez só, sobram cerca de 55 problemas distintos.

### Convergências: o mesmo problema achado por lentes diferentes

| Problema | Achado por | Efeito na versão 2 |
|---|---|---|
| Edições do HTML não chegam a EPUB/DOCX/PDF | R1-01, R4-02 | Achado novo **A23** 🔴; UI-RF-06; decisão **D7**; unidades 1.7 e 3.9 |
| Trocar o tema apaga o CSS editado | R1-04, R4-03 | **A24** 🔴; confirmação em UI-RF-06; unidade 1.4 |
| Não há "Salvar PGN" | R1-10, R4-03, R4-04 | **A26**; Arquivo ▸ Salvar PGN (Ctrl+S); unidade 3.5 |
| Temas: 20 chaves e 3 estilos de comentário, não 16 e 2 | R4-01, R5-04 | **A16** corrigido; Comentários com 3 valores; `split_preset` puro (1.8) |
| Painel Problemas promete "linha 14", que não existe nos dados | R3-03, R5-08 | Exceção registrada ao não-objetivo; unidade de núcleo 3.1; o painel leva ao início da partida |
| Limite da barra só com ícones: 1100 ou 900 px | R1-05, R3-15, R4-12 | Tabela única de faixas de largura (§4.2) |
| Botões da barra de ferramentas fora do Tab | R2-04, R3-06 | Conflito resolvido abaixo |
| Toast que some em 6 s | R2-08, R4-13, R5-10 | Toast virou opcional (D9); tudo na barra de status e no menu |
| Anúncio ao leitor de tela | R2-02, R3-06 | UI-RF-15 com `QAccessibleAnnouncementEvent` (existe no 6.11) |
| Anel de foco invisível no botão primário | R2-03, R4-10 | Anel duplo (`focus.gap` + `focus.ring`) via `QProxyStyle` |
| `border.control` abaixo de 3:1 em `window` e `subtle` | R2-05, R4-10 | `#7A8493` nos dois esquemas; teste por par usado |
| Texto alternativo "Td8#": notação diferente do livro e "pretas jogam" depois de mate | R2-11, R4-15 | SAN do livro; mate, afogamento e xeque tratados |
| `nav` do EPUB já lista as partidas (teste da 5.3 não nasceria falhando) | R2-13, R3-10, R5-07 | B02 corrigido; teste trocado por contagem de `h2.game-title` |
| Diagramas não cabem em controle segmentado (lista dinâmica) | R1-13, R4-05 | Combo; wireframe refeito |
| G5 "em paralelo" tem dependências escondidas | R4-14, R5-05 | G5 em série depois do G1; amostra de cor foi para o G4 (4.7) |
| Subpacote `ui/` fora do wheel e contado como núcleo | R3-09, R5-02 | Unidade 2.7 ajusta `pyproject` e `UI_MARKERS`, rodando os testes lentos |
| `tools/check.py` não existe | R3-09, R5-11 | Referências trocadas pelas ferramentas reais (0.0) |

### Conflitos entre revisores e como foram resolvidos

| Tema | Posições | Decisão |
|---|---|---|
| Barra de ferramentas no Tab | R2-04: tornar os botões focáveis (`StrongFocus`). R3-06: no Windows, barras não entram no Tab | **R3.** Segue a convenção do Windows; o critério 2.1.1 é atendido porque toda ação da barra está num menu com mnemônico e atalho. O Tab fica mais curto e previsível |
| Nome acessível dos botões de análise no livro | Spec v1: `aria-label` longo. R2-15: texto `.sr-only` dentro do link | **R2-15.** O texto visível continua no nome (2.5.3) e sobrevive à tradução automática e ao EPUB |
| Marca de edição no título | R4-12: `setWindowModified` + `[*]` (padrão do Qt). R2-10: "•" e "*" são lidos como símbolo | **"(editado)"**, legível por leitor de tela. O padrão do Qt seria "asterisco" |
| Nome do modo de simulação da prévia | R4-06: "Leitor de e-book" na prévia **e** no tema renomeado | **Parcial.** O tema vira "Leitor de e-book"; a prévia usa "Tela estreita", senão a colisão que o achado queria eliminar voltaria |
| Estimativa do MVP | R5: 11–13 dias | **≈ 18 dias.** A soma dos tamanhos das unidades escolhidas, com a caracterização (0.2) e o `conftest` (0.1), que o próprio R5 exige |
| "Gerar livro" desabilitado sem PGN | Spec v1: desabilitado com dica. R2-01: dica em controle desabilitado é inacessível | **R2-01.** Fica habilitado; acionado sem PGN, põe o foco no editor e anuncia o motivo |

---

## R1: Usabilidade e fluxo

Veredito: a arquitetura resolve a primeira impressão, mas a v1 descrevia fluxos que o código não cumpre (edições do HTML, gerar apagando o anterior, prévia desatualizada sem aviso) e deixava sem especificação o modo estreito, justamente o do notebook de referência.

| ID | Grav. | Achado | Decisão | Onde entrou |
|---|---|---|---|---|
| R1-01 | 🔴 | Edições do HTML não vão para EPUB/DOCX/PDF; "Exportar" trata os formatos como iguais | Aceito | A23; UI-RF-06; D7; 1.7, 3.9 |
| R1-02 | 🔴 | Gerar apaga o livro anterior antes de terminar; cancelar deixa tudo vazio | Aceito | A09; UI-RF-06; 1.3 |
| R1-03 | 🔴 | Falta o estado "livro desatualizado"; formatos saem com títulos diferentes | Aceito | A25; UI-RF-12 (`stale_reasons`); 2.3 |
| R1-04 | 🔴 | Trocar o tema apaga o CSS editado | Aceito | A24; UI-RF-06; 1.4 |
| R1-05 | 🔴 | Abaixo de 1100 px o layout fica pior que o atual; contradição 1100/900 | Aceito | §4.2 (4 faixas, histerese); wireframe 1093×650 |
| R1-06 | 🟡 | Sincronização e prévia parcial indefinidas com o HTML em aba | Aceito | UI-RF-12 (regras de clique, "Mostrar no HTML", parcial segue "Ir para") |
| R1-07 | 🟡 | T5 mais longo; inserir diagrama depois do clique substitui a linha | Aceito | A27; UI-RF-09; 0.2 (`xfail`), 1.6, 2.4 |
| R1-08 | 🟡 | Exportar ganhou um clique; não dizia se exige gerar antes | Aceito | UI-RF-02 (botão dividido, gera se preciso, diálogo sempre) |
| R1-09 | 🟡 | Gerar→Cancelar no mesmo lugar sem proteção | Aceito | UI-RF-02 (600 ms, F5 inerte, "Cancelando…") |
| R1-10 | 🟡 | Não há Salvar PGN; T3 termina sem gravar | Aceito | A26; §4.3; UI-RF-10; 3.5 |
| R1-11 | 🟡 | Avisos em linha e Problemas sem regras de volume e atualização | Aceito | UI-RF-05 (margem + faixa resumida, "pode estar desatualizado") |
| R1-12 | 🟡 | Dois controles de "partida" confundíveis; seleção velha ao abrir outro arquivo | Aceito | "Ir para ▾"; UI-RF-10; 3.6 |
| R1-13 | 🟡 | Diagramas não cabem em controle segmentado | Aceito | §5.4 (combo); wireframe |
| R1-14 | 🟡 | Faltam estados vazio, carregando e falha da prévia; toast perdido em trabalho longo | Aceito | UI-RF-12 (faixas de estado); §5.4 (toast conta só com a janela ativa). O `QApplication.alert` ficou de fora, junto com o toast (D9) |
| R1-15 | 🟢 | Wireframe diverge da spec | Parcial | Wireframe refeito (Rodapé, Comentários, rótulos, "Ir para", "Simular", sem atalho no botão, status sem repetição, variante 1093 px). As barras próprias dos editores continuam sem desenho, o que está dito na §4 |

## R2: Acessibilidade WCAG 2.2

Veredito: a base é boa (tokens testados, teclado como princípio), mas faltavam o mecanismo de 4.1.3, o foco visível no botão primário, o tratamento do que o Qt não faz sozinho (F6, foco na barra, armadilha nos editores) e uma descrição real dos diagramas.

| ID | Grav. | Achado | Decisão | Onde entrou |
|---|---|---|---|---|
| R2-01 | 🔴 | Motivos de indisponibilidade só em dica de controle desabilitado | Aceito | UI-RF-02; UI-RF-13 (contagem visível explica) |
| R2-02 | 🔴 | Sem mecanismo de anúncio; barra de status e toast não são lidos | Aceito | UI-RF-15 (`announce`); UI-RF-04 (a cada 25%) |
| R2-03 | 🔴 | Anel de foco com a cor do botão primário (1:1) | Aceito | §5.1 (`focus.gap`); §5.4 (`QProxyStyle`); 4.4 |
| R2-04 | 🔴 | Teclado: barra sem foco, Tab preso nos editores, F6 inexistente, docks | Parcial | UI-RF-03: F6/Ctrl+1…4, `setTabChangesFocus` no PGN, docks fecháveis e fixos, foco devolvido, alternativa ao arrasto. A barra **não** entra no Tab (conflito resolvido a favor de R3-06) |
| R2-05 | 🟡 | Pares de cor que falham (borda em `window`/`subtle`, seleção só por fundo); papéis do `QPalette` sem token | Aceito | §5.1 (`#7A8493`, barra lateral na seleção, papéis do `QPalette`); 0.3 |
| R2-06 | 🟡 | Componentes personalizados sem papel nem estado no PySide6 | Aceito | §5.4 (todo componente sobre widget nativo; `QRadioButton`; nome com estado) |
| R2-07 | 🟡 | Alto contraste e "Tamanho do texto" do Windows não tratados | Aceito | §5 (alto contraste); §5.2 (Tamanho do texto nas Preferências); UI-RNF-02 |
| R2-08 | 🟡 | Toast: 2.2.1, 2.4.11, animações | Aceito | §5.4; §5.3 (`SPI_GETCLIENTAREAANIMATION`); D9 |
| R2-09 | 🟡 | Erros de campo sem ligação programática | Aceito | §5.4 (`accessibleDescription`, faixa no rótulo); UI-RF-08 |
| R2-10 | 🟡 | Critérios faltando em UI-RNF-01; "•" lido como símbolo | Aceito | UI-RNF-01 ampliado; título com "(editado)" |
| R2-11 | 🔴 | Texto alternativo: "pretas jogam" depois de mate; notação diferente da do livro; FEN no `title` | Aceito | UI-RF-24; 5.6 |
| R2-12 | 🟡 | O diagrama não informa a posição | Aceito | UI-RF-24 (`figure` + `details` "Posição em texto"); 5.7 |
| R2-13 | 🟡 | `h2` com `div` dentro; classes do CSS do usuário; EPUB sem título no capítulo, `pt` e sem metadados | Aceito | UI-RF-20; B02, B13; 5.3 |
| R2-14 | 🟡 | Fontes em px; `pre` do Merida quebrando; avisos inline no limite | Aceito | B10–B12; UI-RF-22, UI-RF-23; 5.4, 5.8 |
| R2-15 | 🟢 | `aria-label` dos botões de análise substitui o texto | Parcial | UI-RF-24 (`.sr-only`). O `@media (forced-colors)` sugerido ficou para o G6 |

## R3: Viabilidade técnica PySide6 6.11

Veredito: viável, porque as APIs supostas existem: `colorScheme`, `QAccessibleAnnouncementEvent`, o transbordo `»` e `saveGeometry` em base64. Três pontos de testabilidade estavam errados: o critério de determinismo das capturas, o diagnóstico do aborto do WebEngine e a linha do erro.

| ID | Grav. | Achado | Decisão | Onde entrou |
|---|---|---|---|---|
| R3-01 | 🔴 | Capturas "idênticas" passam mesmo quebradas (prévia em branco sem `--disable-gpu`, fonte de xadrez, relógio, preferências reais, tela pequena) | Aceito | UI-RNF-08; 0.1, 0.4 (G) |
| R3-02 | 🔴 | O WebEngine aborta ao **destruir** uma janela, não por haver muitas | Aceito | UI-RNF-09; §11; 0.1 |
| R3-03 | 🔴 | Não há linha do erro nos dados nem no python-chess | Aceito | UI-RF-05; não-objetivos (exceção); 3.1 |
| R3-04 | 🟡 | `App` não é `QMainWindow`; sem marca de edição; `setPlainText` apaga o desfazer; "Exportar…" no diálogo de fechar exige fluxo assíncrono | Aceito | A28; UI-RF-06; 1.1, 1.2, 1.6 |
| R3-05 | 🟡 | Troca de esquema: ordem `setColorScheme` → `setPalette` → reaplicar QSS; `polish` em propriedade dinâmica; realce fixo | Aceito | §5 (`apply_appearance`); §5.4 (`set_variant`); tokens `code.*`/`pgn.*` |
| R3-06 | 🟡 | Testar pela `QAccessibleInterface`; barra fora do Tab; `»` sem nome; prévia como exceção | Aceito | UI-RNF-01; UI-RF-03; §4.1 ("Mais ações") |
| R3-07 | 🟡 | `QFont.fixedPitch()` dá falso; altura mínima varia com as fontes | Aceito | UI-RF-09 (`QFontInfo`); A01 (só a largura como base) |
| R3-08 | 🟡 | Progresso estruturado compatível; exportação sem progresso nem cancelamento; PDF não cancela | Aceito | UI-RF-04; A07; 1.12, 3.7 |
| R3-09 | 🟡 | `ui/` fora do wheel; `check.py` inexistente; `UI_MARKERS`; `patch` de constante quebra | Aceito | §11; UI-RNF-05; 0.0, 2.7 |
| R3-10 | 🟡 | PDF sem marcadores (verificado); `nav` do EPUB já existe | Aceito | Não-objetivos; D8; 5.3 |
| R3-11 | 🟡 | Preferências: esquema puro, `APPDATA` nos testes, `objectName`, `restoreGeometry` inválido | Aceito | UI-RF-07; 1.9; 0.1 |
| R3-12 | 🟡 | Duas ações com Esc no mesmo contexto: nenhuma dispara | Aceito | §4.3 (contextos); 1.10 |
| R3-13 | 🟡 | "Nada bloqueia mais de 100 ms" contradiz o limite já aceito | Aceito | UI-RNF-03 (limitado a 300 partidas, pulsação) |
| R3-14 | 🟢 | Ícones do tema do sistema nulos offscreen; animações não estão em `QStyleHints` | Aceito | §5.5; §5.3 |
| R3-15 | 🟢 | 1100/900 px; 85% da tela menor que o mínimo offscreen | Aceito | §4.2; UI-RF-01 (mínimo 800×560) |

## R4: Sistema de design e texto

Veredito: spec sólida e rastreada, com três contradições com o código (temas, edições do HTML, perda de trabalho) e um problema central de texto: a mesma palavra para coisas diferentes.

| ID | Grav. | Achado | Decisão | Onde entrou |
|---|---|---|---|---|
| R4-01 | 🔴 | Tema × Comentários: 20 chaves, 3 estilos, 30 combinações | Aceito | A16; UI-RF-11; UI-RF-22 (comentários como variáveis); 1.8 |
| R4-02 | 🔴 | Só o HTML leva as edições | Aceito | Ver R1-01 |
| R4-03 | 🔴 | P3 com buracos (tema, flag de CSS, PGN) | Aceito | A24, A26; UI-RF-06 (estado por documento) |
| R4-04 | 🟡 | "Exportar" × "Salvar"; Ctrl+S; "Carregar" | Aceito | §8.1; §4.3 |
| R4-05 | 🟡 | Diagramas: lista dinâmica; rótulos "padrao", "Chess…" | Aceito | §5.4; §8.2 |
| R4-06 | 🟡 | Modo da prévia colide com os nomes dos temas | Parcial | "Simular: Navegador / Folha A4 / Tela estreita"; tema "Leitor de e-book" (ver conflitos) |
| R4-07 | 🟡 | "Aparência", "Comentários" e "Livro" com dois sentidos | Aceito | §8.1 ("Modo de cor", "Dados do livro", "Comentário curto na mesma linha") |
| R4-08 | 🟡 | "Livro completo" × "Somente exercícios" | Aceito | UI-RF-11 ("Conteúdo") |
| R4-09 | 🟡 | Tokens faltando (estados, seleção sem foco, desabilitado, editores, realce, prévia); nomes inconsistentes | Aceito | §5.1 refeita; UI-RF-22 (`--book-*`) |
| R4-10 | 🟡 | Pares não testados que falham | Aceito | §5.1; 0.3 |
| R4-11 | 🟡 | `letter-spacing` não faz versalete; maiúsculas no wireframe; alturas fixas | Aceito | §5.2 (`font.section`, `font.title`); §5.3 (alturas mínimas); wireframe |
| R4-12 | 🟡 | Contradições: 1100/900, atalhos no botão, rótulos de Abrir, chip, rótulos à direita, título | Aceito | §4.1, §4.2, UI-RF-10, UI-RF-11 (`WrapAllRows`) |
| R4-13 | 🟡 | Toast com ação em 6 s | Aceito | Ver R2-08 |
| R4-14 | 🟡 | "Toda ação tem atalho" falso; Ctrl+Shift+V e Ctrl+Shift+G; Esc duplo; 5.8 fora de lugar | Aceito | §4.3; 4.7 |
| R4-15 | 🟢 | Mensagens fora do padrão; notação do alt | Parcial | §8.2 (aviso de partida reescrito); UI-RF-24. A ordem "abrir, colar, arrastar" foi unificada só nos textos citados; o resto vai para a passada 6.1 |

## R5: Plano, escopo e riscos

Veredito: base boa (rastreabilidade, testes por unidade, invariante do livro), mas a v1 contrariava duas regras do projeto. O G2 movia código pouco coberto sem fixar o comportamento antes, e o G1 investia em botões que o G2 apagaria. Estimativa realista de 45 a 55 dias.

| ID | Grav. | Achado | Decisão | Onde entrou |
|---|---|---|---|---|
| R5-01 | 🔴 | O G0 não fixa o comportamento que o G2 move (56% de cobertura; sincronização sem teste) | Aceito | 0.2 (caracterização ≥ 80%); UI-RF-12 |
| R5-02 | 🔴 | 2.1 grande e na ordem errada; armadilhas do `patch`, do wheel e do `ub_summary` | Aceito | 2.1 (`preview_html.py`) e 2.7 (divisão final no fim do G2) |
| R5-03 | 🔴 | O G1 recolore e renomeia botões que o G2.3 apaga | Aceito | `ui_actions` e menus movidos para o G1 (1.10, 1.11) |
| R5-04 | 🔴 | 1.5 grava um formato que 2.4 muda; contagem errada | Aceito | 1.8 antes de 1.9; formato final já no G1 |
| R5-05 | 🔴 | G5 paralelo fere a regra 1; dependências escondidas | Aceito | G5 em série depois do G1; 4.7; D4–D9 em 0.6 |
| R5-06 | 🟡 | O invariante da 5.1 contradiz a 5.3 e a 5.4 | Aceito | §7 (texto dentro das partidas; diferenças declaradas; golden de página inteira) |
| R5-07 | 🟡 | Unidades sem teste que falha de verdade | Aceito | 5.3 (contagem de `h2`), 4.1 (varredura de hex), 4.6 (corte automático) |
| R5-08 | 🟡 | 3.2 esconde mudança de núcleo | Aceito | 3.1 separada |
| R5-09 | 🟡 | Itens da spec sem unidade | Parcial | Localizar, Ir para a linha, F1, tempo decorrido, gravação adiada e remedição de desempenho entraram nas unidades. O realce do PGN foi marcado como baixa prioridade. Número de linha, quebra de linha, Preferências, Sobre e Licenças ficam no G2/G4 sem unidade própria, cobertos por 1.10 e 1.11 (a ação existe) e pela passada 6.1 |
| R5-10 | 🟡 | Gordura: galeria, toast, Noturno, variáveis, F6, realce, 4 escalas | Parcial | Cortados ou adiados: galeria (virou teste por variante), toast (D9), Noturno (opcional), realce do PGN (baixa prioridade), 4 escalas (virou teste automático). **Mantidos:** variáveis CSS (necessárias para as 30 combinações de R4-01) e F6 (exigido por 2.1.2 junto com R2-04) |
| R5-11 | 🟡 | Pré-requisitos ausentes (merge, docs, `check.py`, `03-revisoes.md`) | Parcial | 0.0. O "merge de `melhorias/pendencias`" já estava feito (PR #9 mesclado em `main`); a revisão comparou com um `main` local desatualizado |
| R5-12 | 🟡 | Capturas determinísticas irreais; 7 portões com opinião | Aceito | UI-RNF-08; 3 revisões humanas |
| R5-13 | 🟡 | Sem ponto de volta; executável bloqueado pela licença das fontes | Aceito | 0.0 (tag e `.exe`); 6.5; D6 |
| R5-14 | 🟢 | Teste de uso com critério contraditório; NVDA só no fim | Aceito | 6.3 (2 de 2 sem ajuda); 2.8 (NVDA no G2) |
| R5-15 | 🟢 | Custos escondidos (migração de testes, `closeEvent`, versão mínima do PySide6) | Aceito | 1.1, 1.11. A versão mínima do PySide6 (`>=6.6` no `pyproject`) sobe para `>=6.8` quando o G4 usar `setColorScheme` e `QAccessibleAnnouncementEvent`, o que a unidade 2.5 faz |

---

## O que mudou da versão 1 para a 2, em números

| Item | v1 | v2 |
|---|---|---|
| Achados da auditoria | 22 (janela) + 9 (livro) | 28 + 13 |
| Achados 🔴 | 5 | 8 |
| Requisitos funcionais | UI-RF-01…14, 20…25 | + UI-RF-15 (anúncios); UI-RF-06 e UI-RF-12 reescritos |
| Requisitos não funcionais | 8 | 9 (UI-RNF-09, robustez dos testes de janela) |
| Decisões em aberto | 6 | 9 (D7 HTML editado → PDF, D8 marcadores, D9 toast) |
| Fases | G0–G6, G5 paralelo | G0 → G1 → G5 → G2 → G3 → G4 → G6, em série |
| Unidades | 49 | 60 |
| Esforço total | não declarado (soma nominal ≈ 38 dias) | 52–60 dias; MVP ≈ 18 |
| Wireframes | 1280×720 | 1280×720 refeito + 1093×650 |
