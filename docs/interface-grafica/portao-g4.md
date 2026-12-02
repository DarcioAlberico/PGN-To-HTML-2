# Interface Gráfica: portão do G4

Data: 2026-12-02. Ramo: `interface/g4`, sobre `main` com o G3 (#23). Referências: [02-roadmap.md](02-roadmap.md) §G4, [01-spec.md](01-spec.md) §5, [portao-g3.md](portao-g3.md).

*Princípio do grupo: um lugar para cada valor.*

| Claro, 1280×720 | Escuro, 1280×720 |
|---|---|
| ![claro](imagens/portao-g4/janela-1280x720-previa.png) | ![escuro](imagens/portao-g4/janela-1280x720-previa-dark.png) |

| Escuro no notebook de referência, 1093×650 | Tamanho do texto 150%, 1920×1080 (painel aberto, sem corte) |
|---|---|
| ![1093](imagens/portao-g4/janela-1093x650-previa-dark.png) | ![150](imagens/portao-g4/janela-1920x1080-previa-texto150.png) |

## Unidades

| Unidade | Estado | Resumo |
|---|---|---|
| 4.1 Subtrair cores fixas | Feita | Fusion + paleta + **uma** folha na `QApplication`, na ordem da §5 (`apply_appearance`). Nenhum hex em `ui/` nem no editor de capa (teste lê o código). Realce do HTML, linha sincronizada, marcas do PGN, moldura e contorno da prévia vêm dos tokens. Com o alto contraste do Windows ligado, nada próprio é instalado |
| 4.2 Modo de cor | Feita | Ver ▸ Modo de cor: Seguir o Windows (padrão), Claro, Escuro; salvo em `color_mode`; reage a `colorSchemeChanged`. A prévia continua mostrando o livro como ele é (só a mesa em volta da folha A4 escurece) |
| 4.3 Componentes com todos os estados | Feita | Botões `primary`, `secondary`, `ghost`, `danger` e `chip` em normal, hover, pressionado e desabilitado (`ui_theme.button_look`), campos com `border.control`, caixas de seleção, mensagens por papel (`role="error"` etc.). Dois pares de tokens novos (hover/pressionado do primário e do perigo), medidos |
| 4.4 Foco | Feita | Anel duplo (1 px `focus.gap` + 2 px `focus.ring`, raio 8) num `QFocusFrame` único que segue o foco quando ele vem do teclado (Tab, atalho, F6); clique não mostra anel. O retângulo pontilhado do Fusion foi desligado |
| 4.5 Ícones Lucide | Feita | 9 SVG do lucide-static 1.86.0 (ISC; 5 derivados do Feather, MIT) em `PGN_To_HTML_2/icons/`, recoloridos pelo token e refeitos na troca de modo; licença em `icons/LICENSE-lucide.txt` e em `THIRD_PARTY_NOTICES.md`. Barra com ícone e texto |
| 4.6 Texto cortado | Feita | Ver ▸ Tamanho do texto (100–200%, salvo em `ui_text_scale`). `tools/ui_clipping.py` abre a janela real num processo com `QT_SCALE_FACTOR` e lista o que não cabe |
| 4.7 Amostra de cor por tema | Feita | Cada tema do combo tem um quadradinho com o fundo e a cor do texto da página do tema (`ui_theme.swatch_colors`, lido do CSS do tema, já que as variáveis da 5.8 ainda não existem) |

## Medições

| Critério do portão | Resultado |
|---|---|
| Contraste nos dois esquemas | 72 pares usados de fato, cada um medido nos dois esquemas, **0 abaixo do mínimo**. Texto: menor 4,55:1 no claro (`text.disabled` sobre `bg.window`) e 4,57:1 no escuro. Não texto: menor 3,21:1 no claro e 3,46:1 no escuro. Botões: menor 4,7:1 (perigo pressionado, claro) |
| Contraste no alto contraste | Nenhuma paleta nem folha própria com `SPI_GETHIGHCONTRAST` ligado (teste com o sistema simulado); valem as cores do Windows |
| Nenhum corte a 200% | **0 cortes** a 150% e 200% de escala (`QT_SCALE_FACTOR`), com Tamanho do texto 150% (claro e escuro) e 200%, a 1280×720 e 1920×1080. O detector foi testado com cortes de propósito |
| Licenças registradas | Lucide (ISC) e Feather (MIT) em `THIRD_PARTY_NOTICES.md` e ao lado dos ícones |
| Testes | **680 passed, 8 skipped**, saída 0 (51 testes novos do G4: `test_g4_tema`, `test_g4_janela`, `test_g4_escala`) |
| Mutação | `ui_theme`: **93,5%** (43 de 46). O primeiro passe deu 82,6% e mostrou que nenhum teste conferia o que cada regra de botão declara; o teste novo cobre isso. Os 3 que sobram são equivalentes: `<=` no limite da luminância (nenhum valor de 8 bits cai nele) e `group(0)` no lugar de `group(1)` na amostra do tema (só acrescenta o seletor `body` ao texto procurado) |
| CRAP ≥ 10 | Nenhuma função do G4 em `PGN_To_HTML_2`. `tools/ui_clipping.check` (51) roda em subprocesso, como `ui_snapshot` e `ui_perf`, e o `coverage` não a vê; `clipped` foi dividida (15,6 → abaixo de 10). Na interface continuam as de antes (`open_cover_editor` 16,3, `export_cover` 37,5, `_build_form` 11, `_build_book_panel` 10). Correção do portão do G3: `validate_pgn` está em 15, não abaixo de 10 |
| Desempenho remedido | Abrir **0,96 s** (G3: 0,93; a folha única, a paleta e os ícones somam uns 30 ms); trocar o tema com 50 partidas **99–103 ms**; maior bloqueio com 300 partidas **161–208 ms** (G3: 239; meta de 100 ms ainda não cumprida) |
| Executável | Refeito com `tools/build_exe.py`: **22 passed** nos testes lentos e do executável, inclusive o novo (os 9 ícones, a licença e o plugin `qsvg` vão no pacote). A licença das fontes de xadrez (D6) continua bloqueando *distribuir* o executável |

## Achados

1. **A fonte da aplicação não chegava ao painel com folha ativa.** Com uma folha na `QApplication`, o Qt fixa a fonte de cada widget ao polir; `setFont` mudava o menu e os editores, mas o painel do livro, a prévia e a barra de status ficavam em 9 pt. Reaplicar a folha depois da fonte resolve. O primeiro teste de corte passou *por causa* disso (a fonte não tinha mudado); o teste agora confere a fonte dentro do painel.
2. **O painel forçava a janela a crescer.** Com texto a 150%, o painel aberto pede 1206 px e o ponto fixo em que ele se recolhia era 1180: a janela ia a 1342 px numa tela de 1280. Os pontos em que o painel se recolhe e a prévia vira aba agora são medidos quando o tamanho do texto muda (a 100% continuam 1180 e 980, os do G2).
3. **Antes de mostrar a janela, os layouts guardam a medida da fonte antiga**; foi preciso invalidá-los para medir. Isso é feito só na troca do tamanho do texto, não a cada redimensionamento.
4. **Offscreen, `WA_UnderMouse` não liga o `:hover` da folha**; o teste das variantes usa o mouse de verdade (`QTest.mouseMove`), sempre saindo do botão antes.
5. **`QT_QPA_PLATFORM=offscreen:configfile=C:/…` sai com 127**: o Qt separa as opções por `:`. A ferramenta passa o caminho relativo.

## O que fica de fora

- **Seguir o Windows** só foi testado pelo pedido (`unsetColorScheme`): offscreen, o Qt não relata o esquema do sistema. Precisa de uma olhada no Windows real trocando o modo do sistema com o programa aberto.
- **Alto contraste de verdade**: o teste simula a leitura do `SPI_GETHIGHCONTRAST`. Ligar o alto contraste no Windows e abrir o programa fica para o roteiro com leitor de tela (2.8/6.2).
- Campos de texto com erro ganharam borda `danger.fg` só no editor de capa; os outros campos com erro (motor) seguem o padrão do G2 (mensagem abaixo).
