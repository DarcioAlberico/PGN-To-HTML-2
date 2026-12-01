# -*- coding: utf-8 -*-
"""Mensagens de resultado da conversão, iguais em todos os fluxos (RF-11).

Funções puras, sem Qt: a janela só mostra o que elas devolvem. Uma conversão
com partida inválida ou com avisos nunca é anunciada como simples sucesso, e
a lista completa de avisos vai para os detalhes, que a caixa de diálogo
mostra com rolagem.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class ResultMessage:
    tone: str  # "info" | "warning"
    title: str
    text: str
    details: str = ""


def _counts(result):
    parts = [f"{len(result.summaries)} partida(s)"]
    if result.invalid_games:
        parts.append(f"{result.invalid_games} com erro de PGN")
    if result.warnings:
        parts.append(f"{len(result.warnings)} aviso(s)")
    return parts


def status_text(result):
    return "Pronto: " + ", ".join(_counts(result)) + "."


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
