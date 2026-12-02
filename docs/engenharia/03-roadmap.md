# Roadmap de implementação: PGN → Livro de Xadrez v2

> **Status (2026-12-01):** F0 e F1 foram executados no ramo `melhorias/f0-f1` (já em `main`), com os ajustes descritos em [00-revalidacao-repositorio.md](00-revalidacao-repositorio.md). F2 foi executada no ramo `melhorias/f2` (já em `main`); o portão está registrado em [04-f2-portao.md](04-f2-portao.md). F3 foi executada no ramo `melhorias/f3` (já em `main`); o portão está registrado em [05-f3-portao.md](05-f3-portao.md). F4 foi executada no ramo `melhorias/f4` (já em `main`); o portão está registrado em [06-f4-portao.md](06-f4-portao.md). F5 foi executada no ramo `melhorias/f5` (já em `main`); o portão está registrado em [07-f5-portao.md](07-f5-portao.md). F6 foi executada no ramo `melhorias/f6` (já em `main`); o portão está registrado em [08-f6-portao.md](08-f6-portao.md). **F7 saiu do roadmap:** o plugin `ChessMeridaOCR` não faz parte do projeto (decisão 5 da spec), e sem ele não há núcleo Merida a compartilhar. F8 foi executada no ramo `melhorias/f8` (já em `main`); o portão está registrado em [09-f8-portao.md](09-f8-portao.md). As pendências deixadas por F5, F6 e F8 foram tratadas no ramo `melhorias/pendencias`, registrado em [10-pendencias.md](10-pendencias.md). O roadmap foi escrito sobre a cópia local antiga, e a revalidação diz o que já existia no repositório e o que continua aberto.

Data: 2026-12-01. Referências: [01-analise-e-revisoes.md](01-analise-e-revisoes.md) (achados Bxx, Cxx e Mxx) e [02-spec.md](02-spec.md) (RF, RNF e invariantes).

## Regras de execução (ub-mode)

1. **Uma unidade por vez.** Cada unidade termina verificada e com um commit antes de começar a próxima.
2. **TDD.** Escrever o teste, vê-lo falhar *pelo motivo esperado*, aplicar a mudança mínima e rodar a suíte verde.
3. **Commit** pequeno, com *por quê*, *o que mudou* e *como foi provado*.
4. **Subtrair antes de somar. Fixar o comportamento antes de refatorar.**
5. Cada fase termina num **portão** com critérios mensuráveis. Sem o portão, a fase seguinte não começa.

Tamanhos: **P** (≤ 2 h), **M** (≤ 1 dia), **G** (2–3 dias).

```
F0 Fundação ─► F1 Correções rápidas ─► F2 Fixar comportamento ─► F3 Modelo + travessia única ─► F4 Renderizadores ─► F5 UI/worker
                                                                                                   └──► F6 Apresentação ─► F8 Distribuição
```

---

## F0: Fundação (antes de mexer no código)
*Princípio: "faça primeiro o que ajuda todas as fases seguintes".*

| # | Unidade | Tam. | Verificação |
|---|---|---|---|
| 0.1 | `git init`, `.gitignore` (`__pycache__`, `.idea`, `*_assets/`, `Diagrams/`), commit da **linha de base** sem alterações (M41) | P | `git log` mostra a linha de base; os 17 testes passam |
| 0.2 | Confirmar com o usuário e remover `teste.docx`, `_tmp_image1.png` e `.idea/` | P | Os arquivos saem em commit próprio |
| 0.3 | `pyproject.toml`: dependências e extras `[epub,docx,merida-png]`; configuração de `ruff` e `mypy` (M42) | P | `pip install -e .[all]` funciona num venv limpo |
| 0.4 | `tests/conftest.py` com caminho estável e o log do `chess.pgn` silenciado; migrar para `pytest` sem reescrever os testes (M34) | P | `pytest` funciona de qualquer diretório; saída sem ruído |
| 0.5 | `tools/check.py`: ruff, pytest+coverage, CRAP, duplicação e mutação (versões das ferramentas `crap.py`, `dry.py` e `mutator.py` usadas na análise) (M43) | M | Um comando gera o relatório com os números da linha de base |
| 0.6 | **Subtrair:** apagar `fallback_parse_game`, `_is_parse_failure`, `DOCX_IMPORT_ERROR` e as variáveis `pasta`; remover `diagramas.py`, que fica no histórico (M27) | P | Suíte verde; ruff sem F841; `grep` não encontra referências |

**Portão F0:** o repositório versionado roda `python -m tools.check` e mostra a linha de base: 17 testes, cobertura, CRAP e mutação.

---

## F1: Correções rápidas e isoladas (risco alto, custo baixo)
São correções no código atual que **sobrevivem** ao refactor da F3, porque ficam na borda ou no CSS. B1, B6 e B7 ficam de fora de propósito: a causa deles é a travessia duplicada, e consertá-los agora seria consertar duas vezes (*Attack the Premise*).

| # | Unidade | Tam. | Teste que falha primeiro |
|---|---|---|---|
| 1.1 | **B3/C8** Escapar `Result` e trocar `_escape_html` por `html.escape(quote=True)` (RNF-03) | P | `[Result "<b>X</b>"]` sem `<b>` no HTML |
| 1.2 | **B4** EPUB: `chapter.add_link(... style/style.css)` (RF-09) | P | Abrir o zip; o `p1.xhtml` contém `<link ... style/style.css`. O teste atual só checa a fonte e por isso passa |
| 1.3 | **B9** CSS `pre { white-space: pre-wrap; overflow-wrap: anywhere }` (RF-08) | P | Teste de CSS, mais verificação manual a 375 px: `scrollWidth == innerWidth` |
| 1.4 | **B2** NAG desconhecido vira `$n`; completar a tabela $1–$139 e corrigir $142 (hoje "⌓" com o rótulo errado "Counterplay") (RF-04) | P | `1. e4 $13 e5 $10` resulta em `1. e4∞ e5=` |
| 1.5 | **C2/C1** DOCX e Processar convertem em pasta temporária (RF-10, RF-12) | P | Depois de `salvar_docx`, a pasta de destino contém só o `.docx` |
| 1.6 | **C7** `render_merida_diagram_png`: registrar a causa da falha do Qt e incluí-la no erro final (RF-11) | P | Com o Qt indisponível e sem PIL, a mensagem cita as duas causas |
| 1.7 | **C6** Leitura com fallback para cp1252 e aviso (RF-02) | P | Bytes cp1252 com "Ló" abrem e geram um aviso |

**Portão F1:** os 7 bugs têm teste de regressão; suíte verde; mutação do núcleo ≥ linha de base.

---

## F2: Fixar o comportamento (preparar o refactor)
*Princípio: "Pin what the code does".*

| # | Unidade | Tam. | Verificação |
|---|---|---|---|
| 2.0 | **Matar os sobreviventes críticos da mutação**: testes de *conteúdo* para os comentários da linha principal, o cabeçalho, o resultado, o comentário inicial, o escape e os avisos de `convert_pgn` (análise, R8) | P | Mutação dos mutantes lógicos de `process_game` sobe de 51% para ≥ 80% |
| 2.1 | Corpus `tests/corpus/` com cerca de 20 PGNs: variantes aninhadas, preta depois de subvariante, FEN sem SetUp, `[%clk]`, cp1252, inválidos, lixo entre partidas e 1 partida real longa anotada | M | Os arquivos são versionados e cada um tem uma linha no README do corpus explicando o caso |
| 2.2 | Testes *golden*: HTML normalizado (sem rodapé) de cada PGN do corpus. Os bugs conhecidos (B1, B5–B8, B10–B12) ficam marcados como `xfail` com referência | M | Golden verde; os `xfail` listam os bugs abertos |
| 2.3 | Teste de propriedade com `hypothesis` (invariante 1: fidelidade de lances) sobre o código atual | M | Encontra B1/B6 ou fica verde nos casos sem comentário (documentar) |
| 2.4 | Teste de desempenho: 300 partidas, seed 1, que hoje leva 12,2 s. Marcado `slow`, só registra o tempo | P | O número fica registrado no relatório |

**Portão F2:** o golden cobre todos os ramos de `process_game` e `build_variation_string` (cobertura ≥ 95% nessas funções). Mutação do núcleo ≥ 80% ou sobreviventes listados e justificados.

---

## F3: Modelo de domínio e travessia única (*Redesign from first principles*)

| # | Unidade | Tam. | Verificação |
|---|---|---|---|
| 3.1 | `pgnbook/domain.py` e `nags.py`: dataclasses congeladas, `DiagramStyle` como Enum, glossário no docstring (M14, M16) | M | `mypy --strict` verde; testes de construção e imutabilidade |
| 3.2 | `parsing.py`: `parse_book(text) -> Book` com uma **única** travessia recursiva usando `Board.push/pop` (M01, M23), separação dos comandos `[%…]` (M04) e entradas inválidas e texto extra (M05) | G | Testes de unidade de RF-01, RF-03, RF-05 e RF-06, escritos antes |
| 3.3 | `render/html.py` mínimo: `Book → blocos HTML` equivalentes aos atuais, com a regra `needs_black_number` num só lugar | G | Golden da F2 verde. Os `xfail` de B1, B6 e B7 passam a `pass` e o marcador sai |
| 3.4 | `convert_pgn` vira um adapter: `parse_book` + `render_html`, com a mesma assinatura e o mesmo `ConversionResult` | P | Os 17 testes originais e o golden verdes |
| 3.5 | Remover `GameHtmlBuilder` | P | Suíte verde; CRAP de `process_game` e `build_variation_string` desaparece |

**Portão F3:**
- Invariantes 1–4 verdes no `hypothesis` (≥ 500 exemplos).
- RNF-01: 300 partidas em ≤ 1,5 s.
- Mutação ≥ 80% em `domain` e `parsing`.
- Nenhuma função com CRAP ≥ 10 em `parsing`.

---

## F4: Renderizadores e exportadores a partir do modelo

| # | Unidade | Tam. | Verificação |
|---|---|---|---|
| 4.1 | Ativos por ID lógico: `render_html(book, asset_url=fn)`; `export.write_html_bundle` resolve os caminhos sem `str.replace`. Limpa os diagramas órfãos do próprio `_assets` (M17) | M | Teste com dois livros na mesma pasta, salvar de novo e nomes com espaço |
| 4.2 | Cache de diagramas por `(fen, flipped, style)` (M24) | P | 150 FEN iguais geram 1 arquivo; tempo medido |
| 4.3 | `render/docx.py` direto do modelo. **Apagar `DocxBlockParser`** (M15) | G | Invariante 5 (SAN DOCX = SAN HTML); quebras de linha do inválido preservadas (M12) |
| 4.4 | `render/epub.py`: capítulos com títulos reais, CSS ligado, metadados e identificador estável (M10, M11) | M | Teste que abre o zip; invariante 5 |
| 4.5 | `cli.py` (RF-13) e `--no-timestamp` (RNF-05) | M | Golden via CLI; hash igual em duas execuções |
| 4.6 | Remover o adapter `convert_pgn` e migrar os testes antigos para a API nova | P | Suíte verde; nenhum import de `PGN_para_Livro_PERFEITO8` fora de `ui` |

**Portão F4:** os três formatos saem do mesmo `Book`; invariante 5 verde; nenhuma função com CRAP ≥ 10 em `render`/`export`; duplicação ≥ 0,8 zerada fora do plugin.

---

## F5: Interface, worker único e ciclo de vida

| # | Unidade | Tam. | Verificação |
|---|---|---|---|
| 5.1 | `ui/worker.py`: uma thread com fila de comandos, cancelamento e eventos tipados. Testado **sem Tk** (M19) | M | Teste: dois comandos seguidos são executados em série; cancelar interrompe entre partidas |
| 5.2 | `App` usa o worker: botões desabilitados durante o trabalho; preview e exportações fora da thread da UI (C4, C5) | M | Teste com doubles; verificação manual com um PGN de 10 mil partidas sem congelar |
| 5.3 | Cache do `Book`: as exportações reutilizam a conversão e a invalidam se o texto, o estilo ou as opções mudarem (M20) | P | Teste: exportar duas vezes converte uma vez |
| 5.4 | Temporários gerenciados e apagados ao sair (C3, M21) | P | Teste: depois de `App.close()`, não restam pastas `pgn_preview_*` |
| 5.5 | Apresentação de avisos única: contagem correta, lista rolável, sem anunciar "sucesso" quando há inválidas (C9, M22, RF-11) | P | Teste nos 5 fluxos |
| 5.6 | Painel direito com resumo em vez do HTML inteiro (M25); textos em pt-BR com acentuação (M40) | P | Manual mais *snapshot* das strings |

**Portão F5:** a UI não congela com 10 mil partidas; `check_queue` é substituído por um consumidor com CRAP < 10; nada é gravado fora dos destinos escolhidos.

---

## F6: Apresentação e leitura

| # | Unidade | Tam. | Verificação |
|---|---|---|---|
| 6.1 | Cabeçalho completo, sem campos desconhecidos, com datas parciais (B10, B12, RF-06) | P | Golden atualizado e revisado |
| 6.2 | Comentários inline até o limite (M35) | P | Golden, mais verificação visual em 360 px e 1280 px |
| 6.3 | Diagrama inicial com FEN sem SetUp; legenda de quem joga; opção de inverter (B11, M38) | P | Testes RF-07 |
| 6.4 | `[%diag]` e `[%diag flip]` para diagramas intermediários (RF-05). **Depende da decisão em aberto 3** | M | Teste: diagrama da posição depois do lance |
| 6.5 | Sumário com âncoras (HTML), `nav` (EPUB) e títulos (DOCX) (M37) | M | Testes por formato |
| 6.6 | Diálogo de opções do livro: título, autor, limite inline e rodapé (M39) | M | Teste de UI com doubles |
| 6.7 | Validação visual: tela 360/1280 px e PDF A4, nos dois estilos, com partida longa e com variantes. Capturas em `docs/preview-validacao/` | P | Registro de navegador, versão e achados |

**Portão F6:** checklist visual aprovado pelo usuário; acessibilidade (RNF-09) verificada.

---

## F7: removida

O plugin Sigil `ChessMeridaOCR` não faz parte do projeto; serviu só de inspiração (decisão 5 da spec). As unidades 7.1 a 7.3 existiam para compartilhar o código Merida com ele e para corrigir o próprio plugin. Sem o plugin, não há o que compartilhar: o dryer já mede 0 pares duplicados. A única pendência real que tinha ido para F7, os testes de `_read_font_names`, foi para F8 (8.5). A busca da fonte na pasta `ChessMeridaOCR` saiu do código.

---

## F8: Distribuição e documentação

| # | Unidade | Tam. | Verificação |
|---|---|---|---|
| 8.1 | Fonte via `importlib.resources` (RNF-06) | P | Teste de instalação em venv limpo, fora do repositório |
| 8.2 | README (uso, GUI, CLI, formatos), glossário e ADRs: modelo vs. HTML intermediário, worker único, `[%diag]` (M44) | P | Revisão |
| 8.3 | PyInstaller para Windows, se a decisão 4 for "sim" (M45) | M | O executável converte o corpus numa máquina sem Python |
| 8.4 | Marcar a spec anterior como substituída (neste repositório: `PLANO_MELHORIAS.md` e `FINDINGS_REVISAO_GERAL.md`, movidos para `docs/historico/`) | P | — |
| 8.5 | Testes de `_read_font_names` e `_display_name_from_path` com fontes sintéticas (pendência de F2; CRAP 12,3) | P | crapper abaixo de 10 |

---

## Resumo de esforço e marcos

| Fase | Esforço | Marco entregável |
|---|---|---|
| F0 | ~1,5 dia | Repositório versionado e com métricas |
| F1 | ~1 dia | 7 bugs graves corrigidos, incluindo XSS, EPUB ilegível e mobile |
| F2 | ~2 dias | Comportamento fixado por golden e propriedades |
| F3 | ~4 dias | Notação fiel (B1, B5–B8) e conversão cerca de 8× mais rápida |
| F4 | ~4 dias | Três formatos a partir de um modelo; CLI |
| F5 | ~2,5 dias | UI sem travar; converter uma vez, exportar várias |
| F6 | ~3 dias | Livro mais legível: cabeçalho, sumário, diagramas |
| F8 | ~1,5 dia | Instalável e documentado |

**Caminho mínimo de valor:** F0 → F1 corrige os defeitos visíveis em cerca de 2,5 dias. F2 → F3 resolve a fidelidade e o desempenho. O restante pode ser priorizado conforme as decisões em aberto da spec §9.

## Riscos

| Risco | Mitigação |
|---|---|
| O golden fixa bugs como "esperados" | Bugs conhecidos marcados `xfail` com ID; o diff do golden é revisado em cada mudança |
| python-chess muda a API de comentários (`[%…]`) | Fixar a versão no `pyproject`; testes de parsing de comandos |
| ebooklib ignora o `<head>` (causa de B4) | Usar a API `add_link`; teste que abre o zip |
| Mutação lenta (cerca de 3 s por mutante) | Rodar só nos módulos alterados; mutação completa só no portão de fase |
| Tk difícil de testar | Toda a lógica fica fora de `ui/`; a UI testada com doubles, como já é feito |
