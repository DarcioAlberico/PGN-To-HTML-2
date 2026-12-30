# -*- coding: utf-8 -*-
"""Lote: um livro por PGN, varios ao mesmo tempo.

Cada livro sai num processo proprio (este mesmo programa, comando converter): o Qt que imprime o PDF
so trabalha na thread principal, e um PGN que derrube o processo nao leva os outros.
"""
import glob
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed

try:
    from . import book_project, book_suggest, converter
except ImportError:
    import book_project
    import book_suggest
    import converter

DONE, FAILED, SKIPPED = "gerado", "erro", "em dia"
# O que e de um livro so e nao passa do projeto modelo para os outros.
_ONE_BOOK_ONLY = {"book": ("title", "subtitle"), "content": ("games", "notes"),
                  "cover": ("isbn", "back_text", "pages", "spine_mm")}


def default_jobs():
    return max(1, min(4, (os.cpu_count() or 2) // 2))


def model_from(project):
    """O projeto sem o que e de um livro so."""
    model = {name: value for name, value in project.items() if name not in ("pgn", "output")}
    for section, names in _ONE_BOOK_ONLY.items():
        if section in model:
            model[section] = {name: value for name, value in model[section].items() if name not in names}
    return model


def find_pgns(sources, recursive=False):
    """[(arquivo, subpasta de saida)] dos arquivos, pastas e padroes (*.pgn) dados."""
    found = {}
    for source in sources:
        folder = source if os.path.isdir(source) else None
        if folder:
            pattern = os.path.join(glob.escape(folder), *(["**"] if recursive else []), "*.pgn")
            paths = sorted(glob.glob(pattern, recursive=recursive))
        else:
            paths = [source] if os.path.isfile(source) else sorted(glob.glob(source))
        if not paths:
            raise ValueError(f"nenhum PGN em {source}")
        for path in paths:
            path = os.path.abspath(path)
            inside = os.path.relpath(os.path.dirname(path), os.path.abspath(folder)) if folder else "."
            found.setdefault(os.path.normcase(path), (path, "" if inside == "." else inside))
    return list(found.values())


def plan(pgns, folder, formats):
    """[(PGN, saidas)]. O HTML vai em pasta propria: Diagrams/ de dois livros na mesma pasta se misturariam."""
    used, books = set(), []
    for path, inside in pgns:
        stem = original = os.path.splitext(os.path.basename(path))[0]
        count = 1
        while os.path.normcase(os.path.join(inside, stem)) in used:
            count += 1
            stem = f"{original} ({count})"
        used.add(os.path.normcase(os.path.join(inside, stem)))
        base = os.path.join(os.path.abspath(folder), inside)
        books.append((path, [os.path.join(base, stem, f"{stem}.html") if kind == "html" else
                             os.path.join(base, f"{stem}.{kind}") for kind in formats]))
    return books


def is_current(sources, outputs):
    """As saidas existem e sao mais novas que o PGN e o modelo."""
    newest = max(os.path.getmtime(path) for path in sources)
    return all(os.path.isfile(path) and os.path.getmtime(path) >= newest for path in outputs)


def book_for(model, pgn, outputs):
    """(projeto do livro, avisos): o modelo com o titulo e o autor que o arquivo sugere."""
    title, author = book_suggest.suggest(pgn, converter.read_pgn_file(pgn)[0])
    given = {name: value for name, value in (("title", title), ("author", author)) if value}
    project = book_project.merge(model, {"pgn": pgn, "output": outputs, "book": given})
    if "cover" in project and not project["book"].get("author"):
        project.pop("cover")
        return project, ["Sem autor no nome do arquivo nem no PGN: o livro saiu sem capa (use --author)."]
    return project, []


def _program():
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "cli.py")]


def _run(project):
    """Relatorio do comando converter para este projeto, num processo novo."""
    with tempfile.TemporaryDirectory(prefix="pgn_lote_") as folder:
        path = os.path.join(folder, "livro.json")
        with open(path, "w", encoding="utf-8") as file_obj:
            json.dump(project, file_obj, ensure_ascii=False)
        done = subprocess.run([*_program(), "converter", path, "--json"], stdin=subprocess.DEVNULL, capture_output=True,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
    try:
        return json.loads(done.stdout.decode("utf-8"))
    except ValueError:
        tail = done.stderr.decode("utf-8", "replace").strip().splitlines()[-1:]
        raise RuntimeError(f"o processo terminou com código {done.returncode}. {' '.join(tail)}".strip()) from None


def build_one(model, pgn, outputs):
    entry = {"pgn": pgn, "status": DONE, "files": [], "warnings": []}
    try:
        project, notes = book_for(model, pgn, outputs)
        report = _run(project)
        if not report["ok"]:
            raise RuntimeError(report["error"]["message"])
        entry.update(title=project["book"].get("title", ""), author=project["book"].get("author", ""),
                     files=report["files"], games=report["games"], warnings=notes + report["warnings"])
    except Exception as exc:  # um livro com defeito nao para o lote
        entry.update(status=FAILED, error=str(exc) or type(exc).__name__)
    return entry


def build_all(model, books, jobs, progress=lambda message: None):
    """Um registro por livro, na ordem de `books`."""
    entries = {}
    pool = ThreadPoolExecutor(max_workers=jobs)
    try:
        waiting = {pool.submit(build_one, model, pgn, outputs): pgn for pgn, outputs in books}
        for count, future in enumerate(as_completed(waiting), 1):
            entry = future.result()
            entries[entry["pgn"]] = entry
            detail = f": {entry['error']}" if entry["status"] == FAILED else ""
            progress(f"[{count}/{len(books)}] {entry['status']}: {os.path.basename(entry['pgn'])}{detail}")
    finally:
        pool.shutdown(cancel_futures=True)  # Ctrl+C: nao comeca os que faltam
    return [entries[pgn] for pgn, _outputs in books]
