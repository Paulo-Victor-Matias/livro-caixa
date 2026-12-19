"""Livro-caixa: finanças pessoais com módulo de motorista de aplicativo."""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

RAIZ = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAIZ / "src"), str(Path(__file__).resolve().parent)]

from comum import checar_senha, menu_sair  # noqa: E402
from paginas import buscar, cadastros, chat, custos, importar, lancamentos, painel, projecao, resultado  # noqa: E402

st.set_page_config(page_title="Livro-caixa", page_icon="📒", layout="centered")

PAGINAS = {
    "💬 Lançar rápido": chat.pagina,
    "🎯 Painel do motorista": painel.pagina,
    "🔮 Projeções e metas": projecao.pagina,
    "🧾 Custos e ofensores": custos.pagina,
    "🕒 Turno": lancamentos.pagina_turno,
    "⛽ Abastecimento": lancamentos.pagina_abastecimento,
    "💸 Receita ou despesa": lancamentos.pagina_lancamento,
    "🔎 Buscar e excluir": buscar.pagina,
    "📒 Resultado do mês": resultado.pagina,
    "📥 Importar": importar.pagina,
    "🚗 Veículo e ajustes": cadastros.pagina,
}

if checar_senha():
    escolha = st.sidebar.radio("Menu", list(PAGINAS), index=0)
    menu_sair()
    PAGINAS[escolha]()
