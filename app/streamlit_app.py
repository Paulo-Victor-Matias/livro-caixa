"""Livro-caixa do motorista: controle de turnos, custos e ganhos na Uber e na 99."""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "src"), str(Path(__file__).resolve().parent)]

from comum import abas, aviso_sem_marts, checar_senha, estilo, falta_view  # noqa: E402
from paginas import inicio, lancamentos, secoes  # noqa: E402

st.set_page_config(page_title="Livro-caixa do motorista", page_icon="🚗", layout="centered",
                   initial_sidebar_state="collapsed")
estilo()

SECOES = {
    "hoje": ("🏠 Hoje", inicio.pagina),
    "turno": ("🕒 Turno", lancamentos.pagina_turno),
    "gastos": ("⛽ Gastos", secoes.gastos),
    "painel": ("📊 Painel", secoes.analises),
    "mais": ("☰ Mais", secoes.mais),
}

if checar_senha():
    aba = abas("aba", {chave: rotulo for chave, (rotulo, _) in SECOES.items()})
    try:
        SECOES[aba][1]()
    except Exception as erro:  # views do dbt sendo recriadas: aviso em vez de tela de erro
        if not falta_view(erro):
            raise
        aviso_sem_marts()
