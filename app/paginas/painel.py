"""Painel do motorista: o que buscar, custo por km item a item e desempenho."""
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st
from comum import APPS, aviso_sem_marts, brl, consultar, marts_prontas, meses_do_periodo, num, pct, razao

PERIODOS = ["Mês atual", "Últimos 3 meses", "Este ano", "Tudo"]


def _somar_turnos(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby("grupo")[["turnos", "horas", "ganho_total", "turnos_com_km", "horas_com_km",
                             "ganho_com_km", "km", "lucro"]].sum()
    g["ganho_hora"] = g["ganho_total"] / g["horas"]
    g["lucro_hora"] = g["lucro"] / g["horas_com_km"].where(g["horas_com_km"] > 0)
    g["r_por_km"] = g["ganho_com_km"] / g["km"].where(g["km"] > 0)
    return g


def _somar_corridas(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby("grupo")[["corridas", "ganho", "ganho_com_km", "km", "ganho_com_minutos", "minutos",
                             "ganho_com_valor_passageiro", "valor_passageiro", "lucro_estimado"]].sum()
    g["ganho_medio"] = g["ganho"] / g["corridas"]
    g["r_por_km"] = g["ganho_com_km"] / g["km"].where(g["km"] > 0)
    g["r_por_hora_em_viagem"] = g["ganho_com_minutos"] / g["minutos"].where(g["minutos"] > 0) * 60
    g["fatia_app"] = 1 - g["ganho_com_valor_passageiro"] / g["valor_passageiro"].where(g["valor_passageiro"] > 0)
    return g


def _tabela(g: pd.DataFrame, colunas: dict[str, tuple[str, callable]]) -> pd.DataFrame:
    out = pd.DataFrame(index=g.index)
    for col, (rotulo, fmt) in colunas.items():
        out[rotulo] = g[col].map(fmt)
    return out


def _barras(g: pd.DataFrame, coluna: str, rotulo: str, ordem: list[str] | None = None):
    dados = g[[coluna]].reset_index().rename(columns={coluna: rotulo})
    grafico = alt.Chart(dados).mark_bar(color="#1f8a70").encode(
        x=alt.X("grupo:N", sort=ordem or "-y", title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y(f"{rotulo}:Q", title=rotulo),
        tooltip=["grupo", alt.Tooltip(f"{rotulo}:Q", format=".2f")],
    ).properties(height=240)
    st.altair_chart(grafico, use_container_width=True)


def _cascata(c: pd.DataFrame):
    """Do que o passageiro pagou até o lucro estimado (corridas com valor pago e km)."""
    passageiro, ganho, custo = (c[col].sum() for col in ("cascata_passageiro", "cascata_ganho", "cascata_custo"))
    if not passageiro:
        st.info("A cascata precisa do valor pago pelo passageiro e dos km (CSV de corridas).")
        return
    lucro = ganho - custo
    passos = [("Passageiro pagou", passageiro), ("Parte do app", -(passageiro - ganho)),
              ("Custo de rodar", -custo), ("Lucro estimado", lucro)]
    linhas, acumulado = [], 0.0
    for i, (nome, valor) in enumerate(passos):
        total = i in (0, len(passos) - 1)
        inicio, fim = (0.0, valor) if total else (acumulado, acumulado + valor)
        acumulado = fim
        linhas.append({"etapa": nome, "inicio": inicio, "fim": fim, "valor": valor, "ordem": i,
                       "tipo": "total" if total else "desconto"})
    grafico = alt.Chart(pd.DataFrame(linhas)).mark_bar().encode(
        x=alt.X("etapa:N", sort=alt.SortField("ordem"), title=None),
        y=alt.Y("inicio:Q", title="R$"), y2="fim:Q",
        color=alt.Color("tipo:N", scale=alt.Scale(domain=["total", "desconto"], range=["#1f8a70", "#d85a30"]),
                        legend=None),
        tooltip=["etapa", alt.Tooltip("valor:Q", format=",.2f")],
    ).properties(height=260)
    st.altair_chart(grafico, use_container_width=True)
    st.caption(f"De cada R$ 100 pagos pelo passageiro: o app fica com {brl(100 * (passageiro - ganho) / passageiro)}, "
               f"rodar custa {brl(100 * custo / passageiro)} e sobram {brl(100 * lucro / passageiro)} "
               "(antes dos custos fixos).")


def pagina():
    st.title("🎯 Painel do motorista")
    if not marts_prontas():
        aviso_sem_marts()
        return

    rec = consultar("select * from gold.mart_recomendacao").iloc[0]
    st.subheader("O que buscar agora")
    c1, c2, c3 = st.columns(3)
    c1.metric("Recuse abaixo de", f"{brl(rec.equilibrio_km)}/km", help="Ponto de equilíbrio: custo por km ÷ ocupação")
    c2.metric("Aceite a partir de", f"{brl(rec.piso_km)}/km")
    c3.metric("Corrida boa", f"{brl(rec.boa_km)}/km")
    linhas = [
        f"- Rodar 1 km custa **{brl(rec.custo_km_total)}** com tudo incluído "
        f"({brl(rec.custo_km_variavel)} só de combustível e desgaste).",
        f"- **{pct(rec.ocupacao)}** dos km são com passageiro"
        + (" (medido)." if rec.ocupacao_medida else " (estimativa: importe corridas com km para medir)."),
    ]
    if pd.notna(rec.meta_ganho_hora):
        linhas.append(f"- Para lucrar **{brl(rec.meta_lucro_hora)}/h**, busque **{brl(rec.meta_ganho_hora)}/h** brutos "
                      f"(hoje: {brl(rec.ganho_hora)}/h brutos, {brl(rec.lucro_hora)}/h de lucro).")
    if rec.melhor_faixa:
        base = "lucro/h" if rec.ranking_por_lucro else "ganho/h, até anotar os odômetros"
        linhas.append(f"- Melhor horário: **{rec.melhor_faixa}** · melhor dia: **{rec.melhor_dia}** ({base}).")
    if rec.melhor_categoria:
        linhas.append(f"- Categoria que mais paga por hora em viagem: **{rec.melhor_categoria}**.")
    st.markdown("\n".join(linhas))
    st.caption(f"Médias dos últimos {int(rec.janela_dias)} dias.")

    comp = consultar("select * from gold.mart_composicao_custo_km order by tipo desc, r_por_km desc")
    if len(comp) <= 1:
        st.warning("O custo por km está considerando só o combustível. Lance seguro, IPVA, manutenção e pneus em "
                   "**Gastos → Despesa** e informe o valor do carro em **Mais → Ajustes** para ver o custo real.")
    with st.expander("De onde vem o custo por km (item por item)", expanded=False):
        if comp.empty:
            st.info("Cadastre o veículo e os custos para ver a composição.")
        else:
            st.dataframe(comp.assign(r_por_km=comp["r_por_km"].map(lambda v: f"R$ {v:.4f}".replace(".", ",")))
                         .rename(columns={"tipo": "Tipo", "componente": "Componente", "detalhe": "Detalhe",
                                          "r_por_km": "R$ por km"}), hide_index=True, width="stretch")
            por_tipo = comp.groupby("tipo")["r_por_km"].sum()
            st.caption(" · ".join(f"{t}: {brl(v)}/km" for t, v in por_tipo.items()))

    st.divider()
    c1, c2 = st.columns(2)
    periodo = c1.selectbox("Período", PERIODOS, index=1)
    apps = c2.multiselect("Apps", APPS, default=APPS)
    desde = meses_do_periodo(periodo)
    filtro = "where app = any(:apps)" + (" and mes >= :desde" if desde else "")
    turnos = consultar(f"select * from gold.mart_desempenho_turnos {filtro}", apps=apps, desde=desde)
    corridas = consultar(f"select * from gold.mart_desempenho_corridas {filtro}", apps=apps, desde=desde)

    tot = turnos[turnos["dimensao"] == "App"]
    k = st.columns(3)
    k[0].metric("Ganho total", brl(tot["ganho_total"].sum()))
    k[1].metric("Horas", num(tot["horas"].sum()))
    k[2].metric("Km (com odômetro)", num(tot["km"].sum(), 0))
    tem_km = bool(tot["turnos_com_km"].sum())
    combustivel, desgaste, fixos = (tot[c].sum() for c in ("custo_combustivel", "custo_desgaste", "custo_fixo"))
    custos = combustivel + desgaste + fixos
    k = st.columns(3)
    k[0].metric("Lucro", brl(tot["lucro"].sum()) if tem_km else "–")
    k[1].metric("Lucro por hora", brl(razao(tot["lucro"].sum(), tot["horas_com_km"].sum())))
    k[2].metric("Ganho por hora", brl(razao(tot["ganho_total"].sum(), tot["horas"].sum())))
    k = st.columns(3)
    k[0].metric("Custos", brl(custos) if tem_km else "–",
                help="Combustível + desgaste (manutenção e pneus por km) + parte do app nos custos fixos, "
                     "nos turnos com odômetro.")
    k[1].metric("Custo por hora", brl(razao(custos, tot["horas_com_km"].sum())))
    k[2].metric("Custo por km", brl(razao(custos, tot["km"].sum())))
    if tem_km:
        st.caption(f"Custos: combustível {brl(combustivel)} · desgaste {brl(desgaste)} · fixos {brl(fixos)} "
                   f"· ficam com você {pct(razao(tot['lucro'].sum(), tot['ganho_com_km'].sum()))} do que entrou. "
                   "Detalhes na aba **Custos**.")

    abas = st.tabs(["Horário", "Dia", "Categoria", "Distância", "Cascata", "Conferência"])
    formato_turnos = {"turnos": ("Turnos", lambda v: f"{int(v)}"), "horas": ("Horas", num),
                      "ganho_hora": ("Ganho/h", brl), "lucro_hora": ("Lucro/h", brl), "r_por_km": ("R$/km", brl)}
    formato_corridas = {"corridas": ("Corridas", lambda v: f"{int(v)}"), "ganho_medio": ("Ganho médio", brl),
                        "r_por_km": ("R$/km", brl), "r_por_hora_em_viagem": ("R$/h em viagem", brl),
                        "fatia_app": ("Fatia do app", pct)}
    usa_lucro = bool(tot["turnos_com_km"].sum())
    coluna, rotulo = ("lucro_hora", "Lucro por hora") if usa_lucro else ("ganho_hora", "Ganho por hora")

    with abas[0]:
        g = turnos[turnos["dimensao"] == "Faixa horária"]
        if not g.empty:
            g = _somar_turnos(g)
            _barras(g, coluna, rotulo, ["Madrugada", "Manhã", "Tarde", "Noite"])
            st.dataframe(_tabela(g, formato_turnos), width="stretch")
        h = corridas[corridas["dimensao"] == "Hora do pedido"]
        if not h.empty:
            st.caption("R$ por hora em viagem, pela hora do pedido")
            _barras(_somar_corridas(h).sort_index(), "r_por_hora_em_viagem", "R$/h em viagem", sorted(h["grupo"].unique()))
    with abas[1]:
        g = turnos[turnos["dimensao"] == "Dia da semana"]
        if not g.empty:
            g = _somar_turnos(g)
            _barras(g, coluna, rotulo, ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"])
            st.dataframe(_tabela(g, formato_turnos), width="stretch")
    with abas[2]:
        g = corridas[corridas["dimensao"] == "Categoria"]
        if g.empty:
            st.info("Importe o PDF semanal ou o CSV de corridas.")
        else:
            g = _somar_corridas(g)
            _barras(g, "r_por_hora_em_viagem" if g["minutos"].sum() else "ganho_medio", "R$/h em viagem"
                    if g["minutos"].sum() else "Ganho médio")
            st.dataframe(_tabela(g, formato_corridas), width="stretch")
    with abas[3]:
        g = corridas[corridas["dimensao"] == "Distância"]
        if g.empty:
            st.info("Precisa de corridas com km (CSV de corridas).")
        else:
            g = _somar_corridas(g)
            _barras(g, "r_por_km", "R$ por km", ["Até 4 km", "4 a 6 km", "6 a 8 km", "8 km ou mais"])
            st.dataframe(_tabela(g, formato_corridas), width="stretch")
    with abas[4]:
        _cascata(corridas[corridas["dimensao"] == "Categoria"])
    with abas[5]:
        conf = consultar("select * from gold.mart_conferencia where app = any(:apps)"
                         + (" and data >= :desde" if desde else "") + " order by data desc", apps=apps, desde=desde)
        st.caption("Ganhos lançados nos turnos x relatórios importados. Diferença diferente de zero: confira o dia.")
        st.dataframe(conf, hide_index=True, width="stretch")
