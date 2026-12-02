# -*- coding: utf-8 -*-
"""Anuncios ao leitor de tela (Interface Grafica, UI-RF-15, WCAG 4.1.3).

Mudar o texto de um QLabel ou da barra de status nao e lido pelo NVDA nem
pelo Narrador se o foco estiver em outro lugar. O QAccessibleAnnouncementEvent
(Qt 6.8+) pede ao leitor de tela que leia a mensagem: educado (espera o que
esta sendo lido) ou assertivo (interrompe; so para erro).
"""
from PySide6.QtGui import QAccessible, QAccessibleAnnouncementEvent


def announce(widget, text, assertive=False):
    # Sem leitor de tela ativo nao ha a quem anunciar; criar a interface acessivel a toa
    # deixava um cache que derrubava o processo no encerramento (testes offscreen).
    if not text or not QAccessible.isActive():
        return
    event = QAccessibleAnnouncementEvent(widget, text)
    politeness = QAccessible.AnnouncementPoliteness
    event.setPoliteness(politeness.Assertive if assertive else politeness.Polite)
    QAccessible.updateAccessibility(event)
