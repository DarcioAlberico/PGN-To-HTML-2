# 0008. Projeto do livro em JSON e servidor MCP para a IA

**Status:** aceita (2026-12-30).

## Contexto

A linha de comando só convertia: não escolhia tema, partidas nem análise, que existiam só na janela. O usuário pediu uma CLI completa e que uma IA pudesse usar o programa para gerar capas e diagramação. Uma IA não vê a janela: precisa de dados com formato fixo, erros que digam o que corrigir e imagens do resultado.

## Decisão

- **Projeto (`book_project.py`):** um JSON define o livro inteiro. Opções da linha de comando e chamadas da IA viram um projeto, e `book_build.py` gera a partir dele. Um esquema só valida, descreve os campos para a IA e aparece em `projeto esquema`. Valor inválido é erro, não volta ao padrão em silêncio como nas preferências da janela.
- **A IA vem de fora:** o programa é a ferramenta, por MCP (`mcp_server.py`) ou pelos comandos com `--json`. Ele não chama nenhuma API de IA nem guarda chave.
- **Protocolo MCP escrito aqui, sem SDK:** são quatro métodos em JSON-RPC, uma mensagem por linha. O SDK oficial traria um servidor web e outras dependências para o executável. Tudo roda na thread principal, que o Qt das capas exige.
- **Capa livre em SVG (`cover_svg.py`):** lista fechada de elementos e nenhum endereço externo, porque a capa vai dentro do HTML do livro. Quebra de linha, peças e tabuleiros têm atalhos: são o que uma IA erra ao calcular à mão.
- **Limites do servidor:** lê e grava só dentro de `--root`; não troca livro existente sem `overwrite`; o motor de análise é o de `--engine`, nunca um caminho dado pela IA, que seria executar qualquer programa.

## Consequências

- Campo novo da capa precisa entrar em `COVER_SCHEMA`; um teste compara com `CoverSettings`.
- Versão nova do protocolo MCP é trabalho nosso. A lista de versões aceitas está em `mcp_server.PROTOCOLS`.
- A janela não abre nem grava o projeto: as preferências dela continuam em arquivo próprio.
- Pela linha de comando, como na janela, o CSS pode citar imagens da internet ou do disco. Pelo MCP, não: seria um jeito de ler fora de `--root`.
