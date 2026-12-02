# 0002. Modelo imutável e elementos de página no lugar de HTML intermediário

**Status:** aceita (F3 e F4, 2026-12-01). Registros: [05-f3-portao.md](../engenharia/05-f3-portao.md), [06-f4-portao.md](../engenharia/06-f4-portao.md).

## Contexto

O programa gerava HTML e, para o DOCX, relia esse HTML com um `HTMLParser` (`DocxBlockParser`, complexidade 27) que dependia das classes CSS. Uma mudança de aparência quebrava o DOCX. O EPUB e o PDF partiam do mesmo HTML. Não havia um lugar onde "o que a página tem" fosse decidido uma vez.

## Decisão

Duas camadas de dados imutáveis (`@dataclass(frozen=True)`):

1. **Modelo de domínio** (`domain.py`): `Book` → `BookEntry` → `ParsedGame` ou `InvalidGame` → `MoveItem`. É o PGN entendido, sem nada de apresentação.
2. **Elementos de página** (`page.py`): `Heading`, `Moves`, `Figure`, `Variation`, `Exercise`... O `GameRenderer` decide a estrutura da partida uma vez, nesses elementos.

Cada formato desenha os mesmos elementos: `page.to_html` para HTML, EPUB e PDF, e `DocxWriter` (um método por tipo de elemento) para o DOCX.

## Consequências

- O DOCX não depende mais do CSS, e o mesmo conteúdo sai em todos os formatos. A invariante 5 dos testes de propriedade confere que o texto do DOCX é o mesmo do HTML.
- Um elemento novo (por exemplo, a legenda do diagrama em F6) precisa de um método em cada formato. Os testes mostram quando falta um.
- `ConversionResult` carrega os blocos HTML e os elementos em paralelo (`blocks` e `block_elements`), por compatibilidade com quem lê os blocos HTML.
