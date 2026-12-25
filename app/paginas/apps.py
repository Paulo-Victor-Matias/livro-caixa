"""Uber x 99: qual app tem pago melhor, por corrida, por hora, em bônus e na parte que fica com o app."""
from __future__ import annotations

from datetime import timedelta

import altair as alt
import pandas as pd
import streamlit as st
from comum import aviso_sem_marts, brl, consultar, ir, marts_prontas, num, pct

from livro_caixa import relogio

PERIODOS = {"7 dias": 7, "30 dias": 30, "90 dias": 90, "Tudo": None}
CORES = {"Uber": "#257de0", "99": "#f47230"}  # cor segue o app, sempre a mesma
PROBLEMAS_99 = {
    "turno_so_uber": "o turno está como **Uber**, mas tem corridas da 99. Mude o app para **Uber + 99** e some o "
                     "ganho da 99 ao total.",
    "sem_separacao": "falta o relatório da Uber desse dia. Importe-o ou informe **Ganhos 99** no turno.",
    "parte_99_zerada": "o total lançado menos a Uber deu **zero**, então o total parece só da Uber. Some o ganho "
                       "da 99 do dia ao total e informe **Ganhos 99**.",
    "parte_99_maior_que_tarifa": "a parte da 99 ({g99}) passou do que os passageiros pagaram ({tarifa}). O total "
                                 "parece ter ganho da 99 de outros dias: informe em **Ganhos 99** só o do dia.",
}
FONTES = {"relatorio_uber": "pelo relatório da Uber", "informado": "com a parte da 99 informada"}


def _razao(a, b):
    return a / b if b else None


def _resumo(apps: pd.DataFrame, corridas: pd.DataFrame) -> pd.DataFrame:
    """Uma coluna por app, uma linha por medida."""
    linhas = {}
    for app in ("Uber", "99"):
        a = apps[apps["app"] == app]
        c = corridas[corridas["app"] == app]
        com_n = a[a["corridas"].notna()]
        so_um = a[~a["misto"] & a["horas"].notna()]
        com_vp = c[c["valor_passageiro"].notna()]
        com_km = c[c["km"].notna()]
        linhas[app] = {
            "ganho": a["ganho_total"].sum(),
            "corridas": com_n["corridas"].sum(),
            "por_corrida": _razao(com_n["ganho_total"].sum(), com_n["corridas"].sum()),
            "bonus": a["promocoes"].sum(),
            "pct_bonus": _razao(a["promocoes"].sum(), a["ganho_total"].sum()),
            "por_hora": _razao(so_um["ganho_total"].sum(), so_um["horas"].sum()),
            "horas": so_um["horas"].sum(),
            "por_km": _razao(com_km["ganho"].sum(), (com_km["km"] + com_km["km_ate_passageiro"]).sum()),
            "taxa_app": (1 - _razao(com_vp["ganho"].sum(), com_vp["valor_passageiro"].sum())
                         if com_vp["valor_passageiro"].sum() else None),
            "corridas_importadas": len(c),
        }
    return pd.DataFrame(linhas)


# medida -> (rótulo, formato, maior é melhor?)
MEDIDAS = {
    "ganho": ("Ganho no período", brl, None),
    "corridas": ("Corridas", lambda v: num(v, 0), None),
    "por_corrida": ("R$ por corrida", brl, True),
    "bonus": ("Bônus e promoções", brl, None),
    "pct_bonus": ("Bônus no ganho", pct, True),
    "por_hora": ("R$ por hora¹", brl, True),
    "por_km": ("R$ por km do card²", brl, True),
    "taxa_app": ("Parte que o app fica²", pct, False),
}


def _tabela(r: pd.DataFrame) -> pd.DataFrame:
    linhas = []
    for chave, (rotulo, fmt, maior_melhor) in MEDIDAS.items():
        u, n = r.loc[chave, "Uber"], r.loc[chave, "99"]
        cel = {"Uber": "–" if pd.isna(u) or u is None else fmt(u), "99": "–" if pd.isna(n) or n is None else fmt(n)}
        # troféu só quando a diferença aparece no número mostrado (22% x 22% não ganha troféu)
        if maior_melhor is not None and "–" not in cel.values() and cel["Uber"] != cel["99"]:
            melhor = "Uber" if (u > n) == maior_melhor else "99"
            cel[melhor] += " 🏆"
        linhas.append({"": rotulo, **cel})
    return pd.DataFrame(linhas)


def _grafico_semanas(apps: pd.DataFrame) -> None:
    sem = (apps[apps["app"].isin(["Uber", "99"]) & apps["corridas"].notna()]
           .groupby(["semana", "app"], as_index=False)[["ganho_total", "corridas"]].sum())
    sem = sem[sem["corridas"] > 0]
    if sem["semana"].nunique() < 2:
        return
    sem["R$ por corrida"] = sem["ganho_total"] / sem["corridas"]
    sem["Semana"] = pd.to_datetime(sem["semana"])
    sem["Início da semana"] = sem["Semana"].dt.strftime("%d/%m")
    sem["App"] = sem["app"]
    base = alt.Chart(sem).encode(
        x=alt.X("Semana:T", title=None, axis=alt.Axis(format="%d/%m", grid=False, tickCount="week")),
        y=alt.Y("R$ por corrida:Q", title="R$ por corrida", scale=alt.Scale(zero=False),
                axis=alt.Axis(gridOpacity=0.3)),
        color=alt.Color("App:N", scale=alt.Scale(domain=list(CORES), range=list(CORES.values())),
                        legend=alt.Legend(orient="top", title=None)),
        tooltip=["App", "Início da semana", alt.Tooltip("R$ por corrida:Q", format=",.2f"),
                 alt.Tooltip("corridas:Q", title="Corridas"), alt.Tooltip("ganho_total:Q", title="Ganho",
                                                                           format=",.2f")],
    )
    grafico = (base.mark_line(strokeWidth=2) + base.mark_point(size=80, filled=True, opacity=1)).properties(height=230)
    st.markdown("**R$ por corrida, semana a semana**")
    st.altair_chart(grafico, width="stretch")


def pagina():
    st.title("📱 Uber x 99")
    if not marts_prontas():
        aviso_sem_marts()
        return
    escolha = st.segmented_control("Período", list(PERIODOS), default="30 dias", required=True, key="periodo_apps",
                                   label_visibility="collapsed", width="stretch")
    dias = PERIODOS[escolha]
    desde = relogio.hoje() - timedelta(days=dias) if dias else None
    filtro = " where data > :desde" if desde else ""
    apps = consultar(f"select * from gold.fct_turno_apps{filtro}", desde=desde)
    if apps.empty:
        st.info("Ainda não há turnos encerrados nesse período.")
        return
    corridas = consultar(f"""select c.app, c.ganho, c.ganho_estimado, c.km, c.valor_passageiro, par.km_ate_passageiro
                             from gold.fct_corridas c cross join silver.stg_parametros par{filtro.replace('data', 'c.data')}""",
                         desde=desde)
    for col in ("ganho_total", "promocoes", "corridas", "horas"):
        apps[col] = pd.to_numeric(apps[col], errors="coerce")
    for col in ("ganho", "km", "valor_passageiro", "km_ate_passageiro"):
        corridas[col] = pd.to_numeric(corridas[col], errors="coerce")

    r = _resumo(apps, corridas)
    if r.loc["ganho", "99"] == 0 and r.loc["ganho", "Uber"] == 0:
        st.info("Ainda não dá para comparar: os turnos do período são **Uber + 99** sem separação (veja abaixo).")
    else:
        st.dataframe(_tabela(r), hide_index=True, width="stretch")
        notas = ["¹ Só turnos de um app só: no Uber + 99 os dois apps ficam abertos juntos, então as horas "
                 f"não se dividem ({num(r.loc['horas', 'Uber'], 1)} h na Uber, {num(r.loc['horas', '99'], 1)} h na 99)."]
        if not r.loc["corridas_importadas", "99"]:
            notas.append("² Pelas corridas importadas. Para ver a 99 aqui, importe o arquivo \"Baixar dados\" "
                         "da 99 em Mais → Importar.")
        else:
            notas.append("² Pelas corridas importadas (com km e valor pago pelo passageiro). Na 99 o arquivo não "
                         "traz o ganho de cada corrida: ele é estimado repartindo o ganho da 99 no turno pelo "
                         "valor pago.")
        st.caption("  \n".join(notas))
        _grafico_semanas(apps)

    mistos = apps[apps["misto"]].drop_duplicates("turno_id")
    if not mistos.empty:
        partes = [f"{(mistos['fonte'] == f).sum()} {rotulo}" for f, rotulo in FONTES.items()
                  if (mistos["fonte"] == f).any()]
        if partes:
            st.caption(f"Turnos **Uber + 99** separados: {', '.join(partes)}. A 99 é o total menos a Uber.")
    _conferir_99()
    sem = apps[apps["fonte"] == "sem_separacao"]
    if not sem.empty:
        datas = ", ".join(sorted({f"{d:%d/%m}" for d in sem["data"]}))
        st.warning(f"**{len(sem)} turno(s) Uber + 99 ainda sem separação** ({brl(sem['ganho_total'].sum())}), "
                   f"fora da comparação: {datas}. Importe o relatório da Uber dessas datas ou informe a "
                   "parte da 99 ao corrigir o turno.")
        c1, c2 = st.columns(2)
        c1.button("📥 Importar", key="apps_importar", on_click=ir, args=("mais",), kwargs={"sub_mais": "importar"},
                  width="stretch")
        c2.button("✏️ Corrigir turno", key="apps_corrigir", on_click=ir, args=("mais",),
                  kwargs={"sub_mais": "corrigir"}, width="stretch")


def _conferir_99() -> None:
    """Turnos com corridas da 99 importadas em que a parte da 99 não fecha (mart_conferencia_99)."""
    errados = consultar("select * from gold.mart_conferencia_99 where situacao <> 'ok' order by data, hora_inicio")
    if errados.empty:
        return
    linhas = []
    for r in errados.itertuples():
        motivo = PROBLEMAS_99[r.situacao].format(g99=brl(r.ganhos_99), tarifa=brl(r.pago_passageiros_99))
        linhas.append(f"- **{r.data:%d/%m}** ({int(r.corridas_99)} corrida(s) da 99, "
                      f"{brl(r.pago_passageiros_99)} pagos): {motivo}")
    st.warning("**Turnos com a 99 para conferir.** O arquivo da 99 não traz o seu ganho, então ele sai do total "
               "do turno. Enquanto o total não fecha, essas corridas ficam fora do R$/km e da parte do app.\n\n"
               + "\n".join(linhas) + "\n\nO valor certo de cada dia está no app 99 Motorista → Seus ganhos → "
               "Diários. Corrija em Mais → Corrigir.")
