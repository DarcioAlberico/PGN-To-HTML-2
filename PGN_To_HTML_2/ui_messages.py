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


def number(count):
    """Numero com o milhar do portugues: 2170 -> '2.170'."""
    return f"{count:,}".replace(",", ".")


def plural(count, singular, plural_form):
    """'1 aviso', '2 avisos', '2.170 modelos': nunca 'aviso(s)' (guia de texto da Interface Grafica, §8)."""
    return f"{number(count)} {singular if count == 1 else plural_form}"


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


# ---------------------------------------------------------------- painel Problemas (Interface Grafica 3.1/3.2)

@dataclass(frozen=True)
class Problem:
    """Uma linha do painel Problemas: gravidade, partida (ou None = arquivo), linha e texto."""

    severity: str  # "error" | "warning"
    game: object  # int | None
    line: object  # int | None
    text: str

    @property
    def severity_label(self):
        return "Erro" if self.severity == "error" else "Aviso"

    @property
    def location(self):
        if self.game is None:
            return "Arquivo"
        return f"Partida {self.game}, linha {self.line}" if self.line else f"Partida {self.game}"


_GAME_PREFIX = re.compile(r"Partida (\d+): (.*)", re.DOTALL)
_QUOTED_SAN = re.compile(r"'([^'\s]+)'")


def _game_end(lines, start):
    """Indice (0...) da linha em que a partida iniciada em start termina: a proxima tag
    depois de algum texto de lances, ou o fim do texto."""
    seen_moves = False
    for index in range(start, len(lines)):
        stripped = lines[index].strip()
        if stripped.startswith("[") and seen_moves:
            return index
        if stripped and not stripped.startswith("["):
            seen_moves = True
    return len(lines)


def _move_line(pgn_text, start_line, message):
    """Linha do lance citado na mensagem ('illegal san: 'Bh6' ...'), dentro da partida; senao a de inicio."""
    match = _QUOTED_SAN.search(message or "")
    if not pgn_text or not start_line or not match:
        return start_line
    lines = pgn_text.splitlines()
    pattern = re.compile(rf"(?<![\w]){re.escape(match.group(1))}(?![\w])")
    for index in range(start_line - 1, _game_end(lines, start_line - 1)):
        if pattern.search(lines[index]):
            return index + 1
    return start_line


def problems_from_result(result, pgn_text=None):
    """Avisos da conversao como problemas; 'Partida N: erro de PGN' e erro, o resto e aviso."""
    problems = []
    for warning in result.warnings:
        match = _GAME_PREFIX.match(warning)
        if not match:
            problems.append(Problem("warning", None, None, warning))
            continue
        game, text = int(match.group(1)), match.group(2)
        severity = "error" if text.startswith("erro de PGN") else "warning"
        line = result.game_lines.get(game)
        if severity == "error":
            line = _move_line(pgn_text, line, text)
        problems.append(Problem(severity, game, line, text))
    return problems


def problems_from_validation(issues, pgn_text=None):
    problems = []
    for issue in issues:
        game = issue.game_index or None
        line = issue.line or None
        if issue.severity == "error":
            line = _move_line(pgn_text, line, issue.message)
        problems.append(Problem(issue.severity, game, line, issue.message))
    return problems


# ---------------------------------------------------------------- erros (Interface Grafica 3.4)

# acao -> (verbo, titulo, leitura ou escrita)
_ACTIONS = {
    "open_pgn": ("abrir", "Não foi possível abrir o PGN", "leitura"),
    "save_pgn": ("salvar", "Não foi possível salvar o PGN", "escrita"),
    "export": ("exportar", "Não foi possível exportar o livro", "escrita"),
    "open_css": ("abrir", "Não foi possível abrir o CSS", "leitura"),
    "save_css": ("salvar", "Não foi possível salvar o CSS", "escrita"),
    "browser": ("abrir no navegador", "Não foi possível abrir o livro no navegador", "escrita"),
    "task": ("", "A tarefa falhou", "escrita"),
}
_NO_SPACE = 28  # errno.ENOSPC


def _cause(exc, access):
    """(por que, o que fazer) pelo tipo do erro."""
    if isinstance(exc, FileNotFoundError):
        return "O arquivo ou a pasta não existe mais.", "Confira o caminho e tente de novo."
    if isinstance(exc, PermissionError):
        todo = ("Feche-o em outros programas e tente de novo." if access == "leitura"
                else "Feche-o em outros programas ou escolha outra pasta e tente de novo.")
        return f"O arquivo está em uso ou sem permissão de {access}.", todo
    if isinstance(exc, UnicodeError):
        return "O arquivo não está numa codificação de texto conhecida.", "Salve-o como UTF-8 e tente de novo."
    if isinstance(exc, OSError) and exc.errno == _NO_SPACE:
        return "O disco está cheio.", "Libere espaço e tente de novo."
    return "Ocorreu um erro inesperado.", "Tente de novo; se repetir, guarde os detalhes abaixo."


def error_message(action, name, exc):
    """Erro que impede a acao: o que aconteceu + por que + o que fazer; detalhes tecnicos a parte.
    exc pode ser a excecao ou o texto que o worker devolveu."""
    verb, title, access = _ACTIONS[action]
    what = f"Não foi possível {verb} {name}." if verb else f"{title}."
    why, todo = _cause(exc, access)
    details = exc if isinstance(exc, str) else f"{type(exc).__name__}: {exc}"
    return ResultMessage("error", title, f"{what} {why} {todo}", details)


def unavailable_message(fmt, package, python_exe, has_pip):
    """Formato que esta instalacao nao exporta (3.8): explica; o comando do pip so quando ha pip
    (no executavel nao ha, e o comando so confundiria)."""
    text = f"Esta instalação não tem suporte a {fmt} (pacote {package})."
    if has_pip:
        text += f' Para instalar, rode: "{python_exe}" -m pip install {package}'
    return ResultMessage("info", f"{fmt} indisponível", text)


# ---------------------------------------------------------------- G7 (requisitos sem unidade)

def with_elapsed(text, seconds):
    """Tempo decorrido no status depois de 1 s (UI-RF-04): "Gerando o livro… · 3 s"."""
    if seconds < 1:
        return text
    seconds = int(seconds)
    spent = f"{seconds // 60} min {seconds % 60} s" if seconds >= 60 else f"{seconds} s"
    return f"{text} · {spent}"


_EVENT_TAG = re.compile(r"^\s*\[Event\s", re.MULTILINE)
_TAG_BLOCK = re.compile(r"(?:\A|\n[ \t]*\n)\s*\[\w+\s+\"")


def count_games(pgn_text):
    """Numero de partidas pelo [Event] de cada uma ou, sem ele, pelos blocos de tags (sem tags, texto nao vazio conta como uma)."""
    found = len(_EVENT_TAG.findall(pgn_text or "")) or len(_TAG_BLOCK.findall(pgn_text or ""))
    return found or (1 if (pgn_text or "").strip() else 0)


def export_label(text, edited):
    """Item de exportacao que sai do modelo: com o HTML editado, diz que as edicoes nao entram
    (UI-RF-06, D7)."""
    return f"{text} (sem as edições do HTML)" if edited else text
