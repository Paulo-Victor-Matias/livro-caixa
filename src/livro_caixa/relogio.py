"""Hora e data no fuso do usuário.

Servidores na nuvem (Streamlit Cloud, Supabase) rodam em UTC, 3 horas à frente de Brasília: um turno
encerrado às 19:51 virava 22:51, e depois das 21:00 'hoje' já era amanhã. Todo 'agora' e 'hoje' do
sistema passa por aqui. O fuso pode ser trocado com a variável FUSO_HORARIO.
"""
from __future__ import annotations

import os
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

FUSO = os.getenv("FUSO_HORARIO", "America/Sao_Paulo")


def fuso() -> ZoneInfo:
    return ZoneInfo(FUSO)


def agora() -> datetime:
    return datetime.now(fuso())


def hoje() -> date:
    return agora().date()


def hora_atual() -> time:
    """Hora do relógio de parede, sem segundos (como vai para turnos e abastecimentos)."""
    return agora().time().replace(second=0, microsecond=0, tzinfo=None)
