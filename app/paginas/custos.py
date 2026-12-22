"""Custos e ofensores: para onde vai o dinheiro, do maior gasto ao menor (Pareto)."""
from __future__ import annotations

from datetime import date, timedelta

import altair as alt
import pandas as pd
import streamlit as st
from comum import aviso_sem_marts, brl, consultar, marts_prontas, num, pct, razao

from livro_caixa import relogio
from paginas import custo_km

PERIODOS = ["Mês atual", "Últimos 30 dias", "Últimos 3 meses", "Este ano", "Tudo"]


def _inicio(periodo: str, hoje: date) -> date:
    if periodo == "Mês atual":
        return date(hoje.year, hoje.month, 1)
    if periodo == "Últimos 30 dias":
        return hoje - timedelta(days=29)
    if periodo == "Últimos 3 meses":
        m = hoje.month - 2
        return date(hoje.year + (m - 1) // 12, (m - 1) % 12 + 1, 1)
    if periodo == "Este ano":
        return date(hoje.year, 1, 1)
    return date(2000, 1, 1)


def _pareto(g: pd.DataFrame) -> None:
    dados = g.reset_index()[["categoria", "total", "acumulado"]]
    ordem = dados["categoria"].tolist()
    barras = alt.Chart(dados).mark_bar(color="#d85a30").encode(
        x=alt.X("categoria:N", sort=ordem, title=None, axis=alt.Axis(labelAngle=-40, labelLimit=140, labelOverlap=False)),
        y=alt.Y("total:Q", title="R$"),
        tooltip=["categoria", alt.Tooltip("total:Q", format=",.2f", title="R$")],
    )
    linha = alt.Chart(dados).mark_line(point=True, color="#1f2937").encode(
        x=alt.X("categoria:N", sort=ordem),
        y=alt.Y("acumulado:Q", title="% acumulado", axis=alt.Axis(format="%"), scale=alt.Scale(domain=[0, 1])),
        tooltip=["categoria", alt.Tooltip("acumulado:Q", format=".0%", title="Acumulado")],
    )
    st.altair_chart(alt.layer(barras, linha).resolve_scale(y="independent").properties(height=300),
                    width="stretch")


def pagina():
    st.title("🧾 Custos e maiores gastos")
    if not marts_prontas():
        aviso_sem_marts()
        return
    rec = custo_km.recomendacao()
    if rec is not None:
        st.subheader(f"Rodar 1 km hoje custa {brl(rec.custo_km_total)}")
        custo_km.composicao(compacta=True)
        with st.expander("Ver item por item e como é calculado"):
            custo_km.explicar(rec)
            custo_km.composicao()
        st.divider()
    st.subheader("Gastos do período")
    st.caption("Os maiores gastos primeiro. Em **competência**, o seguro e o IPVA entram um pouco por dia e a "
               "manutenção conforme o carro roda; em **caixa**, no dia em que o dinheiro saiu.")

    hoje = relogio.hoje()
    c1, c2 = st.columns(2)
    periodo = c1.selectbox("Período", PERIODOS, index=0)
    regime = c2.radio("Regime", ["Competência", "Caixa"], horizontal=True)
    centro = "Carro"
    desde = _inicio(periodo, hoje)
    tabela = "gold.fct_competencia_diaria" if regime == "Competência" else "gold.fct_caixa"
    filtro_centro = " and centro_custo = :centro"

    mov = consultar(f"select categoria, grupo, valor, dia from {tabela} "
                    f"where dia between :desde and :hoje{filtro_centro}", desde=desde, hoje=hoje, centro=centro)
    tem_econ = (mov["grupo"] == "Custos econômicos").any()
    if regime == "Competência" and tem_econ and not st.toggle("Incluir depreciação e custo de oportunidade", value=True):
        mov = mov[mov["grupo"] != "Custos econômicos"]
    gastos = mov[mov["valor"] < 0].assign(total=lambda d: -d["valor"].astype(float))
    if gastos.empty:
        st.info("Sem gastos nesse período.")
        return

    receitas = float(mov.loc[mov["valor"] > 0, "valor"].sum())
    total = gastos["total"].sum()
    dias = max((hoje - max(desde, gastos["dia"].min())).days + 1, 1)
    km = consultar("select coalesce(sum(km_dia), 0) as km from silver.int_km_combustivel_diario "
                   "where dia between :desde and :hoje", desde=desde, hoje=hoje)["km"].iloc[0]

    g = (gastos.groupby(["categoria", "grupo"])["total"].sum().reset_index()
         .sort_values("total", ascending=False).set_index("categoria"))
    g["fatia"] = g["total"] / total
    g["acumulado"] = g["fatia"].cumsum()
    g["por_dia"] = g["total"] / dias
    g["por_km"] = g["total"] / float(km) if km else None

    k = st.columns(3)
    k[0].metric("Total de custos", brl(total))
    k[1].metric("Por dia", brl(total / dias))
    k[2].metric("Gasto ÷ km do período", brl(razao(total, km)),
                help="O que saiu no período dividido pelos km medidos nos abastecimentos do período. No começo do mês "
                     "e com tanque ainda não fechado fica alto; o custo por km de referência é o do topo da tela.")
    k = st.columns(3)
    k[0].metric("Maior ofensor", g.index[0], f"{pct(g['fatia'].iloc[0])} do total", delta_color="off", delta_arrow="off")
    oitenta = int((g["acumulado"] < 0.8).sum()) + 1
    k[1].metric("Itens que somam 80%", f"{min(oitenta, len(g))} de {len(g)}")
    k[2].metric("Custos ÷ o que entrou", pct(razao(total, receitas)) if receitas else "–",
                help="Quanto das receitas do período foi consumido pelos custos.")

    _pareto(g)
    mostrar = pd.DataFrame({
        "Categoria": g.index, "Grupo": g["grupo"], "Total": g["total"].map(brl), "% do total": g["fatia"].map(pct),
        "% acumulado": g["acumulado"].map(pct), "Por dia": g["por_dia"].map(brl),
        "Por km": g["por_km"].map(lambda v: "–" if v is None or pd.isna(v) else f"R$ {v:.3f}".replace(".", ",")),
    })
    st.dataframe(mostrar, hide_index=True, width="stretch")
    st.caption(f"{num(km, 0)} km rodados no período (pelos abastecimentos). Ataque primeiro os itens do topo: "
               "são eles que mais mexem no custo por km.")

    st.subheader("O que mais mudou")
    inicio_mes = date(hoje.year, hoje.month, 1)
    mes_ant = date(inicio_mes.year - (inicio_mes.month == 1), (inicio_mes.month - 2) % 12 + 1, 1)
    comp = consultar(f"""select categoria, date_trunc('month', dia)::date as mes, -sum(valor) as total
                         from {tabela} where valor < 0 and dia between :ini and :hoje{filtro_centro}
                         group by 1, 2""", ini=mes_ant, hoje=hoje, centro=centro)
    if comp.empty or comp["mes"].nunique() < 2:
        st.caption("Precisa de dois meses de dados para comparar.")
    else:
        dias_mes = hoje.day
        p = comp.pivot_table(index="categoria", columns="mes", values="total", aggfunc="sum").fillna(0)
        p.columns = ["anterior", "atual"] if p.columns[0] == mes_ant else ["atual", "anterior"]
        dias_ant = (inicio_mes - mes_ant).days
        p["ritmo_atual"] = p["atual"] / dias_mes * dias_ant   # mês atual projetado no mesmo nº de dias
        p["variacao"] = p["ritmo_atual"] - p["anterior"]
        p = p.sort_values("variacao", ascending=False)
        st.dataframe(pd.DataFrame({
            "Categoria": p.index, f"{mes_ant:%m/%Y}": p["anterior"].map(brl),
            f"{inicio_mes:%m/%Y} (até hoje)": p["atual"].map(brl),
            "No ritmo atual": p["ritmo_atual"].map(brl),
            "Diferença": p["variacao"].map(lambda v: ("+" if v > 0 else "") + brl(v)),
        }), hide_index=True, width="stretch")
        st.caption("'No ritmo atual' estica o mês corrente para o mesmo número de dias do anterior, "
                   "para comparar de forma justa.")

    st.subheader("Maiores lançamentos do período")
    filtro_l = " and centro_custo = :centro"
    top = consultar(f"""select 'L' || lancamento_id as ref, data, categoria, descricao, valor, status
                        from silver.stg_lancamentos
                        where tipo = 'despesa' and data between :desde and :hoje{filtro_l}
                        order by valor desc limit 10""", desde=desde, hoje=hoje, centro=centro)
    if top.empty:
        st.caption("Nenhum lançamento de despesa no período.")
    else:
        top["data"] = top["data"].map(lambda d: d.strftime("%d/%m/%Y"))
        top["valor"] = top["valor"].map(brl)
        top.columns = ["Nº", "Data", "Categoria", "Descrição", "Valor", "Status"]
        st.dataframe(top, hide_index=True, width="stretch")
        st.caption("Algum errado? Corrija ou exclua em **Buscar, corrigir e excluir** pelo número.")
