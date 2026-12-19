"""Buscar e excluir: ache o lançamento errado por texto, tipo, período ou número e apague."""
from __future__ import annotations

from datetime import date, timedelta

import streamlit as st
from comum import brl, engine

from livro_caixa import exclusao


def pagina():
    st.title("🔎 Buscar e excluir")
    st.caption("Ache o registro por texto, tipo, período ou número (#L12, #T5...), marque e exclua. "
               "Também dá para escrever **excluir último abastecimento** no Lançar rápido.")

    c1, c2 = st.columns(2)
    texto = c1.text_input("Texto ou número", placeholder="ex.: seguro, óleo, #L12")
    tipo = c2.selectbox("Tipo", exclusao.TIPOS)
    c1, c2 = st.columns(2)
    desde = c1.date_input("De", value=date.today() - timedelta(days=60), format="DD/MM/YYYY")
    ate = c2.date_input("Até", value=date.today() + timedelta(days=366), format="DD/MM/YYYY")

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
