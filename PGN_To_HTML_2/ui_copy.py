# -*- coding: utf-8 -*-
"""Regras do guia de texto da janela (docs/interface-grafica/01-spec.md §8; Interface Grafica 6.1).

Puro, sem Qt. problems(texto) lista o que fere o guia: palavra sem acento, termo
que o glossario troca por outro, "(s)" em vez de plural certo, "!", tres pontos
em ASCII (o certo e "…") e texto todo em maiusculas. tools/ui_texts.py junta os
textos da janela e os testes passam cada um por aqui.
"""
import re

# Palavra sem acento -> com acento. So palavras que nao existem sem acento em portugues
# ("e", "esta", "pais" ficam de fora: sem acento tambem sao palavras).
UNACCENTED = {
    "nao": "não", "voce": "você", "ate": "até", "analise": "análise", "previa": "prévia",
    "secao": "seção", "secoes": "seções", "padrao": "padrão", "opcao": "opção", "opcoes": "opções",
    "exercicio": "exercício", "exercicios": "exercícios", "posicao": "posição", "pagina": "página",
    "conteudo": "conteúdo", "tambem": "também", "ja": "já", "sera": "será", "titulo": "título",
    "rodape": "rodapé", "versao": "versão", "edicao": "edição", "edicoes": "edições",
    "invalido": "inválido", "invalida": "inválida", "automatico": "automático",
    "automatica": "automática", "proximo": "próximo", "proxima": "próxima", "regiao": "região",
    "acao": "ação", "acoes": "ações", "disponivel": "disponível", "indisponivel": "indisponível",
    "possivel": "possível", "unico": "único", "unica": "única", "comentario": "comentário",
    "comentarios": "comentários", "sumario": "sumário", "codigo": "código", "numero": "número",
    "maximo": "máximo", "minimo": "mínimo", "atencao": "atenção", "informacao": "informação",
    "configuracao": "configuração", "selecao": "seleção", "so": "só", "ultimo": "último",
    "ultima": "última", "temporario": "temporário", "temporarios": "temporários",
    "operacao": "operação", "sao": "são", "estao": "estão", "executavel": "executável",
    "obrigatorio": "obrigatório", "grafica": "gráfica", "valido": "válido", "valida": "válida",
    "historico": "histórico", "diagnostico": "diagnóstico",
}

# Termo que o glossario (§8.1) troca por outro na janela.
FORBIDDEN = {
    "Preview": "Prévia", "Viewer": "Prévia", "Cache": "Diagramas temporários",
    "Jogos": "Partidas", "games": "partidas", "Issues": "Problemas", "Carregar": "Abrir",
    "E-reader": "Leitor de e-book ou Tela estreita", "Stockfish": "motor",
    "Processar": "Gerar", "Falha": "Não foi possível / erro", "falha": "erro",
}

ACRONYMS = {"PGN", "HTML", "CSS", "EPUB", "DOCX", "PDF", "UTF", "FEN", "ECO", "NAG", "SVG", "PNG", "SAN"}

_WORD = re.compile(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ-]*")
_PLURAL_HACK = re.compile(r"\w\((?:s|es)\)")


def problems(text):
    """Lista de (regra, trecho, sugestao) que o texto fere; [] se esta de acordo com o guia."""
    return _word_problems(text) + _form_problems(text)


def _word_problems(text):
    """Palavra sem acento ou fora do glossario."""
    found = []
    for word in _WORD.findall(text):
        if word.lower() in UNACCENTED:
            found.append(("acento", word, UNACCENTED[word.lower()]))
        if word in FORBIDDEN:
            found.append(("glossário", word, FORBIDDEN[word]))
    return found


def _form_problems(text):
    """"(s)" no lugar de plural, exclamacao, tres pontos e texto todo em caixa alta."""
    found = [("plural", match.group(0), "plural(n, singular, plural)") for match in _PLURAL_HACK.finditer(text)]
    if "!" in text:
        found.append(("exclamação", "!", "sem exclamação"))
    if "..." in text:
        found.append(("reticências", "...", "…"))
    letters = [word for word in _WORD.findall(text) if len(word) > 1]
    if letters and all(word.isupper() for word in letters) and not all(word in ACRONYMS for word in letters):
        found.append(("caixa alta", text, "caixa de sentença"))
    return found
