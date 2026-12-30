# -*- coding: utf-8 -*-
"""Desfazer e refazer do editor de capas (sem Qt)."""
import time
from dataclasses import fields

MERGE_SECONDS = 1.0  # arrastar um controle deslizante e um passo so
STEP_LIMIT = 100


class History:
    """Pilha de CoverSettings. push() guarda cada mudanca; undo() e redo() devolvem o estado, ou None."""

    def __init__(self, first):
        self._states = [first]
        self._at = 0
        self._last = (frozenset(), float("-inf"))  # campos da ultima mudanca e quando

    @property
    def can_undo(self):
        return self._at > 0

    @property
    def can_redo(self):
        return self._at < len(self._states) - 1

    def push(self, state, now=None):
        """Mudancas seguidas nos mesmos campos, em menos de MERGE_SECONDS, viram um passo so."""
        now = time.monotonic() if now is None else now
        current = self._states[self._at]
        changed = frozenset(item.name for item in fields(state)
                            if getattr(state, item.name) != getattr(current, item.name))
        if not changed:
            return
        del self._states[self._at + 1:]
        last_changed, last_time = self._last
        if changed == last_changed and now - last_time < MERGE_SECONDS:
            self._states[self._at] = state
        else:
            self._states.append(state)
            del self._states[:-STEP_LIMIT]
            self._at = len(self._states) - 1
        self._last = (changed, now)

    def undo(self):
        return self._move(-1) if self.can_undo else None

    def redo(self):
        return self._move(1) if self.can_redo else None

    def _move(self, step):
        self._at += step
        self._last = (frozenset(), float("-inf"))  # a proxima mudanca e sempre um passo novo
        return self._states[self._at]
