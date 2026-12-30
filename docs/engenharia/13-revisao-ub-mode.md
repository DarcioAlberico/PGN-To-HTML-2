# Revisão ub-mode de 2026-12-30

Ramo: `qualidade/ub-mode-2`. Ponto de partida: 965 testes passando, CRAP < 10 e nenhuma duplicação. Como as métricas já estavam boas, a revisão procurou **defeitos de comportamento**: três leituras independentes (núcleo, exportadores e capas, janela), cada achado reproduzido executando o programa. Cada correção tem teste em `test_leitura_fiel.py`, `test_exportacao_segura.py`, `test_trabalho_preservado.py` ou `test_safe_write.py`.

## Registro: o que foi feito e por quê

### Leitura do PGN

| Defeito | Causa | Correção |
|---|---|---|
| "CAFÉ”" virava "CAFɔ | O reparo de dupla codificação olhava só o par de caracteres | Só pares que começam por letra inicial de UTF-8 plausível, e só em linha sem outro acento certo |
| UTF-16 virava lixo; BOM no meio do arquivo escondia o cabeçalho | Só o BOM de UTF-8 no início era tratado | UTF-16 pelo BOM; BOM do meio retirado |
| `2. Cf3` virava `2. f3`; `{` sem fechar engolia a partida seguinte | O python-chess pula em silêncio o que não reconhece | `misread_errors`: partida inválida, com o texto original e o motivo |
| Partida só com FEN descartada | "Vazia" olhava só as 7 tags padrão; a regra existia em três cópias | `is_empty_game`, uma só, usada no livro, na lista e na validação (que passam a numerar igual) |
| Leitura e validação quadráticas (16 mil partidas: 40 s) | A linha de cada partida era contada desde o início do arquivo | `LineCounter` |
| Caractere de controle derrubava o DOCX | Nenhuma limpeza na entrada | `plain_text.clean`, no texto do PGN e em `BookInfo` |

### Livro

| Defeito | Correção |
|---|---|
| Avaliação do motor no lance errado em partida com FEN | A análise usa a mesma numeração do lance (`board.ply()`) |
| Texto que não é PGN entrava sem escape | O modo de compatibilidade usa o mesmo caminho da partida inválida; o parser por regex saiu |
| `#exercise` e `#diagram` antes do primeiro lance sumiam | Valem para a posição inicial; dentro de variante, aviso |
| Comentário final perdido depois de variante só com comentário | Vai para o último lance |
| "Só exercícios" com sumário apontando para partidas ausentes; capítulos do EPUB com o título de outra partida | Bloco, elementos e título andam juntos (`ConversionResult.add_block`) |
| "Inserir diagrama" na posição errada com `$10`, `$18`, comentário citando lances ou emoji | O lance é procurado com o símbolo do NAG e sem os comentários; posição do Qt convertida |

### Arquivos

| Defeito | Correção |
|---|---|
| EPUB "gravado" sem gravar (arquivo aberto, disco cheio) | Erros do ebooklib deixam de ser engolidos |
| Falha no meio destruía o arquivo anterior (PGN, CSS, EPUB, DOCX, preferências) | `safe_write.replacing`: grava ao lado e troca no fim |
| `style.css` comum quebrava o livro anterior da pasta | CSS dentro do HTML, como a janela já fazia. **`style.css` não é mais gravado** |
| PDF com milhares de partidas parava em 180 s | Limite proporcional ao tamanho, com mensagem em português |
| PDF sem título e autor; EPUB sem rodapé; título de 300 letras derrubava o DOCX | Metadados sempre; página de rodapé; propriedades cortadas em 255 |
| DOCX quadrático no número de diagramas | Contador de ids no lugar da busca no documento inteiro |
| Foto cortada virava capa de exemplo sem aviso; título e lombada cortados ou fora da folha | A foto é decodificada na conferência; reticências e ajuste também para o autor |

### Janela

Perguntam antes de perder trabalho: abrir PGN e recentes, gerar enquanto o HTML é editado, salvar por cima de arquivo alterado por outro programa, abrir CSS e fechar durante uma tarefa. CSS e HTML editados continuam marcados como editados (e com desfazer) depois de gerar ou trocar a capa. O `<style>` editado na aba HTML vai para a aba CSS e para o arquivo. "Limpar diagramas" poupa os do livro aberto. A prévia grande vai por arquivo, porque o Chromium limita `setHtml` a 2 MB. "Marcar visíveis" conta uma vez (2 mil partidas: 24 s antes). Preferências ilegíveis voltam ao padrão em vez de impedir a abertura.

## Mudanças que alteram testes antigos

- Golden `16_escape`: `\"` numa tag sai como `"`.
- `test_g7_localizar`: "anterior" com o cursor no fim de um achado vai para esse achado.
- `test_capa`: texto de capa com linhas a mais ganha reticências (antes era cortado sem sinal).
- Validação de um texto só com tags vazias: "nenhuma partida", como no livro.

## Segunda leitura: regressões das próprias correções

Uma revisão independente do diff comparou o ramo com o `main` em 446 arquivos PGN reais (127 mil partidas) e achou oito problemas criados pelas correções. Todos foram corrigidos, menos o indicado no fim.

| Regressão | Correção |
|---|---|
| Um único acento certo na linha impedia o reparo da linha inteira; com o BOM em dupla codificação, a primeira partida sumia | O acento certo protege só os pares que também são texto comum (letra acentuada + aspa, travessão ou reticências) |
| Romeno e vietnamita deixaram de ser reparados | `Ș ș Ț ț` e as letras `á»`/`áº` voltaram à lista |
| Gravar falhava com o arquivo aberto em outro programa (antivírus, OneDrive) | Cinco tentativas em meio segundo; depois, cópia do rascunho pronto por cima |
| "Partidas: 1 de 1" no modo "só exercícios" | O total é o do arquivo |
| Partida válida acusada: tag com hífen, `{` numa tag, comentário que cita uma tag, texto depois do resultado | A busca ignora cabeçalhos e para no resultado |
| Trocar a capa levava o cursor para dentro da capa | `text_find.changed_span`: só o trecho diferente é trocado |
| Digitar no HTML de livro grande ficou mais lento | A janela lê só até o fim do `<style>` |

A mesma leitura achou um defeito antigo, também corrigido: um `)` depois de lance ilegal derrubava a leitura do arquivo inteiro (`IndexError`).

Depois disso, as diferenças para o `main` nos 446 arquivos são o BOM retirado e três linhas de texto já corrompido na origem.

## Medidas

- CRAP: nenhuma função do programa com 10 ou mais. Em `tools/` há 13, quase todas de scripts de captura e medição sem testes, como antes.
- Duplicação: nenhum par com 0,8 ou mais.
- Mutação em `pgn_parsing`, `converter`, `models`, `text_find`, `plain_text` e `safe_write`: 192 mutantes, 164 mortos na rodada. Dos 28 restantes, os relevantes ganharam teste ou eram código morto (removido); `text_find`, repetido com os testes da janela, ficou em 28 de 29; `strict=True` e `maxsplit=1` são equivalentes. A rodada não foi repetida depois disso. Os módulos da janela e os exportadores não passaram pelo mutator nesta revisão.

## O que ficou de fora

- Permissões próprias (ACL) dadas a um arquivo no Windows se perdem quando ele é regravado: vale a permissão da pasta.
- O executável e o instalador não foram refeitos.
