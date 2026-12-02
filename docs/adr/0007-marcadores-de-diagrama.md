# 0007. Marcadores de diagrama e a sintaxe `[%diag]`

**Status:** em aberto (decisão 3 da [spec](../engenharia/02-spec.md#9-decisões-em-aberto-precisam-de-aprovação)).

## Contexto

Hoje o autor pede um diagrama no meio da partida com `#diagram`, `[%diagram]` ou `[#]` no comentário do lance. Os três são aceitos e removidos do texto. O roadmap propôs `[%diag]` e `[%diag flip]`, no formato dos comandos que outros programas já gravam (`[%clk]`, `[%eval]`), para padronizar e permitir inverter o tabuleiro.

## O que já foi decidido

Em F6 o usuário escolheu "só legenda": o tabuleiro é sempre visto do lado das brancas, e a legenda diz quem joga. Isso tira a principal razão de `[%diag flip]`.

## O que falta decidir

Se os PGNs do usuário já usam alguma convenção para diagramas, ou se `[%diag]` deve entrar como mais um sinônimo. Enquanto isso, os três marcadores atuais continuam valendo, e `[%diag]` **aparece como texto** no comentário, sem diagrama: não é marcador nem está na lista de comandos de programa (`clk`, `emt`, `eval`, `csl`, `cal`, `mdl`). Conferido em 2026-12-01. Se o usuário tiver PGNs com `[%diag]`, esse é o primeiro ponto a resolver.
