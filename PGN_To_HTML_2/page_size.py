# -*- coding: utf-8 -*-
"""Formato da pagina do livro: A4 ou o de livro de xadrez, 17 x 24 cm (PDF, DOCX e HTML impresso).

A capa e desenhada na proporcao do A4 (1,414); a de 17 x 24 e 1,412. A mesma arte serve: ajustada a
folha, a diferenca e de menos de meio milimetro.

Puro, sem Qt.
"""
from dataclasses import dataclass

A4 = "a4"


@dataclass(frozen=True)
class PageSize:
    label: str
    width_mm: int
    height_mm: int
    margin_mm: int
    scale: float  # letra em relacao a da folha A4

    @property
    def size_mm(self):
        return self.width_mm, self.height_mm


PAGE_SIZES = {
    A4: PageSize("A4 (21 × 29,7 cm)", 210, 297, 18, 1.0),
    "17x24": PageSize("Livro (17 × 24 cm)", 170, 240, 15, 0.88),
}


def normalize(key):
    if key in PAGE_SIZES:
        return key
    raise ValueError(f"Formato de página desconhecido: {key} (use {' ou '.join(PAGE_SIZES)}).")


# Um <style> so do formato, depois do tema: trocar o tema na janela nao o apaga.
def style_html(key):
    """'' no A4: o livro de sempre, e quem imprime do navegador escolhe o papel."""
    if key == A4:
        return ""
    size = PAGE_SIZES[key]
    return f"""<style id="book-page">
@page {{ size: {size.width_mm}mm {size.height_mm}mm; margin: {size.margin_mm}mm; }}
:root {{
    --book-page-width: {size.width_mm}mm;
    --book-page-height: {size.height_mm}mm;
    --book-page-margin: {size.margin_mm}mm;
    --book-page-scale: {size.scale};
}}
@media print {{
    body {{ {FONT_CSS} }}
    {DIAGRAM_CSS}
    .headers {{ break-inside: avoid; break-after: avoid; }}
    body .book-cover svg {{ height: {size.height_mm - 2 * size.margin_mm - 1}mm; }}
}}
</style>"""


# Tambem usados pela previa da folha (preview_html).
FONT_CSS = "font-size: calc(var(--book-print-size, var(--book-size, 100%)) * var(--book-page-scale));"
DIAGRAM_CSS = ".diagram img { max-width: 88%; }"
