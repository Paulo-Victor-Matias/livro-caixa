"""Resultado do mês (DRE) nos regimes de caixa e competência."""
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st
from comum import aviso_sem_marts, brl, consultar, marts_prontas

from livro_caixa import relogio

ORDEM_GRUPOS = ["Receitas", "Combustível", "Manutenção e pneus", "Seguro e documentos", "Financiamento",
                "Outros do carro", "Custos econômicos", "Moradia", "Alimentação", "Educação", "Saúde", "Lazer"]


def pagina():
    st.title("📒 Resultado do mês")
    if not marts_prontas():
        aviso_sem_marts()
        return
    st.caption("**Caixa**: quando o dinheiro saiu ou entrou. **Competência**: quando o custo foi de fato consumido "
               "(o IPVA vira um pouco por dia, os pneus um pouco por km). Para saber se rodar compensa, olhe a competência.")

    df = consultar("select * from gold.mart_resultado_mensal")
    if df.empty:
        st.info("Ainda não há lançamentos.")
        return
    df["mes"] = pd.to_datetime(df["mes"]).dt.date
    meses = sorted({m for m in df["mes"] if m <= relogio.hoje()}, reverse=True)
    c1, c2, c3 = st.columns(3)
    mes = c1.selectbox("Mês", meses, format_func=lambda m: m.strftime("%m/%Y"))
    regime = c2.radio("Regime", ["Competência", "Caixa"], horizontal=True)
    centro = c3.selectbox("Centro de custo", ["Carro", "Casa", "Pessoal", "Todos"])

    sel = df[(df["mes"] == mes) & (df["regime"] == regime)]
    if centro != "Todos":
        sel = sel[sel["centro_custo"] == centro]
    if regime == "Competência" and centro in ("Carro", "Todos"):
        incluir_econ = st.toggle("Incluir custos econômicos (depreciação e custo de oportunidade)", value=True)
        if not incluir_econ:
            sel = sel[sel["grupo"] != "Custos econômicos"]

    receitas = sel.loc[sel["valor"] > 0, "valor"].sum()
    despesas = -sel.loc[sel["valor"] < 0, "valor"].sum()
    k = st.columns(3)
    k[0].metric("Receitas", brl(receitas))
    k[1].metric("Despesas", brl(despesas))
    k[2].metric("Resultado", brl(receitas - despesas))

    grupos = sel.groupby("grupo", as_index=False)["valor"].sum()
    grupos["ordem"] = grupos["grupo"].map({g: i for i, g in enumerate(ORDEM_GRUPOS)}).fillna(99)
    grupos = grupos.sort_values(["ordem", "valor"])
    st.dataframe(grupos.assign(valor=grupos["valor"].map(brl))[["grupo", "valor"]]
                 .rename(columns={"grupo": "Grupo", "valor": "Valor"}), hide_index=True, width="stretch")
    with st.expander("Detalhe por categoria"):
        cat = sel.groupby(["grupo", "categoria"], as_index=False)["valor"].sum().sort_values("valor")
        st.dataframe(cat.assign(valor=cat["valor"].map(brl)), hide_index=True, width="stretch")

    st.subheader("Caixa x competência por mês")
    comp = df[df["mes"] <= relogio.hoje()]
    if centro != "Todos":
        comp = comp[comp["centro_custo"] == centro]
    serie = comp.groupby(["mes", "regime"], as_index=False)["valor"].sum()
    serie["mes"] = pd.to_datetime(serie["mes"])
    grafico = alt.Chart(serie).mark_bar().encode(
        x=alt.X("yearmonth(mes):O", title=None), xOffset="regime:N",
        y=alt.Y("valor:Q", title="Resultado (R$)"),
        color=alt.Color("regime:N", scale=alt.Scale(range=["#1f8a70", "#7f77dd"]), title=None),
        tooltip=["regime", alt.Tooltip("valor:Q", format=",.2f")],
    ).properties(height=260)
    st.altair_chart(grafico, use_container_width=True)
