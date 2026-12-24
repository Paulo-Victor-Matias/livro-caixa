"""Seções com sub-abas: Gastos, Painel e Mais."""
from __future__ import annotations

import streamlit as st
from comum import abas, sair

from paginas import (
    apps,
    buscar,
    cadastros,
    custos,
    importar,
    lancamentos,
    manutencao,
    painel,
    projecao,
    relatorio,
)


def gastos():
    sub = abas("sub_gastos", {"abastecer": "⛽ Abastecer", "despesa": "💸 Despesa", "manutencao": "🔧 Manut.",
                              "ganho": "💰 Ganho"})
    if sub == "abastecer":
        lancamentos.pagina_abastecimento()
    elif sub == "despesa":
        lancamentos.pagina_gasto("despesa")
    elif sub == "manutencao":
        manutencao.pagina()
    else:
        lancamentos.pagina_gasto("receita")


def analises():
    sub = abas("sub_painel", {"desempenho": "🎯 Geral", "apps": "📱 Apps", "custos": "🧾 Custos",
                              "metas": "🔮 Metas", "mes": "📒 Resumo"})
    {"desempenho": painel.pagina, "apps": apps.pagina, "custos": custos.pagina, "metas": projecao.pagina,
     "mes": relatorio.pagina}[sub]()


def mais():
    sub = abas("sub_mais", {"corrigir": "✏️ Corrigir", "importar": "📥 Importar", "ajustes": "🚗 Ajustes"})
    {"corrigir": buscar.pagina, "importar": importar.pagina, "ajustes": cadastros.pagina}[sub]()
    st.divider()
    sair()
