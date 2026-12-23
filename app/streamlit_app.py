"""Livro-caixa do motorista: controle de turnos, custos e ganhos na Uber e na 99."""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "src"), str(Path(__file__).resolve().parent)]

from atualizacao import recarregar_codigo, tela_com_protecao  # noqa: E402

# antes de tudo: se o código de src/livro_caixa mudou (git push), recarrega e renova a conexão
if recarregar_codigo():
    st.cache_resource.clear()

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

st.session_state.pop("_navegar", None)  # rodada completa: a troca de aba já vai aparecer

if checar_senha():
    aba = abas("aba", {chave: rotulo for chave, (rotulo, _) in SECOES.items()})
    tela_com_protecao(SECOES[aba][1], aviso_sem_marts, falta_view)
