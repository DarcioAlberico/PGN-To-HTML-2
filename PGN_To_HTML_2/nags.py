# -*- coding: utf-8 -*-
"""NAGs (Numeric Annotation Glyphs) e seus símbolos.

Um NAG sem símbolo aparece como "$n": nenhuma anotação some do livro.
"""

NAG_MAP = {
    0: "",   # Anotação nula
    1: "!",
    2: "?",
    3: "‼",
    4: "⁇",
    5: "!?",
    6: "?!",
    7: "□",  # Lance único
    8: "□",  # Lance único
    10: "=",  # Posição igual
    11: "=",
    12: "=",
    13: "∞",  # Posição pouco clara
    14: "⩲",
    15: "⩱",
    16: "±",
    17: "∓",
    18: "+-",
    19: "-+",
    20: "+-",  # Vantagem decisiva (esmagadora)
    21: "-+",
    22: "⨀",  # Zugzwang
    23: "⨀",
    26: "○",  # Vantagem de espaço
    27: "○",
    32: "⟳",  # Desenvolvimento
    33: "⟳",
    36: "↑",  # Iniciativa
    37: "↑",
    40: "→",  # Ataque
    41: "→",
    44: "⯹",  # Compensação
    132: "⇆",  # Contrajogo
    133: "⇆",
    138: "⨁",  # Apuro de tempo
    139: "⨁",
    140: "∆",  # Com a ideia
    141: "∇",  # Dirigido contra
    142: "⌓",  # Melhor é
    146: "N",  # Novidade
}


def get_nag_symbol(nag_int):
    return NAG_MAP.get(nag_int, f"${nag_int}")
