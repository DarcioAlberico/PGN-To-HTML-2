# -*- coding: utf-8 -*-
"""Execução das tarefas pesadas da interface, uma por vez, fora da thread da UI.

A interface coleta as entradas (texto, opções, CSS) na thread dela e submete
uma função pura: fn(progress, cancel_event) -> resultado. Uma única thread de
fundo executa as tarefas em série; ninguém mais escreve no estado da
conversão. A interface lê os eventos com drain(), num temporizador:

    ("status", job_id, texto)     progresso
    ("done", job_id, resultado)   terminou
    ("error", job_id, mensagem)   falhou

O cancelamento é cooperativo: cancel() liga o evento que a tarefa consulta.
"""
import itertools
import queue
import threading

_STOP = object()


class BackgroundWorker:
    def __init__(self):
        self._jobs = queue.Queue()
        self._events = queue.Queue()
        self._ids = itertools.count()
        self._lock = threading.Lock()
        self._pending = 0
        self._thread = None
        self.cancel_event = threading.Event()

    @property
    def busy(self):
        with self._lock:
            return self._pending > 0

    def submit(self, fn):
        """Agenda fn(progress, cancel_event) e devolve o id da tarefa."""
        job_id = next(self._ids)
        with self._lock:
            self._pending += 1
        self._ensure_thread()
        self._jobs.put((job_id, fn))
        return job_id

    def cancel(self):
        self.cancel_event.set()

    def drain(self):
        """Eventos acumulados desde a última leitura, em ordem."""
        events = []
        while True:
            try:
                events.append(self._events.get_nowait())
            except queue.Empty:
                return events

    def wait(self, timeout=None):
        """Espera a fila esvaziar (para testes e para o encerramento)."""
        finished = threading.Event()
        threading.Thread(target=lambda: (self._jobs.join(), finished.set()), daemon=True).start()
        return finished.wait(timeout)

    def shutdown(self, timeout=5):
        self.cancel()
        if self._thread is not None:
            self._jobs.put((None, _STOP))
            self._thread.join(timeout)

    # ------------------------------------------------------------ thread de fundo

    def _ensure_thread(self):
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._loop, name="pgn-worker", daemon=True)
            self._thread.start()

    def _loop(self):
        while True:
            job_id, fn = self._jobs.get()
            if fn is _STOP:
                self._jobs.task_done()
                return
            self._run(job_id, fn)

    def _run(self, job_id, fn):
        self.cancel_event.clear()
        try:
            event = ("done", job_id, fn(lambda text: self._events.put(("status", job_id, text)), self.cancel_event))
        except Exception as exc:  # a falha vira evento; a thread continua viva
            event = ("error", job_id, str(exc) or exc.__class__.__name__)
        with self._lock:
            self._pending -= 1
        self._events.put(event)  # depois de baixar a conta: quem le o fim ja encontra o worker livre
        self._jobs.task_done()
