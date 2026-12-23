"""Buscar, corrigir e excluir: ache o registro errado por texto, tipo, período ou número e conserte ou apague."""
from __future__ import annotations

from datetime import timedelta

import pandas as pd
import streamlit as st
from comum import brl, engine

from livro_caixa import db, exclusao, relogio


def pagina():
    st.title("🔎 Buscar, corrigir e excluir")
    st.caption("Ache o registro por texto, tipo, período ou número (#L12, #T5...) e marque. **Marcando um só**, "
               "aparece o formulário para corrigir. Marcando vários, dá para excluir todos de uma vez. "
               "No Lançar rápido também funciona: **excluir último abastecimento**.")
    _possiveis_erros()

    c1, c2 = st.columns(2)
    texto = c1.text_input("Texto ou número", placeholder="ex.: seguro, óleo, #L12")
    tipo = c2.selectbox("Tipo", exclusao.TIPOS)
    c1, c2 = st.columns(2)
    desde = c1.date_input("De", value=relogio.hoje() - timedelta(days=60), format="DD/MM/YYYY")
    ate = c2.date_input("Até", value=relogio.hoje() + timedelta(days=366), format="DD/MM/YYYY")

    referencia = None
    if texto and (texto.strip().startswith("#") or texto.strip().isdigit()
                  or texto.strip()[:1].upper() in "LTCP" and texto.strip()[1:].strip().isdigit()):
        referencia = exclusao.ler_referencia(texto)
    df = exclusao.buscar(engine(), texto=None if referencia else texto, tipo=tipo,
                         desde=None if referencia else desde, ate=None if referencia else ate,
                         referencia=referencia)
    if df.empty:
        st.info("Nada encontrado com esses filtros.")
        return

    tabela = df[["ref", "data", "origem", "categoria", "descricao", "valor", "detalhe"]].copy()
    tabela["data"] = tabela["data"].map(lambda d: d.strftime("%d/%m/%Y"))
    tabela["valor"] = tabela["valor"].map(brl)
    tabela.columns = ["Nº", "Data", "Tipo", "Categoria", "Descrição", "Valor", "Detalhe"]
    st.caption(f"{len(df)} registro(s). Toque na linha para marcar.")
    escolha = st.dataframe(tabela, hide_index=True, width="stretch", on_select="rerun",
                           selection_mode="multi-row", key="busca_resultado")
    linhas = escolha.selection.rows if escolha and escolha.selection else []
    if not linhas:
        return

    marcados = df.iloc[linhas]
    if len(marcados) == 1:
        origem, id_ = marcados["origem"].iloc[0], int(marcados["id"].iloc[0])
        editores = {"Turno": _editar_turno, "Abastecimento": _editar_abastecimento,
                    "Despesa": _editar_lancamento, "Receita": _editar_lancamento}
        if origem in editores:
            editores[origem](id_)
        else:
            st.caption("Corridas e promoções vêm dos relatórios: para corrigir, exclua e importe de novo.")

    st.warning("Vai excluir de vez:\n\n" + "\n".join(f"- {exclusao.rotulo(r)}" for r in marcados.itertuples()))
    if (marcados["origem"] == "Abastecimento").any():
        st.caption("Os litros e km desse abastecimento saem junto, e o custo por km é recalculado.")
    confirmar = st.checkbox("Confirmo, não dá para desfazer", key="confirmar_exclusao")
    if st.button(f"🗑️ Excluir {len(marcados)} registro(s)", type="primary", disabled=not confirmar):
        n = exclusao.excluir(engine(), marcados["ref"].tolist())
        st.session_state.pop("busca_resultado", None)
        st.session_state.pop("confirmar_exclusao", None)
        st.toast(f"{n} registro(s) excluído(s).")
        st.rerun()


def _editar_turno(turno_id: int) -> None:
    t = db.consultar(engine(), "select * from raw.turnos where id = :i", i=turno_id)
    if t.empty:
        return
    t = t.iloc[0]
    st.subheader(f"✏️ Corrigir turno #T{turno_id}")

    def _n(v):
        return None if v is None or pd.isna(v) else float(v)

    with st.form(f"editar_turno_{turno_id}", enter_to_submit=False):
        c1, c2 = st.columns(2)
        data = c1.date_input("Data", t["data"], format="DD/MM/YYYY")
        app = c2.selectbox("App", ["Uber", "99", "Uber + 99"], index=["Uber", "99", "Uber + 99"].index(t["app"]))
        inicio = c1.time_input("Início", t["hora_inicio"], step=60)
        fim = c2.time_input("Fim (vazio = turno aberto)", t["hora_fim"], step=60)
        odo_i = c1.number_input("Odômetro na saída", value=_n(t["odometro_inicio"]), step=0.1, format="%.1f")
        odo_f = c2.number_input("Odômetro na chegada", value=_n(t["odometro_fim"]), step=0.1, format="%.1f")
        ganhos = c1.number_input("Ganhos das corridas (R$)", value=_n(t["ganhos_corridas"]), min_value=0.0,
                                 step=0.01, format="%.2f")
        promo = c2.number_input("Promoções (R$)", value=float(t["promocoes"] or 0), min_value=0.0, step=0.01,
                                format="%.2f")
        qtd = c1.number_input("Corridas", value=None if pd.isna(t["qtd_corridas"]) else int(t["qtd_corridas"]),
                              min_value=0, step=1)
        with st.expander("Parte da 99 (turno Uber + 99)", expanded=pd.notna(t["ganhos_99"])):
            st.caption("Vazio = o app calcula pelo relatório da Uber. Ignorado se o app não for Uber + 99.")
            d1, d2, d3 = st.columns(3)
            g99 = d1.number_input("Ganhos 99", value=_n(t["ganhos_99"]), min_value=0.0, step=0.01, format="%.2f")
            p99 = d2.number_input("Promo 99", value=_n(t["promocoes_99"]), min_value=0.0, step=0.01, format="%.2f")
            n99 = d3.number_input("Corridas 99", value=None if pd.isna(t["corridas_99"]) else int(t["corridas_99"]),
                                  min_value=0, step=1)
        salvar = st.form_submit_button("💾 Salvar correção", type="primary", width="stretch")
    if salvar:
        if odo_i is not None and odo_f is not None and odo_f <= odo_i:
            st.error("O odômetro de chegada precisa ser maior que o de saída.")
            return
        misto = app == "Uber + 99"
        if misto and ((g99 or 0) > (ganhos or 0) or (p99 or 0) > promo or (n99 or 0) > (qtd or 0)):
            st.error("A parte da 99 não pode passar do total do turno.")
            return
        db.atualizar(engine(), "turnos", turno_id, {
            "data": data, "app": app, "hora_inicio": inicio, "hora_fim": fim, "odometro_inicio": odo_i,
            "odometro_fim": odo_f, "ganhos_corridas": ganhos, "promocoes": promo, "qtd_corridas": qtd,
            "ganhos_99": g99 if misto else None, "promocoes_99": p99 if misto else None,
            "corridas_99": n99 if misto else None})
        _salvo(f"Turno #T{turno_id} corrigido.")
    _rodape_edicao()


def _salvo(mensagem: str) -> None:
    st.session_state.pop("busca_resultado", None)
    st.toast(mensagem)
    st.rerun()


def _rodape_edicao() -> None:
    st.divider()
    st.caption("Ou, se o registro inteiro estiver errado, exclua abaixo.")


def _editar_abastecimento(lancamento_id: int) -> None:
    a = db.consultar(engine(), """select l.data, l.valor, a.hora, a.km_rodados, a.litros, a.preco_litro, a.tanque_cheio
                                  from raw.lancamentos l join raw.abastecimentos a on a.lancamento_id = l.id
                                  where l.id = :i""", i=lancamento_id)
    if a.empty:
        return
    a = a.iloc[0]
    st.subheader(f"✏️ Corrigir abastecimento #L{lancamento_id}")
    with st.form(f"editar_abast_{lancamento_id}", enter_to_submit=False):
        c1, c2 = st.columns(2)
        data = c1.date_input("Data", a["data"], format="DD/MM/YYYY")
        hora = c2.time_input("Hora", a["hora"], step=60)
        km = c1.number_input("Km rodados desde o anterior", value=float(a["km_rodados"]), min_value=0.1, step=0.1,
                             format="%.1f")
        litros = c2.number_input("Litros", value=float(a["litros"]), min_value=0.01, step=0.01, format="%.2f")
        preco = c1.number_input("Preço por litro (R$)", value=float(a["preco_litro"]), min_value=0.001, step=0.01,
                                format="%.3f")
        valor = c2.number_input("Valor pago (R$)", value=float(a["valor"]), min_value=0.01, step=0.01, format="%.2f")
        cheio = st.toggle("Tanque cheio", value=bool(a["tanque_cheio"]))
        salvar = st.form_submit_button("💾 Salvar correção", type="primary", width="stretch")
    if salvar:
        db.atualizar_abastecimento(engine(), lancamento_id, data=data, hora=hora, km_rodados=km, litros=litros,
                                   preco_litro=preco, valor_pago=valor, tanque_cheio=cheio)
        _salvo(f"Abastecimento #L{lancamento_id} corrigido. Consumo e custo por km recalculados.")
    _rodape_edicao()


def _editar_lancamento(lancamento_id: int) -> None:
    lanc = db.consultar(engine(), """select l.*, c.nome as categoria, ct.nome as conta from raw.lancamentos l
                                     join raw.categorias c on c.id = l.categoria_id
                                     left join raw.contas ct on ct.id = l.conta_id where l.id = :i""", i=lancamento_id)
    if lanc.empty:
        return
    lanc = lanc.iloc[0]
    contas = db.consultar(engine(), "select id, nome from raw.contas order by id")
    st.subheader(f"✏️ Corrigir lançamento #L{lancamento_id}")
    st.caption(f"Categoria: **{lanc['categoria']}**. Se a categoria estiver errada, exclua e lance de novo.")
    with st.form(f"editar_lanc_{lancamento_id}", enter_to_submit=False):
        c1, c2 = st.columns(2)
        data = c1.date_input("Data", lanc["data"], format="DD/MM/YYYY")
        valor = c2.number_input("Valor (R$)", value=float(lanc["valor"]), min_value=0.01, step=0.01, format="%.2f")
        descricao = st.text_input("Descrição", lanc["descricao"])
        nomes = contas["nome"].tolist()
        conta = c1.selectbox("Conta", ["(nenhuma)", *nomes],
                             index=nomes.index(lanc["conta"]) + 1 if lanc["conta"] in nomes else 0)
        status = c2.radio("Status", ["realizado", "previsto"], horizontal=True,
                          index=0 if lanc["status"] == "realizado" else 1)
        extra: dict = {}
        if lanc["rateio"] == "periodo":
            extra["competencia_inicio"] = c1.date_input("Vale de", lanc["competencia_inicio"], format="DD/MM/YYYY")
            extra["competencia_fim"] = c2.date_input("Até", lanc["competencia_fim"], format="DD/MM/YYYY")
        elif lanc["rateio"] == "por_km":
            extra["vida_util_km"] = c1.number_input("Dura quantos km", value=float(lanc["vida_util_km"]),
                                                    min_value=1.0, step=500.0, format="%.0f")
        salvar = st.form_submit_button("💾 Salvar correção", type="primary", width="stretch")
    if salvar:
        if extra.get("competencia_fim") and extra["competencia_fim"] < extra["competencia_inicio"]:
            st.error("O fim do período precisa ser depois do início.")
            return
        conta_id = None if conta == "(nenhuma)" else int(contas.loc[contas["nome"] == conta, "id"].iloc[0])
        db.atualizar(engine(), "lancamentos", lancamento_id, {
            "data": data, "valor": valor, "descricao": descricao.strip() or lanc["descricao"], "conta_id": conta_id,
            "status": status, **extra})
        _salvo(f"Lançamento #L{lancamento_id} corrigido.")
    _rodape_edicao()


def _possiveis_erros() -> None:
    """Avisa sobre turnos e tanques com números improváveis (quase sempre erro de digitação)."""
    try:
        turnos = db.consultar(engine(), """select 'T' || turno_id as ref, data, horas from silver.stg_turnos
                                           where encerrado and (horas <= 0 or horas > 14) order by data desc""")
        tanques = db.consultar(engine(), """select data_fim, km, litros, consumo_km_l from silver.int_ciclos_tanque
                                            where consumo_km_l not between 4 and 25 order by data_fim desc""")
    except Exception:
        return
    if turnos.empty and tanques.empty:
        return
    linhas = [f"- Turno **#{r.ref}** de {r.data:%d/%m} com {float(r.horas):.1f} h" for r in turnos.itertuples()]
    linhas += [f"- Tanque fechado em {r.data_fim:%d/%m}: {float(r.km):.0f} km com {float(r.litros):.1f} L "
               f"= {float(r.consumo_km_l):.1f} km/L" for r in tanques.itertuples()]
    st.warning("**Pode ter erro de digitação aqui:**\n\n" + "\n".join(linhas))
