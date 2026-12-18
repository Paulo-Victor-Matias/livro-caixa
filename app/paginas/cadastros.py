"""Veículo, parâmetros, dados brutos e dados de exemplo."""
from __future__ import annotations

import streamlit as st
from comum import brl, consultar, engine

from livro_caixa import db, exemplo

TABELAS = ["lancamentos", "turnos", "abastecimentos", "corridas", "promocoes", "veiculos", "categorias", "contas"]


def pagina():
    st.title("🚗 Veículo e ajustes")
    e = engine()

    st.subheader("Veículo")
    st.caption("O valor do carro entra como custo econômico: quanto ele perde de valor por dia (depreciação) "
               "e quanto esse dinheiro renderia aplicado (custo de oportunidade).")
    atual = consultar("select * from raw.veiculos where ativo order by id limit 1")
    v = atual.iloc[0] if not atual.empty else None
    with st.form("veiculo"):
        c1, c2 = st.columns(2)
        apelido = c1.text_input("Apelido", v.apelido if v is not None else "Meu carro")
        modelo = c2.text_input("Modelo", v.modelo if v is not None else "")
        ano = c1.number_input("Ano", 1990, 2035, int(v.ano) if v is not None and v.ano else 2019)
        comb = c2.selectbox("Combustível", ["Etanol", "Gasolina", "Flex", "GNV"])
        valor = c1.number_input("Valor hoje (FIPE)", 0.0, step=500.0, value=float(v.valor_atual or 0) if v is not None else 0.0)
        residual = c2.number_input("Valor esperado na venda", 0.0, step=500.0,
                                   value=float(v.valor_residual or 0) if v is not None else 0.0)
        anos = c1.number_input("Por quantos anos ainda vai usar", 0.5, 20.0, step=0.5,
                               value=float(v.anos_restantes or 4) if v is not None else 4.0)
        taxa = c2.number_input("Rendimento que o dinheiro teria (% ao ano)", 0.0, 30.0, step=0.5,
                               value=float((v.taxa_oportunidade_aa or 0) * 100) if v is not None else 10.0)
        if st.form_submit_button("Salvar veículo", type="primary"):
            dados = {"apelido": apelido, "modelo": modelo, "ano": int(ano), "combustivel": comb, "valor_atual": valor,
                     "valor_residual": residual, "anos_restantes": anos, "taxa_oportunidade_aa": taxa / 100}
            if v is None:
                db.inserir(e, "veiculos", dados)
            else:
                db.atualizar(e, "veiculos", int(v.id), dados)
            st.success("Veículo salvo.")
    if v is not None and v.valor_atual:
        dep = (float(v.valor_atual) - float(v.valor_residual or 0)) / (float(v.anos_restantes or 1) * 365)
        st.caption(f"Depreciação: {brl(dep)}/dia · custo de oportunidade: "
                   f"{brl(float(v.valor_atual) * float(v.taxa_oportunidade_aa or 0) / 365)}/dia")

    st.subheader("Parâmetros")
    p = db.parametros(e)
    with st.form("params"):
        novos = {
            "percentual_fixo_app": st.slider("Parte dos custos fixos do carro atribuída aos apps", 0, 100,
                                             int(p["percentual_fixo_app"] * 100), format="%d%%") / 100,
            "incluir_custos_economicos": float(st.toggle("Incluir depreciação e custo de oportunidade no custo por km",
                                                         value=bool(p["incluir_custos_economicos"]))),
            "meta_lucro_hora": st.number_input("Meta de lucro por hora (R$)", value=p["meta_lucro_hora"], step=1.0),
            "margem_minima_km": st.number_input("Margem mínima por km para aceitar (R$)", value=p["margem_minima_km"], step=0.01),
            "margem_boa_km": st.number_input("Margem de corrida boa por km (R$)", value=p["margem_boa_km"], step=0.01),
            "ocupacao_padrao": st.slider("Km com passageiro (estimativa até haver dados)", 30, 100,
                                         int(p["ocupacao_padrao"] * 100), format="%d%%") / 100,
            "custo_combustivel_padrao_km": st.number_input("Combustível R$/km antes do 1º tanque cheio",
                                                           value=p["custo_combustivel_padrao_km"], step=0.01),
            "janela_dias": st.number_input("Dias usados nas médias", 7.0, 365.0, value=p["janela_dias"], step=1.0),
        }
        if st.form_submit_button("Salvar parâmetros"):
            for chave, valor_ in novos.items():
                db.salvar_parametro(e, chave, float(valor_))
            st.success("Parâmetros salvos.")

    st.subheader("Dados brutos")
    nome = st.selectbox("Tabela", TABELAS)
    df = db.tabela(e, nome)
    st.dataframe(df, hide_index=True, width="stretch")
    st.download_button(f"Baixar {nome}.csv", df.to_csv(index=False).encode("utf-8"), f"{nome}.csv", "text/csv")
    if not df.empty and nome not in ("categorias", "contas", "veiculos"):
        with st.expander("Excluir um registro"):
            id_ = st.number_input("ID", min_value=int(df["id"].min()), max_value=int(df["id"].max()), step=1)
            if st.button("Excluir definitivamente"):
                db.excluir(e, nome, int(id_))
                st.success(f"Registro {id_} excluído de {nome}.")
                st.rerun()

    if consultar("select count(*) as n from raw.veiculos")["n"].iloc[0] == 0:
        st.subheader("Demonstração")
        if st.button("Carregar dados de exemplo (fictícios)"):
            st.success(f"Carregado: {exemplo.carregar(e)}")
