# -*- coding: utf-8 -*-
"""Gravacao que nunca deixa um arquivo pela metade.

Abrir o destino com "w" o esvazia na hora: disco cheio, falha ou programa encerrado no meio
da escrita destruia o arquivo que existia. Aqui o conteudo vai para um arquivo ao lado, que so
toma o lugar do destino depois de completo.
"""
import contextlib
import errno
import os
import secrets
import shutil
import time

SWAP_TRIES = 5
SWAP_WAIT = 0.1  # segundos entre as tentativas


@contextlib.contextmanager
def replacing(path):
    """Caminho provisorio (mesma pasta e extensao); sem erro no bloco, vira `path`."""
    target = os.path.realpath(path)  # um atalho continua atalho
    folder, name = os.path.split(target)
    stem, extension = os.path.splitext(name)
    draft = os.path.join(folder, f".{stem[:40]}-{secrets.token_hex(4)}{extension}")
    try:
        yield draft
        _swap(draft, target)
    finally:
        with contextlib.suppress(OSError):
            os.remove(draft)  # so existe ainda se algo falhou


def _swap(draft, target):
    """Poe o rascunho pronto no lugar do destino.

    O Windows recusa a troca enquanto outro programa (antivirus, OneDrive, um leitor) esta com o
    destino aberto. Se ele nao soltar logo, copia o conteudo por cima, que costuma ser permitido.
    """
    if os.path.exists(target):
        if not os.access(target, os.W_OK):
            raise PermissionError(errno.EACCES, "Arquivo somente leitura", target)
        shutil.copymode(target, draft)
    for _attempt in range(SWAP_TRIES):
        try:
            return os.replace(draft, target)
        except PermissionError:
            time.sleep(SWAP_WAIT)
    shutil.copyfile(draft, target)


def ensure_folder(path):
    """Pasta do livro exportado, criada se faltar (como o HTML sempre fez)."""
    os.makedirs(os.path.dirname(os.path.realpath(path)), exist_ok=True)


def write_bytes(path, data):
    with replacing(path) as draft:
        with open(draft, "wb") as file_obj:
            file_obj.write(data)


def write_text(path, text, newline=None):
    with replacing(path) as draft:
        with open(draft, "w", encoding="utf-8", newline=newline) as file_obj:
            file_obj.write(text)
