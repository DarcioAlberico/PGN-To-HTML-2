# -*- coding: utf-8 -*-
"""Mensagens de resultado da conversão, iguais em todos os fluxos (RF-11).

Funções puras, sem Qt: a janela só mostra o que elas devolvem. Uma conversão
com partida inválida ou com avisos nunca é anunciada como simples sucesso, e
a lista completa de avisos vai para os detalhes, que a caixa de diálogo
mostra com rolagem.
"""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ResultMessage:
    tone: str  # "info" | "warning"
    title: str
    text: str
    details: str = ""


def plural(count, singular, plural_form):
    """'1 aviso', '2 avisos': nunca 'aviso(s)' (guia de texto da Interface Grafica, §8)."""
    return f"{count} {singular if count == 1 else plural_form}"


_PROGRESS = re.compile(r"(\d+)/(\d+)")


def parse_progress(text):
    """(feito, total) do ultimo 'N/M' do texto do worker ('partida 12/300', 'lance 7/80'); None sem contagem."""
    matches = _PROGRESS.findall(text or "")
    if not matches:
        return None
    done, total = (int(value) for value in matches[-1])
    return (done, total) if total > 0 else None


def _counts(result):
    parts = [plural(len(result.summaries), "partida", "partidas")]
    if result.invalid_games:
        parts.append(f"{result.invalid_games} com erro de PGN")
    if result.warnings:
        parts.append(plural(len(result.warnings), "aviso", "avisos"))
    return parts


def status_text(result):
    return "Livro gerado: " + ", ".join(_counts(result)) + "."


def result_message(result, success_title, success_text):
    parts = _counts(result)
    if result.invalid_games:
        parts[1] += " (texto original preservado)"
    summary = ", ".join(parts) + "."
    if not result.warnings and not result.invalid_games:
        return ResultMessage("info", success_title, f"{success_text}\n\n{summary}")
    return ResultMessage(
        "warning",
        "Concluído com avisos",
        f"{success_text}\n\n{summary}\n\nVeja a lista completa em Detalhes.",
        "\n".join(result.warnings),
    )
