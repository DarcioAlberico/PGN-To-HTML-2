# -*- coding: utf-8 -*-
"""Nome em portugues das aberturas por codigo ECO, por faixa (A00 a E99).

Usado no indice de aberturas quando a partida nao traz a tag Opening. So o nome da
familia: a variante exata depende dos lances, e o codigo ja a diz a quem conhece o ECO.
"""
import re
from bisect import bisect_right

# (primeiro codigo da faixa, nome); a faixa vai ate o codigo seguinte da lista.
FAMILIES = (
    ("A00", "Aberturas irregulares"),
    ("A01", "Abertura Larsen"),
    ("A02", "Abertura Bird"),
    ("A04", "Abertura Réti"),
    ("A10", "Abertura Inglesa"),
    ("A40", "Jogo do peão da dama"),
    ("A42", "Defesa Moderna"),
    ("A43", "Defesa Benoni"),
    ("A45", "Jogo do peão da dama"),
    ("A51", "Gambito Budapeste"),
    ("A53", "Defesa Índia Antiga"),
    ("A56", "Defesa Benoni"),
    ("A57", "Gambito Benko"),
    ("A60", "Defesa Benoni"),
    ("A80", "Defesa Holandesa"),
    ("B00", "Jogo do peão do rei"),
    ("B01", "Defesa Escandinava"),
    ("B02", "Defesa Alekhine"),
    ("B06", "Defesa Moderna"),
    ("B07", "Defesa Pirc"),
    ("B10", "Defesa Caro-Kann"),
    ("B20", "Defesa Siciliana"),
    ("C00", "Defesa Francesa"),
    ("C20", "Jogo do peão do rei"),
    ("C21", "Jogo Central"),
    ("C23", "Abertura do Bispo"),
    ("C25", "Abertura Vienense"),
    ("C30", "Gambito do Rei"),
    ("C40", "Jogo do peão do rei"),
    ("C41", "Defesa Philidor"),
    ("C42", "Defesa Petrov"),
    ("C44", "Jogo do peão do rei"),
    ("C45", "Abertura Escocesa"),
    ("C46", "Abertura dos Três Cavalos"),
    ("C47", "Abertura dos Quatro Cavalos"),
    ("C50", "Abertura Italiana"),
    ("C51", "Gambito Evans"),
    ("C53", "Abertura Italiana"),
    ("C55", "Defesa dos Dois Cavalos"),
    ("C60", "Abertura Espanhola"),
    ("D00", "Jogo do peão da dama"),
    ("D06", "Gambito da Dama"),
    ("D07", "Defesa Chigorin"),
    ("D08", "Contragambito Albin"),
    ("D10", "Defesa Eslava"),
    ("D20", "Gambito da Dama Aceito"),
    ("D30", "Gambito da Dama Recusado"),
    ("D32", "Defesa Tarrasch"),
    ("D35", "Gambito da Dama Recusado"),
    ("D40", "Defesa Semi-Tarrasch"),
    ("D43", "Defesa Semieslava"),
    ("D50", "Gambito da Dama Recusado"),
    ("D70", "Defesa Grünfeld"),
    ("E00", "Jogo do peão da dama"),
    ("E01", "Abertura Catalã"),
    ("E10", "Jogo do peão da dama"),
    ("E11", "Defesa Bogo-Índia"),
    ("E12", "Defesa Índia da Dama"),
    ("E20", "Defesa Nimzo-Índia"),
    ("E60", "Defesa Índia do Rei"),
)
_STARTS = [start for start, _name in FAMILIES]
_CODE = re.compile(r"\s*([A-Ea-e])\s*(\d\d)(?!\d)")


def eco_code(text):
    """Codigo ECO de tres caracteres ("b90", "B90a", "B90/12" -> "B90"); "" se nao for um."""
    match = _CODE.match(text or "")
    return match.group(1).upper() + match.group(2) if match else ""


def family_name(code):
    """Nome da familia de um codigo de eco_code; "" para o vazio."""
    return FAMILIES[bisect_right(_STARTS, code) - 1][1] if code else ""
