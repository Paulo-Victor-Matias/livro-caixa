"""Projeções e metas: quanto vou ganhar e quanto preciso rodar para chegar lá."""
from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

import altair as alt
import pandas as pd
import streamlit as st
from comum import aviso_sem_marts, brl, consultar, marts_prontas, num, pct

from livro_caixa import projecao, relogio


def _cabecalho(h: projecao.Historico, janela: int) -> None:
    st.caption(f"Base: **{h.dias} dias trabalhados** nos últimos {janela} dias · {num(h.horas_dia)} h por dia em média · "
               f"ganho {brl(h.ganho_hora)}/h · lucro operacional {brl(h.lucro_hora)}/h "
               f"(± {brl(h.desvio_lucro_hora)} de um dia para outro) · confiança **{h.confianca}**.")
    if h.custo_origem == "ausente":
        st.warning("Nenhum turno tem odômetro e não há corridas com km, então combustível e desgaste ficaram de "
                   "fora. Anote o odômetro no início e no fim do turno.")
    elif h.custo_origem == "estimado":
        st.info(f"Seus turnos ainda não têm odômetro: combustível e desgaste foram estimados pelas corridas "
                f"({brl(h.custo_var_hora)} por hora). Anote o odômetro para medir de verdade.")
    if h.dias < 8:
        st.info(f"Com {h.dias} dias de histórico a faixa de incerteza é larga. Fica confiável a partir de uns "
                "15 a 20 dias trabalhados.")


def _escolher_fixos(h: projecao.Historico, rec, chave: str) -> tuple[projecao.Historico, float]:
    """Como descontar os custos do tempo (seguro, IPVA, parcela, eventuais).

    Devolve o histórico ajustado e quanto descontar por dia corrido além disso.
    """
    opcao = st.radio("Custos do tempo (seguro, IPVA, parcela...)",
                     ["Pelos km rodados nos apps", "Do carro inteiro", "Não descontar"], horizontal=True, key=chave,
                     help="Pelos km: cada km de corrida carrega a sua parte (o resto fica com o uso pessoal). "
                          "Carro inteiro: como se as corridas tivessem que pagar todos os custos do carro.")
    if opcao == "Não descontar":
        return h, 0.0
    if opcao == "Do carro inteiro":
        return h, float(rec.fixos_dia or 0)
    km_hora = float(rec.km_por_hora) if pd.notna(rec.km_por_hora) else (
        h.custo_var_hora / float(rec.custo_km_variavel) if rec.custo_km_variavel else 0.0)
    fixo_hora = float(rec.custo_km_fixo or 0) * km_hora
    return replace(h, lucro_hora=h.lucro_hora - fixo_hora), 0.0


def _aba_projecao(h: projecao.Historico, rec, dias_hist: pd.DataFrame) -> None:
    hoje = relogio.hoje()
    modo = st.radio("Projetar", ["Por dias de trabalho", "Até uma data"], horizontal=True)
    c1, c2 = st.columns(2)
    horas_dia = c2.slider("Horas por dia", 1.0, 14.0, float(round(h.horas_dia * 2) / 2), 0.5, format="%.1f h")
    h, fixos_dia = _escolher_fixos(h, rec, "fixos_proj")

    if modo == "Por dias de trabalho":
        n = c1.segmented_control("Dias de trabalho", [5, 10, 20, 30], default=10) or 10
        dias_corridos = round(n * 7 / len(h.dias_semana))
        datas = projecao.dias_de_trabalho(hoje, hoje + timedelta(days=dias_corridos * 2 + 7),
                                          h.dias_semana)[:n]
        inicio = hoje
        titulo = f"{n} dias de trabalho"
    else:
        fim = c1.date_input("Até", value=date(hoje.year, 12, 31), min_value=hoje, format="DD/MM/YYYY")
        dias_semana = st.multiselect("Dias em que vai rodar", projecao.DIAS_SEMANA, default=h.dias_semana)
        rodou_hoje = not dias_hist.empty and dias_hist["data"].max() == hoje
        inicio = hoje if not rodou_hoje else hoje + timedelta(days=1)
        datas = projecao.dias_de_trabalho(inicio, fim, dias_semana)
        titulo = f"de {inicio:%d/%m} até {fim:%d/%m}: {len(datas)} dias de trabalho"
        if not datas:
            st.info("Nenhum dia de trabalho nesse intervalo.")
            return

    dias_corridos = (datas[-1] - inicio).days + 1
    p = projecao.prever(h, len(datas), horas_dia, fixos_dia * dias_corridos)
    st.subheader(titulo.capitalize())
    k = st.columns(3)
    k[0].metric("Ganho bruto", brl(p.ganho))
    k[1].metric("Combustível e desgaste", brl(p.custo_variavel))
    k[2].metric("Custos fixos", brl(p.fixos))
    k = st.columns(3)
    k[0].metric("Lucro líquido provável", brl(p.lucro))
    k[1].metric("Conservador", brl(p.lucro_baixo), help="Só 10% de chance de ficar abaixo disso.")
    k[2].metric("Otimista", brl(p.lucro_alto), help="Só 10% de chance de passar disso.")
    st.caption(f"{num(p.horas, 0)} horas no total · {brl(p.lucro / p.horas if p.horas else None)} de lucro por hora "
               "trabalhada, já com os fixos.")

    c = projecao.curva(h, datas, horas_dia, fixos_dia, inicio)
    base = alt.Chart(c).encode(x=alt.X("data:T", title=None, axis=alt.Axis(format="%d/%m")))
    faixa = base.mark_area(opacity=0.2, color="#1f8a70").encode(y=alt.Y("baixo:Q", title="Lucro acumulado (R$)"),
                                                               y2="alto:Q")
    linha = base.mark_line(color="#1f8a70").encode(
        y="provavel:Q", tooltip=[alt.Tooltip("data:T", format="%d/%m"),
                                 alt.Tooltip("provavel:Q", format=",.0f", title="Provável"),
                                 alt.Tooltip("baixo:Q", format=",.0f", title="Conservador"),
                                 alt.Tooltip("alto:Q", format=",.0f", title="Otimista")])
    st.altair_chart((faixa + linha).properties(height=260), width="stretch")

    if inicio.month == hoje.month and datas[-1].month == hoje.month:
        mes = dias_hist[pd.to_datetime(dias_hist["data"]).dt.month == hoje.month]
        feito = float(mes["lucro"].fillna(mes["lucro_operacional"]).fillna(0).sum()) - fixos_dia * (hoje.day - 1)
        st.caption(f"Já feito neste mês (lucro dos turnos): {brl(feito)}. "
                   f"Fechamento previsto do mês: **{brl(feito + p.lucro)}**.")


def _aba_meta(h: projecao.Historico, rec, dias_hist: pd.DataFrame) -> None:
    c1, c2 = st.columns(2)
    meta = c1.number_input("Quero de lucro líquido por mês (R$)", 0.0, 50000.0, 4000.0, 100.0, format="%.0f")
    folga = c2.radio("Margem de segurança", ["Na média (50%)", "Com folga (80% de chance)"],
                     help="Com folga considera que alguns dias rendem menos que a média.")
    h_base = h
    h, fixos_dia = _escolher_fixos(h, rec, "fixos_meta")
    fixo_hora = h_base.lucro_hora - h.lucro_hora
    fixos_mes = fixos_dia * 30
    chance = 0.8 if folga.startswith("Com folga") else 0.5

    if h.lucro_hora <= 0:
        st.error("Com o histórico atual o lucro por hora é zero ou negativo; nenhuma quantidade de horas chega lá.")
        return
    horas_mes = (meta + fixos_mes) / h.lucro_hora
    st.subheader(f"Para {brl(meta)} líquidos: cerca de {num(horas_mes, 0)} horas no mês")
    st.markdown(f"- Cada hora deixa em média **{brl(h.lucro_hora)}** depois de combustível e desgaste.\n"
                f"- Os custos fixos do mês ({brl(fixos_mes)}) entram na conta: a meta real das corridas é "
                f"**{brl(meta + fixos_mes)}** de lucro operacional, ou uns **{brl(horas_mes * h.ganho_hora)}** brutos.")

    tabela = projecao.horas_para_meta(h, meta, fixos_mes, [12, 16, 20, 22, 24, 26, 30], chance=chance)
    graf = alt.Chart(tabela.assign(situacao=tabela["viavel"].map({True: "Até 12 h/dia", False: "Acima de 12 h/dia"})))
    graf = graf.mark_bar().encode(
        x=alt.X("dias:O", title="Dias trabalhados no mês", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("horas_dia:Q", title="Horas por dia"),
        color=alt.Color("situacao:N", scale=alt.Scale(domain=["Até 12 h/dia", "Acima de 12 h/dia"],
                                                      range=["#1f8a70", "#d85a30"]), legend=alt.Legend(title=None)),
        tooltip=[alt.Tooltip("dias:O", title="Dias"), alt.Tooltip("horas_dia:Q", format=".1f", title="Horas/dia"),
                 alt.Tooltip("ganho_bruto:Q", format=",.0f", title="Ganho bruto")],
    ).properties(height=240)
    regra = alt.Chart(pd.DataFrame({"y": [h.horas_dia]})).mark_rule(strokeDash=[4, 4]).encode(y="y:Q")
    st.altair_chart(graf + regra, width="stretch")
    st.caption(f"Linha tracejada: suas {num(h.horas_dia)} h por dia de hoje.")
    mostrar = pd.DataFrame({
        "Dias no mês": tabela["dias"], "Horas por dia": tabela["horas_dia"].map(lambda v: num(v)),
        "Horas no mês": tabela["horas_mes"].map(lambda v: num(v, 0)), "Ganho bruto": tabela["ganho_bruto"].map(brl),
    })
    if chance > 0.5:
        mostrar["Chance de bater"] = tabela["chance"].map(pct)
    st.dataframe(mostrar, hide_index=True, width="stretch")

    dias_mes = round(h.dias_por_semana * 30 / 7)
    no_ritmo = projecao.prever(h, dias_mes, h.horas_dia, fixos_mes)
    st.markdown(f"**No seu ritmo atual** (uns {dias_mes} dias no mês, {num(h.horas_dia)} h por dia): "
                f"lucro provável de **{brl(no_ritmo.lucro)}** no mês "
                f"({brl(no_ritmo.lucro_baixo)} a {brl(no_ritmo.lucro_alto)}), "
                f"chance de {pct(no_ritmo.chance_de_passar(meta))} de bater a meta.")

    faixas = consultar("""select grupo, sum(lucro) / nullif(sum(horas_com_km), 0) as lucro_hora,
                                 sum(custo_fixo) / nullif(sum(horas_com_km), 0) as fixo_hora, sum(horas) as horas
                          from gold.mart_desempenho_turnos where dimensao = 'Faixa horária'
                            and mes >= current_date - interval '90 days'
                          group by grupo having sum(horas_com_km) > 0""")
    if len(faixas) > 1:
        faixas["lucro_op_hora"] = faixas["lucro_hora"] + faixas["fixo_hora"] - fixo_hora
        melhor = faixas.sort_values("lucro_op_hora", ascending=False).iloc[0]
        if melhor.lucro_op_hora > h.lucro_hora:
            horas_melhor = (meta + fixos_mes) / float(melhor.lucro_op_hora)
            st.markdown(f"**E se concentrar no turno da {melhor.grupo.lower()}?** Lá a hora rendeu "
                        f"{brl(melhor.lucro_op_hora)} de lucro operacional: a meta cairia para cerca de "
                        f"**{num(horas_melhor, 0)} horas** no mês ({num(horas_mes - horas_melhor, 0)} a menos).")
            st.caption(f"Base: {num(melhor.horas)} h rodadas nessa faixa. Poucas horas = sinal, não certeza.")

    with st.expander("Como a conta é feita"):
        st.markdown(
            "1. Cada dia trabalhado vira uma taxa: **lucro operacional ÷ horas** (ganho menos combustível e desgaste).\n"
            "2. Horas necessárias = (meta + custos fixos do mês) ÷ taxa média.\n"
            "3. A chance de bater considera quanto os seus dias variam entre si e quanto a média ainda é incerta "
            "com poucos dias de histórico (distribuição t de Student).\n"
            "4. Quanto mais turnos com odômetro você anotar, mais estreita e confiável fica a previsão.")
        reg = projecao.regressao_horas(dias_hist)
        if reg:
            st.markdown(f"Regressão do ganho do dia pelas horas ({reg['n']} dias): cada hora a mais rende "
                        f"**{brl(reg['por_hora'])}** brutos, e as horas explicam {pct(reg['r2'])} da variação do ganho.")
        else:
            st.caption("Com 5 dias ou mais aparece aqui a regressão ganho × horas.")


def pagina():
    st.title("🔮 Projeções e metas")
    if not marts_prontas():
        aviso_sem_marts()
        return
    rec = consultar("select * from gold.mart_recomendacao").iloc[0]
    janela = int(rec.janela_dias)
    dias_hist = consultar("select * from gold.mart_dias_trabalhados where data > current_date - :j order by data",
                          j=janela)
    corr = consultar("""select sum(ganho_com_km) / nullif(sum(km), 0) as r_km from gold.mart_desempenho_corridas
                        where dimensao = 'Categoria' and mes >= current_date - :j""", j=janela)
    proporcao = projecao.proporcao_pelas_corridas(rec.custo_km_variavel, corr["r_km"].iloc[0], rec.ocupacao)
    h = projecao.historico(dias_hist, proporcao) if not dias_hist.empty else None
    if h is None:
        st.info("Encerre pelo menos um turno (com horário e ganhos) para liberar as projeções.")
        return
    _cabecalho(h, janela)
    aba1, aba2 = st.tabs(["📈 Projeção de ganhos", "🎯 Meta mensal"])
    with aba1:
        _aba_projecao(h, rec, dias_hist)
    with aba2:
        _aba_meta(h, rec, dias_hist)
