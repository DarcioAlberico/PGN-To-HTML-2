# Interface Gráfica: passada de texto (6.1)

Data: 2026-12-03. Ramo: `interface/g6-textos`. Referências: [01-spec.md](01-spec.md) §8 (guia de texto e glossário), [02-roadmap.md](02-roadmap.md) §G6.

## Como a varredura funciona

- `PGN_To_HTML_2/ui_copy.py` (puro) tem as regras da §8: palavra sem acento ("nao", "previa", "secao"…), termo que o glossário troca ("Preview", "Viewer", "Cache", "Jogos", "Carregar", "E-reader", "Stockfish", "Falha"…), "(s)" no lugar do plural certo, "!", três pontos em ASCII e texto todo em maiúsculas.
- `tools/ui_texts.py` junta os textos da janela de verdade e das mensagens:
  - **Janela:** rótulos, botões, menus e submenus, dicas, nomes e descrições acessíveis, itens de lista, abas, cabeçalhos de tabela, mais os diálogos Escolher partidas e Capa do livro.
  - **Código:** as frases do código da interface (status, avisos, erros, títulos de diálogo que só aparecem em certas situações), sem docstrings e sem o que é HTML, CSS ou JavaScript.

  Rode `python tools/ui_texts.py --json saida.json` para ver o inventário com os problemas de cada texto.
- `tests/test_g6_textos.py` passa os dois conjuntos pelas regras (hoje **789 textos, 0 problemas**) e confere que nada do próprio Qt sai em inglês.

## O que mudou

Antes da passada, a varredura achou **20 textos** fora do guia (de 748). Além deles, os textos do próprio Qt estavam em inglês, porque nenhuma tradução do Qt era instalada. Agora `qtbase_pt_BR` é instalada ao abrir a janela; o executável já levava esse arquivo. Por cima dela, uma tradução pequena troca o jargão dos botões dos painéis ("Fecha o widget de acoplável").

| Onde | Antes | Depois |
|---|---|---|
| Prévia (status) | Preview aguardando HTML... | Prévia vazia: gere o livro (F5). |
| Prévia (status) | Preview pendente... | Prévia pendente… |
| Prévia (status) | Preview pendente. Automático desligado; use 'Atualizar'. | Prévia pendente. A atualização automática está desligada: use Atualizar. |
| Prévia (status) | Preview pendente. Documento grande: 'Atualizar' carrega a seção atual; 'Carregar o documento inteiro', tudo. | Prévia pendente. Documento grande: Atualizar mostra a seção atual; Mostrar o documento inteiro mostra tudo. |
| Prévia (status) | Atualizando preview... | Atualizando a prévia… |
| Prévia (status) | Carregando documento completo... | Mostrando o documento inteiro… |
| Prévia (status) | Preview completo atualizado em 10:30:00 | Prévia atualizada às 10:30:00 |
| Prévia (status) | Preview parcial atualizado em 10:30:00 \| só a seção atual (documento grande) | Prévia atualizada às 10:30:00 · só a seção atual (documento grande) |
| Prévia (status) | Preview atualizado em 10:30:00 \| linha 42 | Prévia atualizada às 10:30:00 · linha 42 do HTML |
| Prévia (status) | Falha no preview: … | Não foi possível mostrar a prévia: … |
| Prévia (status) | Falha ao carregar o HTML no viewer. | Não foi possível mostrar a prévia. |
| Prévia (botão) | Carregar o documento inteiro | Mostrar o documento inteiro |
| Barra de status | Falha na tarefa. | A tarefa parou por um erro. |
| Barra de status | Cancelando ao fim da etapa atual... | Cancelando ao fim da etapa atual… |
| Diálogo (título) | Carregar CSS | Abrir CSS |
| Diálogo (título) | Selecionar Stockfish | Escolher o executável do motor |
| Campo do motor (erro) | Escolha o executável do Stockfish, por exemplo stockfish.exe. | Escolha o executável do motor, por exemplo stockfish.exe. |
| Capa do livro | Modelos sugeridos (2170) | Modelos sugeridos (2.170) |
| Capa do livro | 2170 modelo(s) | 2.170 modelos (1 modelo) |
| Capa do livro | Gerando o PDF para gráfica no DesignCraft... | Gerando o PDF para gráfica no DesignCraft… |
| Painéis (botão do Qt) | Close / Closes the dock widget | Fechar o painel / Fecha o painel; Ctrl+1 ou Ctrl+4 o abrem de novo |
| Painéis (botão do Qt) | Float / Undocks and re-attaches the dock widget | Soltar o painel / Solta o painel da janela |
| Abas (botões do Qt) | Scroll Left / Scroll Right | Deslocar à esquerda / Deslocar à direita |
| Editores (menu de contexto do Qt) | Undo, Redo, Cut, Copy, Paste, Delete, Select All | Desfazer, Refazer, Recortar, Copiar, Colar, Excluir, Selecionar tudo |
| Caixas de erro (botão do Qt) | Show Details... | Mostrar detalhes... |

Decisões:
- **"Mostrar o documento inteiro"** no lugar de "Carregar…": o glossário reserva "Carregar" (vira "Abrir") e a prévia já dizia "Mostrando só a seção atual".
- **"Prévia atualizada às 10:30:00"**: a palavra "completo" saiu; a prévia parcial continua dizendo "só a seção atual (documento grande)".
- **"A tarefa parou por um erro."**: o glossário troca "falha" por "erro". O que aconteceu, o porquê e o que fazer continuam na caixa de erro que vem junto (3.4).
- **Plural com milhar** ("2.170 modelos"): `plural()` passou a escrever o milhar com ponto, e `number()` faz o mesmo para números soltos.

O que a varredura **não** julga e foi revisto à mão na lista abaixo: caixa de sentença (os únicos títulos com maiúsculas no meio são nomes próprios, nomes de fonte, de paleta e o título padrão "Livro de Xadrez"), reticências só em ação que abre diálogo (todas as do menu conferem) e clareza.

## Todos os textos da janela (depois)

341 textos distintos, em ordem alfabética, com um lugar onde aparecem. As mensagens que só existem no código (status de situações específicas, erros) estão no inventário do `tools/ui_texts.py` e passam pela mesma varredura.

| Texto | Onde (exemplo) |
|---|---|
| # | `Escolher partidas/GamesTable.coluna` |
| &100% | `menu/&Tamanho do texto/action_text_scale_100.text` |
| &Abrir PGN… | `menu/&Arquivo/action_open_pgn.text` |
| &Arquivo | `QMenu.title` |
| &Atalhos de teclado | `menu/Aj&uda/action_shortcuts_help.text` |
| &Autor * | `Capa do livro/QLabel.text` |
| &Cancelar | `menu/&Livro/action_cancel.text` |
| &Claro | `menu/&Modo de cor/action_color_mode_light.text` |
| &Conteúdo | `QLabel.text` |
| &Editar | `QMenu.title` |
| &Editora | `Capa do livro/QLabel.text` |
| &Escolher partidas… | `menu/&Livro/action_choose_games.text` |
| &Escuro | `menu/&Modo de cor/action_color_mode_dark.text` |
| &Estilo: | `Capa do livro/QLabel.text` |
| &Ferramentas | `QMenu.title` |
| &Filtrar | `Escolher partidas/QLabel.text` |
| &Fonte do título: | `Capa do livro/QLabel.text` |
| &Gerar livro | `menu/&Livro/action_generate.text` |
| &Importar imagem… | `Capa do livro/QPushButton.text` |
| &Inserir diagrama aqui | `menu/&Livro/action_insert_diagram.text` |
| &Limpar diagramas temporários | `menu/&Ferramentas/action_clear_temp.text` |
| &Livro | `QMenu.title` |
| &Localizar… | `menu/&Editar/action_find.text` |
| &Modo de cor | `QMenu.title` |
| &Paleta: | `Capa do livro/QLabel.text` |
| &Quebrar linhas | `menu/&Ver/action_toggle_wrap.text` |
| &Rodapé | `QLabel.text` |
| &Salvar PGN | `menu/&Arquivo/action_save_pgn.text` |
| &Sobre | `menu/Aj&uda/action_about.text` |
| &Subtítulo | `Capa do livro/QLabel.text` |
| &Tamanho do texto | `QMenu.title` |
| &Título | `QLabel.text` |
| &Título * | `Capa do livro/QLabel.text` |
| &Usar esta capa | `Capa do livro/QPushButton.text` |
| &Validar PGN | `menu/&Livro/action_validate.text` |
| &Ver | `QMenu.title` |
| (a do modelo) | `Capa do livro/QComboBox.item` |
| (o do modelo) | `Capa do livro/QComboBox.item` |
| * obrigatório: título e autor aparecem na capa e nos metadados do livro. | `Capa do livro/QLabel.text` |
| 100% | `QComboBox.item` |
| 12 | `QSpinBox:Profundidade (1 a 30).text` |
| 120 caracteres | `QSpinBox:Comentário curto na mesma linha até.text` |
| 125% | `QComboBox.item` |
| 150% | `QComboBox.item` |
| 175% | `menu/&Tamanho do texto/action_text_scale_175.text` |
| 2.170 modelos | `Capa do livro/QLabel.text` |
| 200% | `QComboBox.item` |
| 75% | `QComboBox.item` |
| A lista pode estar desatualizada: o PGN mudou depois dela. | `QLabel.text` |
| A&linhamento: | `Capa do livro/QLabel.text` |
| Abertura em notação | `Capa do livro/QComboBox.item` |
| Abr&ir recente | `QMenu.title` |
| Abra, cole ou arraste um arquivo .pgn para cá. | `QLabel.text` |
| Abra, cole ou arraste um PGN para começar. | `QLabel:Status.text` |
| Abrir a pasta do último arquivo exportado | `QPushButton.toolTip` |
| Abrir CSS… | `QPushButton.text` |
| Abrir e&xemplo | `menu/&Arquivo/action_open_example.text` |
| Abrir exemplo | `QPushButton.text` |
| Abrir no &navegador | `menu/&Arquivo/action_open_browser.text` |
| Abrir no navegador | `QToolButton.text` |
| Abrir o livro no navegador padrão (Ctrl+Shift+B) | `QToolButton.toolTip` |
| Abrir pas&ta da última exportação | `menu/&Arquivo/action_open_last_folder.text` |
| Abrir pasta | `QPushButton.text` |
| Abrir pasta da última exportação | `menu/&Arquivo/action_open_last_folder.toolTip` |
| Abrir PGN | `QToolButton.text` |
| Abrir PGN… | `QPushButton.text` |
| Abrir recente | `menu/&Arquivo/Abr&ir recente.toolTip` |
| Abrir um arquivo PGN (Ctrl+O) | `QToolButton.toolTip` |
| Abrir uma partida de exemplo (a Partida da Ópera) | `menu/&Arquivo/action_open_example.toolTip` |
| Adaptar ao modo escuro do leitor | `QCheckBox.text` |
| Aj&uda | `QMenu.title` |
| Ajuda | `menu/Aj&uda.toolTip` |
| Alto contraste | `QComboBox.item` |
| Aparência | `QToolButton:Aparência, aberta.text` |
| Aparência, aberta | `QToolButton:Aparência, aberta.accessibleName` |
| Areia e ferrugem | `Capa do livro/QComboBox.item` |
| Arial | `Capa do livro/QComboBox.item` |
| Arquivo | `menu/&Arquivo.toolTip` |
| Atalhos de teclado (F1) | `menu/Aj&uda/action_shortcuts_help.toolTip` |
| Atualizar | `QPushButton.text` |
| Atualizar a prévia a cada mudança | `QCheckBox.toolTip` |
| Atualizar a prévia agora | `QPushButton.toolTip` |
| Aut&or | `QLabel.text` |
| Automático | `QCheckBox.text` |
| Azul-marinho e ouro | `Capa do livro/QComboBox.item` |
| Ações | `QToolBar:main_toolbar.windowTitle` |
| Bloco de cor | `Capa do livro/QComboBox.item` |
| Book Antiqua | `Capa do livro/QComboBox.item` |
| Bookman Old Style | `Capa do livro/QComboBox.item` |
| Brancas | `Escolher partidas/GamesTable.coluna` |
| Ca&pa do livro… | `QPushButton.text` |
| Calibri | `Capa do livro/QComboBox.item` |
| Cambria | `Capa do livro/QComboBox.item` |
| Cancelar | `QToolButton.text` |
| Cancelar o trabalho em andamento (Esc) | `QToolButton.toolTip` |
| Capa do livro | `Capa do livro/CoverEditorDialog.windowTitle` |
| Capa própria (imagem inteira) | `Capa do livro/QComboBox.item` |
| Capa: Livro de Xadrez, de Nome do autor | `Capa do livro/QLabel.toolTip` |
| Cartaz | `Capa do livro/QComboBox.item` |
| Casas soltas | `Capa do livro/QComboBox.item` |
| Cavalo monumental | `Capa do livro/QComboBox.item` |
| Centro | `Capa do livro/QComboBox.item` |
| Century Gothic | `Capa do livro/QComboBox.item` |
| Claro | `menu/&Modo de cor/action_color_mode_light.toolTip` |
| Clássico | `QComboBox.item` |
| Clássico emoldurado | `Capa do livro/QComboBox.item` |
| Clássico emoldurado · Ébano e marfim · Serifa clássica | `Capa do livro/QLabel.text` |
| Co&mentário curto na mesma linha até | `QLabel.text` |
| Colunas a–h | `Capa do livro/QComboBox.item` |
| Comece com um arquivo PGN | `QLabel.text` |
| Comentário curto na mesma linha até | `QSpinBox:Comentário curto na mesma linha até.accessibleName` |
| Comentários até este tamanho ficam no parágrafo dos lances | `QSpinBox:Comentário curto na mesma linha até.toolTip` |
| Constantia | `Capa do livro/QComboBox.item` |
| Conteúdo e análise | `QToolButton:Conteúdo e análise, aberta.text` |
| Conteúdo e análise, aberta | `QToolButton:Conteúdo e análise, aberta.accessibleName` |
| Cor: Destaque | `Capa do livro/QPushButton.accessibleName` |
| Cor: Fundo | `Capa do livro/QPushButton.accessibleName` |
| Cor: Texto | `Capa do livro/QPushButton.accessibleName` |
| Cores: | `Capa do livro/QLabel.text` |
| Corte diagonal | `Capa do livro/QComboBox.item` |
| Criar ou editar a capa do livro | `menu/&Livro/action_cover.toolTip` |
| Criar ou editar a capa do livro (título e autor obrigatórios) | `QPushButton.toolTip` |
| CSS | `QTabWidget:Fonte: PGN, HTML e CSS.aba` |
| Dados do livro | `QToolButton.text` |
| Dados do livro, aberta | `QToolButton:Dados do livro, aberta.accessibleName` |
| Dados do livro, aparência, conteúdo e análise | `QScrollArea:book_panel_scroll.accessibleName` |
| Dama em destaque | `Capa do livro/QComboBox.item` |
| Deslocar à direita | `QToolButton:ScrollRightButton.accessibleName` |
| Deslocar à esquerda | `QToolButton:ScrollLeftButton.accessibleName` |
| Desmarcar visíveis | `Escolher partidas/QPushButton.text` |
| Destaque | `Capa do livro/QPushButton.text` |
| Destaque: #1C1A17 (do modelo) | `Capa do livro/QPushButton.toolTip` |
| Dia&gramas | `QLabel.text` |
| Diagrama de posição | `Capa do livro/QComboBox.item` |
| Direita | `Capa do livro/QComboBox.item` |
| E&stilo dos comentários | `QLabel.text` |
| E&xecutável do motor | `QLabel.text` |
| E&xportar capa… | `Capa do livro/QPushButton.text` |
| ECO | `Escolher partidas/GamesTable.coluna` |
| Editar | `menu/&Editar.toolTip` |
| Editor do CSS | `QPlainTextEdit:Editor do CSS.accessibleName` |
| Editor do HTML | `ClickAwarePlainTextEdit:Editor do HTML.accessibleName` |
| Editor do PGN | `PgnEditor:Editor do PGN.accessibleName` |
| Editorial | `Capa do livro/QComboBox.item` |
| Elegante | `Capa do livro/QComboBox.item` |
| Em caixa (padrão) | `QComboBox.item` |
| Escol&her… | `QPushButton:Escolher o executável do motor.text` |
| Escolher as partidas que entram no livro | `QToolButton.toolTip` |
| Escolher o executável do motor | `QPushButton:Escolher o executável do motor.accessibleName` |
| Escolher partidas | `menu/&Livro/action_choose_games.toolTip` |
| Escrever título e autor sobre a imagem | `Capa do livro/QCheckBox.text` |
| Escurecer a imagem sob o texto | `Capa do livro/QSlider.accessibleName` |
| Escurecer sob o texto: | `Capa do livro/QLabel.text` |
| Escuro | `menu/&Modo de cor/action_color_mode_dark.toolTip` |
| Esquerda | `Capa do livro/QComboBox.item` |
| Estudo tático | `QComboBox.item` |
| Evento | `Escolher partidas/GamesTable.coluna` |
| Executável do motor | `QLineEdit:Executável do motor.accessibleName` |
| Exportar | `QToolButton:Exportar.accessibleName` |
| Exportar &DOCX… | `menu/&Arquivo/action_export_docx.text` |
| Exportar &EPUB… | `menu/&Arquivo/action_export_epub.text` |
| Exportar &HTML… | `menu/&Arquivo/action_export_html.text` |
| Exportar &PDF… | `menu/&Arquivo/action_export_pdf.text` |
| Exportar DOCX | `menu/&Arquivo/action_export_docx.toolTip` |
| Exportar EPUB | `menu/&Arquivo/action_export_epub.toolTip` |
| Exportar HTML (Ctrl+Shift+H) | `menu/&Arquivo/action_export_html.toolTip` |
| Exportar PDF | `QToolButton:Exportar.text` |
| Exportar PDF (Ctrl+Shift+P) | `QToolButton:Exportar.toolTip` |
| Exército completo | `Capa do livro/QComboBox.item` |
| Faixa central | `Capa do livro/QComboBox.item` |
| Faixa lateral | `Capa do livro/QComboBox.item` |
| Faixa sem recuo | `QComboBox.item` |
| Fecha o painel; Ctrl+1 ou Ctrl+4 o abrem de novo | `QAbstractButton:qt_dockwidget_closebutton.accessibleDescript` |
| Fechar o painel | `QAbstractButton:qt_dockwidget_closebutton.accessibleName` |
| Ferramentas | `menu/&Ferramentas.toolTip` |
| Fileira de peões | `Capa do livro/QComboBox.item` |
| Floresta | `Capa do livro/QComboBox.item` |
| Folha A4 | `QComboBox.item` |
| Fonte Adventurer | `QComboBox.item` |
| Fonte Leipzig | `QComboBox.item` |
| Fonte Merida | `QComboBox.item` |
| Fonte: PGN, HTML e CSS | `QTabWidget:Fonte: PGN, HTML e CSS.accessibleName` |
| Foto e faixa | `Capa do livro/QComboBox.item` |
| Foto em medalhão | `Capa do livro/QComboBox.item` |
| Foto em página inteira | `Capa do livro/QComboBox.item` |
| Foto emoldurada | `Capa do livro/QComboBox.item` |
| Foto lateral | `Capa do livro/QComboBox.item` |
| Franklin Gothic Medium | `Capa do livro/QComboBox.item` |
| Fundo | `Capa do livro/QPushButton.text` |
| Fundo: #F5F0E6 (do modelo) | `Capa do livro/QPushButton.toolTip` |
| Garamond | `Capa do livro/QComboBox.item` |
| Georgia | `Capa do livro/QComboBox.item` |
| Gerar livro | `QToolButton.text` |
| Gerar o livro a partir do PGN (F5) | `QToolButton.toolTip` |
| Grade de coordenadas | `Capa do livro/QComboBox.item` |
| Grafite e coral | `Capa do livro/QComboBox.item` |
| Grava só a capa em PNG, SVG ou PDF (ou PDF/X-1a para gráfica) | `Capa do livro/QPushButton.toolTip` |
| Gravidade | `QTableWidget:Problemas.coluna` |
| HTML | `QTabWidget:Fonte: PGN, HTML e CSS.aba` |
| Imagem | `Capa do livro/QGroupBox.title` |
| Imagem (padrão) | `QComboBox.item` |
| Impact | `Capa do livro/QComboBox.item` |
| Impacto | `Capa do livro/QComboBox.item` |
| Impressão A4 | `QComboBox.item` |
| Informe o autor do livro. | `Capa do livro/QLineEdit.accessibleDescription` |
| Inserir diagrama aqui | `QToolButton.text` |
| Inserir um diagrama da posição no cursor do HTML (Ctrl+D) | `QToolButton.toolTip` |
| Ir para | `QLabel.text` |
| Ir para a &fonte | `menu/&Ver/action_focus_source.text` |
| Ir para a &prévia | `menu/&Ver/action_focus_preview.text` |
| Ir para a fonte (Ctrl+2) | `menu/&Ver/action_focus_source.toolTip` |
| Ir para a li&nha… | `menu/&Editar/action_go_to_line.text` |
| Ir para a linha (Ctrl+G) | `menu/&Editar/action_go_to_line.toolTip` |
| Ir para a prévia (Ctrl+3) | `menu/&Ver/action_focus_preview.toolTip` |
| Ir para a próxima região da janela (F6) | `menu/&Ver/action_next_region.toolTip` |
| Ir para os &dados do livro | `menu/&Ver/action_focus_book.text` |
| Ir para os dados do livro (Ctrl+1) | `menu/&Ver/action_focus_book.toolTip` |
| Ir para os p&roblemas | `menu/&Ver/action_focus_problems.text` |
| Ir para os problemas (Ctrl+4) | `menu/&Ver/action_focus_problems.toolTip` |
| jogador, evento, ECO ou resultado | `Escolher partidas/QLineEdit.placeholderText` |
| Lavanda | `Capa do livro/QComboBox.item` |
| Leitor de e-book | `QComboBox.item` |
| Limpar diagramas temporários | `menu/&Ferramentas/action_clear_temp.toolTip` |
| Linhas de ataque | `Capa do livro/QComboBox.item` |
| Livro | `BookDock:book_dock.windowTitle` |
| Livro de Xadrez | `QLineEdit.text` |
| Local | `QTableWidget:Problemas.coluna` |
| Localizar texto no editor (Ctrl+F) | `menu/&Editar/action_find.toolTip` |
| Madeira | `Capa do livro/QComboBox.item` |
| Mais ações | `QToolButton:qt_toolbar_ext_button.toolTip` |
| Manuscrito editorial | `QComboBox.item` |
| Marcar visíveis | `Escolher partidas/QPushButton.text` |
| Medalhão do rei | `Capa do livro/QComboBox.item` |
| Minimalista | `Capa do livro/QComboBox.item` |
| Minimalista amplo | `QComboBox.item` |
| Modelos de capa | `Capa do livro/QListView.accessibleName` |
| Modelos sugeridos (2.170) | `Capa do livro/QLabel.text` |
| Moderna | `Capa do livro/QComboBox.item` |
| Moderno limpo | `QComboBox.item` |
| Modo de cor | `menu/&Ver/&Modo de cor.toolTip` |
| Molduras concêntricas | `Capa do livro/QComboBox.item` |
| Mostrando 0 de 0 · Nenhuma partida marcada | `Escolher partidas/QLabel.text` |
| Mostrar o documento inteiro | `QPushButton.text` |
| Mostrar os dados do livro (Ctrl+1) | `QToolButton.toolTip` |
| Navegador | `QComboBox.item` |
| Nenhuma imagem. Os modelos com foto mostram um fundo de exemplo. | `Capa do livro/QLabel.text` |
| Noite e âmbar | `Capa do livro/QComboBox.item` |
| Noturno | `QComboBox.item` |
| O livro acompanha o modo escuro do leitor de e-book ou do navegador; não muda a janela | `QCheckBox.toolTip` |
| O livro aparece aqui depois de Gerar livro (F5). | `QLabel.text` |
| obrigatório | `Capa do livro/QLineEdit.placeholderText` |
| Oceano | `Capa do livro/QComboBox.item` |
| Opcional | `QLineEdit.placeholderText` |
| opcional | `Capa do livro/QLineEdit.placeholderText` |
| Palatino Linotype | `Capa do livro/QComboBox.item` |
| Papel e tinta | `Capa do livro/QComboBox.item` |
| Partidas | `Escolher partidas/GamesTable.accessibleName` |
| Partidas comentadas | `QComboBox.item` |
| Partidas e exercícios | `QComboBox.item` |
| Partidas: todas | `QToolButton.text` |
| Personalizar | `Capa do livro/QGroupBox.title` |
| PGN | `QTabWidget:Fonte: PGN, HTML e CSS.aba` |
| PGN → Livro de Xadrez | `janela.windowTitle` |
| Preencha o título e o autor. | `Capa do livro/QPushButton.toolTip` |
| Pretas | `Escolher partidas/GamesTable.coluna` |
| Problema | `QTableWidget:Problemas.coluna` |
| Problemas | `QDockWidget:problems_dock.windowTitle` |
| Profund&idade (1 a 30) | `QLabel.text` |
| Profundidade (1 a 30) | `QSpinBox:Profundidade (1 a 30).accessibleName` |
| Progresso | `QProgressBar:Progresso.accessibleName` |
| Prévia | `QTabWidget:Fonte: PGN, HTML e CSS.aba` |
| Prévia da capa | `Capa do livro/QLabel.accessibleName` |
| Prévia do livro | `ClickAwareWebEngineView:Prévia do livro.accessibleName` |
| Prévia pendente… | `QLabel.text` |
| Próxima re&gião | `menu/&Ver/action_next_region.text` |
| Quebrar linhas | `menu/&Ver/action_toggle_wrap.toolTip` |
| Recuo sem fundo | `QComboBox.item` |
| Região a&nterior | `menu/&Ver/action_prev_region.text` |
| Região anterior (Shift+F6) | `menu/&Ver/action_prev_region.toolTip` |
| Rei e dama | `Capa do livro/QComboBox.item` |
| Remover imagem | `Capa do livro/QPushButton.text` |
| Restaurar o modelo | `Capa do livro/QPushButton.text` |
| Restaurar o tema | `QPushButton.text` |
| Resultado | `Escolher partidas/GamesTable.coluna` |
| Revista enxadrista | `QComboBox.item` |
| Sai&r | `menu/&Arquivo/action_quit.text` |
| Sair (Ctrl+Q) | `menu/&Arquivo/action_quit.toolTip` |
| Salvar CSS… | `QPushButton.text` |
| Salvar o PGN no arquivo aberto (Ctrl+S) | `menu/&Arquivo/action_save_pgn.toolTip` |
| Salvar PGN &como… | `menu/&Arquivo/action_save_pgn_as.text` |
| Salvar PGN como (Ctrl+Shift+S) | `menu/&Arquivo/action_save_pgn_as.toolTip` |
| Segoe UI | `Capa do livro/QComboBox.item` |
| Seguir o &Windows | `menu/&Modo de cor/action_color_mode_system.text` |
| Seguir o Windows | `menu/&Modo de cor/action_color_mode_system.toolTip` |
| sem capa | `QLabel.text` |
| Serifa clássica | `Capa do livro/QComboBox.item` |
| Simular | `QLabel.text` |
| Sobre | `menu/Aj&uda/action_about.toolTip` |
| Solta o painel da janela | `QAbstractButton:qt_dockwidget_floatbutton.accessibleDescript` |
| Soltar o painel | `QAbstractButton:qt_dockwidget_floatbutton.accessibleName` |
| Status | `QLabel:Status.accessibleName` |
| stockfish.exe | `QLineEdit:Executável do motor.placeholderText` |
| Sépia antigo | `Capa do livro/QComboBox.item` |
| Só exercícios | `QComboBox.item` |
| Só modelos com imagem | `Capa do livro/QCheckBox.text` |
| Tab insere tabulação. Ctrl+2 ou Ctrl+3 sai do editor. | `QPlainTextEdit:Editor do CSS.accessibleDescription` |
| Tabuleiro ao fundo | `Capa do livro/QComboBox.item` |
| Tabuleiro em diagonal | `Capa do livro/QComboBox.item` |
| Tabuleiro inteiro | `Capa do livro/QComboBox.item` |
| Tabuleiro no topo | `Capa do livro/QComboBox.item` |
| Tabuleiro verde | `QComboBox.item` |
| Tahoma | `Capa do livro/QComboBox.item` |
| Tamanho do texto | `menu/&Ver/&Tamanho do texto.toolTip` |
| Tamanho do título em porcentagem | `Capa do livro/QSlider.accessibleName` |
| Tamanho do título: | `Capa do livro/QLabel.text` |
| Tela estreita | `QComboBox.item` |
| Tema &do livro | `QLabel.text` |
| Terracota | `Capa do livro/QComboBox.item` |
| Texto | `Capa do livro/QPushButton.text` |
| Texto no fim do livro | `QLineEdit.placeholderText` |
| Texto: #1C1A17 (do modelo) | `Capa do livro/QPushButton.toolTip` |
| Textos da capa | `Capa do livro/QGroupBox.title` |
| Ti&pografia: | `Capa do livro/QLabel.text` |
| Times New Roman | `Capa do livro/QComboBox.item` |
| Todas | `QComboBox.item` |
| Todas as paletas | `Capa do livro/QComboBox.item` |
| Todas as tipografias | `Capa do livro/QComboBox.item` |
| Todos os estilos | `Capa do livro/QComboBox.item` |
| Torre na faixa | `Capa do livro/QComboBox.item` |
| Trebuchet MS | `Capa do livro/QComboBox.item` |
| Usar | `Escolher partidas/GamesTable.coluna` |
| Usar a&nálise com motor | `QCheckBox.text` |
| Usar partidas | `Escolher partidas/QPushButton.text` |
| Validar PGN (F7) | `menu/&Livro/action_validate.toolTip` |
| Ver | `menu/&Ver.toolTip` |
| Verdana | `Capa do livro/QComboBox.item` |
| Verde de torneio | `Capa do livro/QComboBox.item` |
| Vinho e creme | `Capa do livro/QComboBox.item` |
| Voltar ao CSS do tema e do estilo de comentários escolhidos | `QPushButton.toolTip` |
| Zoom | `QLabel.text` |
| Ébano e marfim | `Capa do livro/QComboBox.item` |
