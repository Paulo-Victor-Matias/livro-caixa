"""Peças do custo por km usadas em várias telas: faixas de aceite, composição e uso do carro."""
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st
from comum import brl, consultar, num, pct

TIPOS = {"Variável": "🔧 Rodou, gastou", "Fixo": "📅 Custo do tempo", "Eventual": "🧾 Eventuais",
         "Econômico": "📉 Econômico"}


def recomendacao():
    try:
        rec = consultar("select * from gold.mart_recomendacao")
    except Exception:  # views ainda não publicadas
        return None
    if rec.empty or "recusar_km" not in rec.columns or pd.isna(rec["piso_km"].iloc[0]):
        return None  # sem dados ou views de uma versão anterior (a página avisa)
    return rec.iloc[0]


def _r(v) -> str:
    return "–" if v is None or pd.isna(v) else f"R$ {float(v):.2f}".replace(".", ",")


def faixas(rec, compacto: bool = False) -> None:
    """Vale aceitar? Recusar / mínimo / boa (margem) e boa pela meta, em R$ por km do card."""
    with st.container(border=True):
        st.markdown("**Vale aceitar a corrida?** · R$ por km do card")
        c = st.columns(3)
        c[0].metric("🔴 Recusar", _r(rec.recusar_km),
                    help="Abaixo disso a corrida não paga nem o combustível e o desgaste dos km.")
        c[1].metric("🟡 Mínimo", _r(rec.piso_km),
                    help="Paga o carro inteiro: combustível, manutenção, seguro, IPVA, parcela, eventuais.")
        c[2].metric("🟢 Boa", _r(rec.boa_km), help=f"Mínimo + {brl(rec.margem_boa_km)} por km de margem.")
        if pd.notna(rec.boa_meta_km):
            st.caption(f"🎯 Pela sua meta de {brl(rec.meta_lucro_hora)}/h de lucro, rodando "
                       f"{num(rec.km_por_hora)} km/h: **{_r(rec.boa_meta_km)}/km**.")
        elif not compacto:
            st.caption("🎯 A faixa pela meta de lucro aparece quando houver turnos com odômetro.")


def explicar(rec) -> None:
    """Como as faixas são calculadas, com os números de hoje."""
    fator = float(rec.ocupacao)
    st.markdown(
        f"- **Custo de rodar 1 km do carro: {brl(rec.custo_km_total)}** · {brl(rec.custo_km_variavel)} "
        f"variável + {brl(rec.custo_km_fixo)} de custos do tempo e eventuais, divididos pelos "
        f"**{num(rec.km_mes, 0)} km/mês** que o carro roda"
        + (" (medidos nos abastecimentos)." if rec.km_dia_medido else " (estimativa: lance abastecimentos com tanque cheio).")
        + f"\n- **Fator do card: {pct(fator)}**. A cada 100 km rodados nos turnos, uns {fator * 100:.0f} aparecem "
        "nos cards (até o passageiro + viagem); o resto é volta e espera"
        + (" (medido)." if rec.ocupacao_medida else " (estimativa: anote o odômetro dos turnos e importe as corridas).")
        + "\n- **Recusar** = variável ÷ fator · **Mínimo** = custo total ÷ fator · **Boa** = mínimo + margem"
        + (f" · **Meta** = mínimo + {brl(rec.meta_lucro_hora)}/h ÷ {num(rec.km_por_hora)} km/h ÷ fator."
           if pd.notna(rec.boa_meta_km) else ".")
    )
    if pd.notna(rec.parte_apps):
        st.caption(f"Nos últimos {int(rec.janela_dias)} dias, {pct(rec.parte_apps)} dos km do carro foram nos apps; "
                   "os custos fixos entram nas corridas nessa proporção, porque cada km carrega a sua parte.")


def composicao(compacta: bool = False) -> None:
    comp = consultar("select * from gold.mart_composicao_custo_km order by tipo desc, r_por_km desc")
    if comp.empty:
        st.info("Cadastre o carro e os custos para ver a composição.")
        return
    por_tipo = comp.groupby("tipo")["r_por_km"].sum().reindex(list(TIPOS)).dropna()
    st.caption(" · ".join(f"{TIPOS[t]}: **{brl(v)}/km**" for t, v in por_tipo.items())
               + f" · **Total: {brl(comp['r_por_km'].sum())}/km**")
    if not set(comp["origem"]) & {"periodo", "economico"}:
        st.warning("Ainda não há seguro, IPVA ou parcela do carro lançados: o custo por km está baixo demais. "
                   "Lance em **Gastos → Despesa** (eles entram pelo tempo que duram).")
    if compacta:
        return
    tabela = pd.DataFrame({
        "Tipo": comp["tipo"].map(TIPOS), "Item": comp["componente"], "Detalhe": comp["detalhe"],
        "R$/km": comp["r_por_km"].map(lambda v: f"{float(v):.4f}".replace(".", ",")),
        "R$/dia": comp["por_dia"].map(lambda v: "" if pd.isna(v) else brl(v)),
    })
    st.dataframe(tabela, hide_index=True, width="stretch")


def uso_carro() -> None:
    uso = consultar("select * from gold.mart_uso_carro where km_total is not null order by mes desc limit 6")
    if uso.empty:
        st.caption("O uso do carro aparece quando houver abastecimentos com tanque cheio.")
        return
    dados = uso.melt(id_vars=["mes"], value_vars=["km_apps", "km_pessoal"], var_name="uso", value_name="km")
    dados["uso"] = dados["uso"].map({"km_apps": "Apps", "km_pessoal": "Pessoal"})
    dados["mes"] = pd.to_datetime(dados["mes"])
    grafico = alt.Chart(dados).mark_bar().encode(
        x=alt.X("yearmonth(mes):O", title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("km:Q", title="km", stack=True),
        color=alt.Color("uso:N", scale=alt.Scale(domain=["Apps", "Pessoal"], range=["#1f8a70", "#c9c6bd"]),
                        legend=alt.Legend(title=None, orient="top")),
        tooltip=[alt.Tooltip("yearmonth(mes):O", title="Mês"), "uso", alt.Tooltip("km:Q", format=",.0f")],
    ).properties(height=220)
    st.altair_chart(grafico, width="stretch")
    ult = uso.iloc[0]
    est = f" ({num(ult.km_apps_estimado, 0)} km estimados por horas)" if ult.km_apps_estimado else ""
    st.caption(f"{pd.to_datetime(ult.mes):%m/%Y}: {num(ult.km_total, 0)} km no total, {num(ult.km_apps, 0)} nos apps{est}, "
               f"{num(ult.km_pessoal, 0)} pessoais. Mês corrente fica parcial até o próximo tanque cheio.")
