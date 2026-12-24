"""Relatório da semana e do mês, no estilo do e-mail semanal da Uber, mas com o que sobrou de verdade:
o ganho menos o que o carro custou para rodar os km dos turnos (combustível, desgaste e fixos)."""
from __future__ import annotations

from datetime import date, timedelta
from html import escape

import altair as alt
import pandas as pd
import streamlit as st
from comum import aviso_sem_marts, brl, consultar, ir, marts_prontas, num, pct, razao

from livro_caixa import relogio
from paginas import resultado

MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
DIAS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
COR_LUCRO, COR_PREJUIZO = "#1f8a70", "#d85a30"


def _nb(v) -> str:
    """Valor em reais sem quebrar a linha entre o R$ e o número."""
    return brl(v).replace(" ", "\u00a0")


def _rotulo(inicio: date, semana: bool) -> str:
    if not semana:
        return f"{MESES[inicio.month - 1].capitalize()} de {inicio.year}"
    fim = inicio + timedelta(days=6)
    if inicio.month == fim.month:
        return f"{inicio.day} a {fim.day}/{MESES[fim.month - 1]}"
    return f"{inicio.day}/{MESES[inicio.month - 1]} a {fim.day}/{MESES[fim.month - 1]}"


def _anterior(inicio: date, semana: bool) -> date:
    if semana:
        return inicio - timedelta(days=7)
    return (inicio.replace(day=1) - timedelta(days=1)).replace(day=1)


def _totais(d: pd.DataFrame) -> dict:
    s = d.sum(numeric_only=True)
    return {
        **s.to_dict(),
        "por_hora": razao(s["lucro"], s["horas"]),
        "por_km": razao(s["ganho_total"], s["km_turnos"]),
        "combustivel_km": razao(s["custo_combustivel"], s["km_turnos"]),
        "taxa_uber": (1 - razao(s["uber_ganho_com_tarifa"], s["uber_tarifa"])) if s["uber_tarifa"] else None,
        "aproveitamento": razao(s["km_passageiro"], s["km_turnos"]),
    }


def _delta(atual, antes, fmt) -> str | None:
    if atual is None or antes is None or pd.isna(atual) or pd.isna(antes):
        return None
    dif = float(atual) - float(antes)
    if abs(dif) < 0.005:
        return None
    return ("+" if dif > 0 else "-") + fmt(abs(dif))


def _linhas(titulo: str, linhas: list[tuple[str, float, bool]], total: tuple[str, float] | None = None) -> None:
    """Bloco 'rótulo ........ valor', como no e-mail da Uber. (rótulo, valor, é custo)."""
    def linha(rotulo, valor, custo=False, forte=False):
        cor = f"color:{COR_PREJUIZO};" if custo and valor else ""
        peso = "font-weight:600;" if forte else ""
        sinal = "− " if custo and valor else ""
        return (f"<div style='display:flex;justify-content:space-between;gap:12px;padding:6px 0;"
                f"border-bottom:1px solid rgba(128,128,128,.18);{peso}'>"
                f"<span>{escape(rotulo)}</span><span style='white-space:nowrap;{cor}'>{sinal}{brl(valor)}</span></div>")
    html = "".join(linha(r, v, c) for r, v, c in linhas)
    if total:
        html += linha(total[0], total[1], forte=True)
    st.markdown(f"**{titulo}**")
    st.markdown(f"<div style='font-size:.95rem'>{html}</div>", unsafe_allow_html=True)


def _destaque(lucro: float, delta: str | None, nome: str, parcial: bool) -> None:
    cor = COR_LUCRO if lucro >= 0 else COR_PREJUIZO
    comp = ""
    if delta:
        seta = "▲" if delta.startswith("+") else "▼"
        comp = (f"<div style='font-size:.9rem;opacity:.75'>{seta} {escape(delta.lstrip('+-'))} "
                f"em relação {'à' if nome == 'semana' else 'ao'} {nome} anterior"
                f"{' até o mesmo dia' if parcial else ''}</div>")
    st.markdown(
        f"<div style='padding:4px 0 2px'><div style='font-size:.95rem;opacity:.75'>Sobrou de verdade</div>"
        f"<div style='font-size:2.6rem;font-weight:700;line-height:1.15;color:{cor}'>{brl(lucro)}</div>{comp}</div>",
        unsafe_allow_html=True)


def _grafico(d: pd.DataFrame, inicio: date, semana: bool) -> None:
    if semana:
        dias = pd.DataFrame({"data": [inicio + timedelta(days=i) for i in range(7)]})
        g = dias.merge(d, on="data", how="left").fillna({"lucro": 0, "ganho_total": 0, "custo_combustivel": 0})
        g["Quando"] = [f"{DIAS[i]} {x.day}" for i, x in enumerate(g["data"])]
        titulo = "Sobrou por dia"
    else:
        g = d.groupby("semana", as_index=False)[["lucro", "ganho_total", "custo_combustivel"]].sum()
        g["Quando"] = [f"{x.day}/{x.month:02d}" for x in g["semana"]]
        titulo = "Sobrou por semana (início)"
    if g["ganho_total"].abs().sum() == 0:
        return
    g["Sobrou"] = g["lucro"]
    g["Ganhou"] = g["ganho_total"]
    g["Combustível"] = g["custo_combustivel"]
    ordem = g["Quando"].tolist()
    grafico = alt.Chart(g).mark_bar(cornerRadiusEnd=4, size=26).encode(
        x=alt.X("Quando:N", sort=ordem, title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Sobrou:Q", title="R$", axis=alt.Axis(gridOpacity=0.3)),
        color=alt.condition("datum.Sobrou >= 0", alt.value(COR_LUCRO), alt.value(COR_PREJUIZO)),
        tooltip=["Quando", alt.Tooltip("Ganhou:Q", format=",.2f"), alt.Tooltip("Combustível:Q", format=",.2f"),
                 alt.Tooltip("Sobrou:Q", format=",.2f")],
    ).properties(height=200)
    st.markdown(f"**{titulo}**")
    st.altair_chart(grafico, width="stretch")


def _relatorio(df: pd.DataFrame, semana: bool) -> None:
    col = "semana" if semana else "mes"
    hoje = relogio.hoje()
    atual = hoje - timedelta(days=hoje.weekday()) if semana else hoje.replace(day=1)
    periodos = sorted(set(df[col]) | {atual}, reverse=True)
    chave = f"rel_{col}"
    if st.session_state.get(chave) not in periodos:
        st.session_state[chave] = periodos[0]
    i = periodos.index(st.session_state[chave])

    c1, c2, c3 = st.columns([1, 3, 1], vertical_alignment="center")
    if c1.button("‹", key=f"{chave}_ant", disabled=i == len(periodos) - 1, width="stretch",
                 help="Período anterior"):
        st.session_state[chave] = periodos[i + 1]
        st.rerun()
    if c3.button("›", key=f"{chave}_prox", disabled=i == 0, width="stretch", help="Próximo período"):
        st.session_state[chave] = periodos[i - 1]
        st.rerun()
    inicio = st.session_state[chave]
    c2.markdown(f"<div style='text-align:center;font-weight:600'>{_rotulo(inicio, semana)}</div>",
                unsafe_allow_html=True)

    d = df[df[col] == inicio]
    anterior = _anterior(inicio, semana)
    antes_df = df[df[col] == anterior]
    parcial = inicio == atual
    if parcial:  # período em andamento: compara com o anterior até o mesmo dia
        antes_df = antes_df[antes_df["data"] <= anterior + (hoje - inicio)]
    antes = _totais(antes_df)
    if d.empty or d["ganho_total"].sum() == 0 and d["turnos"].sum() == 0:
        st.info("Nenhum turno ou ganho lançado nesse período.")
        return
    t = _totais(d)
    nome = "semana" if semana else "mês"

    _destaque(t["lucro"], _delta(t["lucro"], antes["lucro"], brl), nome, parcial)
    st.caption(f"Você ganhou **{_nb(t['ganho_total'])}** · depois do combustível "
               f"**{_nb(t['lucro_apos_combustivel'])}** · ganhos menos combustível, desgaste e fixos dos km rodados")

    ganhos = [("Corridas Uber", t["ganhos_uber"], False), ("Corridas 99", t["ganhos_99"], False)]
    if t["ganhos_sem_separacao"]:
        ganhos.append(("Corridas Uber + 99 (sem separação)", t["ganhos_sem_separacao"], False))
    ganhos += [("Promoções e recompensas", t["promocoes"], False), ("Gorjetas e extras", t["ganhos_extras"], False)]
    _linhas("Ganhos", ganhos, ("Total", t["ganho_total"]))
    if t["ganhos_sem_separacao"]:
        st.caption("Parte dos turnos Uber + 99 ainda não foi separada. Importe o relatório da Uber ou informe a "
                   "parte da 99 ao corrigir o turno.")

    km = t["km_turnos"]
    _linhas("Custos do carro nesses km", [
        (f"Combustível · {num(km, 0)} km × {brl(t['combustivel_km'])}", t["custo_combustivel"], True),
        ("Desgaste · plano de manutenção", t["custo_desgaste"], True),
        ("Fixos · seguro, parcela, celular, outras", t["custo_fixo"], True),
    ], ("Custo total", t["custo_combustivel"] + t["custo_desgaste"] + t["custo_fixo"]))
    avisos = [f"Saiu do caixa {'na' if semana else 'no'} {nome}: {brl(t['caixa_saiu'])} em despesas pagas. No custo acima elas entram "
              "diluídas pelos km rodados, por isso não somam de novo."]
    if t["turnos_km_estimado"]:
        avisos.append(f"{int(t['turnos_km_estimado'])} turno(s) sem odômetro: km estimado pelas horas.")
    if t["turnos_sem_km"]:
        avisos.append(f"{int(t['turnos_sem_km'])} turno(s) sem km: o custo deles não entrou.")
    st.caption("  \n".join(avisos))

    st.markdown(f"**Conquistas do {nome}**")
    m = st.columns(2)
    m[0].metric("Corridas", num(t["corridas"], 0), _delta(t["corridas"], antes["corridas"], lambda v: num(v, 0)))
    m[1].metric("Horas de turno", f"{num(t['horas'], 1)} h",
                _delta(t["horas"], antes["horas"], lambda v: f"{num(v, 1)} h"))
    m[0].metric("Sobrou por hora", brl(t["por_hora"]), _delta(t["por_hora"], antes["por_hora"], brl))
    m[1].metric("Ganho por km rodado", brl(t["por_km"]), _delta(t["por_km"], antes["por_km"], brl))
    if t["corridas_importadas"]:
        m[0].metric("Km com passageiro", f"{num(t['km_passageiro'], 0)} de {num(km, 0)}",
                    help="Pelas corridas importadas dos relatórios. Turno misto sem relatório da 99 fica de fora.")
        m[1].metric("Taxa Uber", pct(t["taxa_uber"]) if t["taxa_uber"] is not None else "–",
                    help="Quanto da tarifa paga pelo passageiro ficou com a Uber, nas corridas importadas.")
    _grafico(d, inicio, semana)
    st.button("📱 Comparar Uber x 99", key=f"{chave}_apps", on_click=ir, args=("painel",),
              kwargs={"sub_painel": "apps"}, width="stretch")


def pagina():
    st.title("📒 Resumo da semana e do mês")
    if not marts_prontas():
        aviso_sem_marts()
        return
    modo = st.segmented_control("Período", ["Semana", "Mês", "Caixa x competência"], default="Semana",
                                required=True, key="modo_relatorio", label_visibility="collapsed", width="stretch")
    if modo == "Caixa x competência":
        resultado.pagina(titulo=False)
        return
    df = consultar("select * from gold.mart_relatorio_diario order by data")
    if df.empty:
        st.info("Ainda não há turnos ou ganhos lançados.")
        return
    for c in ("data", "semana", "mes"):
        df[c] = pd.to_datetime(df[c]).dt.date
    for c in df.columns.difference(["data", "semana", "mes"]):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    _relatorio(df, semana=modo == "Semana")
