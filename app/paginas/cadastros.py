"""Carro, categorias, parâmetros, dados brutos e dados de exemplo."""
from __future__ import annotations

import pandas as pd
import streamlit as st
from comum import brl, consultar, engine

from livro_caixa import db, exemplo

TABELAS = ["lancamentos", "turnos", "abastecimentos", "corridas", "promocoes", "veiculos", "categorias", "contas"]


def pagina():
    st.title("🚗 Carro e ajustes")
    e = engine()

    st.subheader("Carro")
    st.caption("O valor do carro entra como custo econômico: quanto ele perde de valor por dia (depreciação) "
               "e quanto esse dinheiro renderia aplicado (custo de oportunidade).")
    atual = consultar("select * from raw.veiculos where ativo order by id limit 1")
    v = atual.iloc[0] if not atual.empty else None
    with st.form("veiculo", enter_to_submit=False):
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

    _categorias(e)

    st.subheader("Parâmetros")
    p = db.parametros(e)
    with st.form("params", enter_to_submit=False):
        novos = {
            "incluir_custos_economicos": float(st.toggle(
                "Visão econômica: depreciação e custo de oportunidade no lugar da parcela",
                value=bool(p["incluir_custos_economicos"]),
                help="Desligado (visão caixa): o custo do carro é a parcela do financiamento que você lança. "
                     "Ligado: soma a perda de valor do carro e o rendimento que o dinheiro teria. Não use os dois "
                     "com a parcela lançada, senão o carro é cobrado duas vezes.")),
            "meta_lucro_hora": st.number_input("Meta de lucro por hora (R$)", value=p["meta_lucro_hora"], step=1.0),
            "margem_boa_km": st.number_input("Margem da corrida boa por km do card (R$)", value=p["margem_boa_km"],
                                             step=0.05),
            "km_ate_passageiro": st.number_input("Km médio até o passageiro", value=float(p.get("km_ate_passageiro", 1.5)),
                                                 step=0.1, help="O card da Uber já inclui esse trecho no R$/km."),
            "km_mes_padrao": st.number_input("Km por mês do carro (até medir pelos abastecimentos)",
                                             value=float(p.get("km_mes_padrao", 3000)), step=100.0),
            "ocupacao_padrao": st.slider("Fator do card (estimativa até haver dados)", 30, 100,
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


RATEIO_ROTULO = {"na_data": "Na data", "periodo": "Por período", "por_km": "Por km", "consumo": "Consumo"}


def _categorias(e) -> None:
    st.subheader("Categorias")
    st.caption("Crie as suas, renomeie ou esconda as que não usa. Escondidas somem das listas, "
               "mas o histórico continua.")
    cats = db.categorias(e, so_ativas=False)
    cats = cats[cats["nome"] != "Combustível"]
    tabela = pd.DataFrame({
        "id": cats["id"], "Usar": cats["ativo"], "Nome": cats["nome"],
        "Tipo": cats["tipo"].map({"despesa": "Despesa", "receita": "Ganho"}),
        "Como entra no custo": cats["rateio_sugerido"].map(RATEIO_ROTULO),
    })
    editada = st.data_editor(
        tabela, hide_index=True, width="stretch", key="editor_categorias", disabled=["id", "Tipo"],
        column_config={"id": None, "Usar": st.column_config.CheckboxColumn(width="small"),
                       "Como entra no custo": st.column_config.SelectboxColumn(
                           options=["Na data", "Por período", "Por km"], required=True)})
    if st.button("Salvar categorias", key="salvar_categorias"):
        volta = {v: k for k, v in RATEIO_ROTULO.items()}
        mudou = 0
        for antes, depois in zip(tabela.itertuples(), editada.itertuples(), strict=True):
            if (antes.Usar, antes.Nome, antes._5) != (depois.Usar, depois.Nome, depois._5):
                db.atualizar(e, "categorias", int(depois.id), {
                    "ativo": bool(depois.Usar), "nome": " ".join(str(depois.Nome).split()),
                    "rateio_sugerido": volta.get(depois._5, "na_data")})
                mudou += 1
        st.success(f"{mudou} categoria(s) atualizada(s).")
        st.rerun()
    with st.form("nova_categoria", clear_on_submit=True):
        c1, c2, c3 = st.columns([2, 1, 1])
        nome = c1.text_input("Nova categoria", placeholder="Ex.: Uber Shop")
        tipo = c2.selectbox("Tipo", ["despesa", "receita"], format_func={"despesa": "Despesa", "receita": "Ganho"}.get)
        rateio = c3.selectbox("Entra", ["na_data", "periodo", "por_km"], format_func=RATEIO_ROTULO.get)
        if st.form_submit_button("➕ Criar"):
            try:
                db.criar_categoria(e, nome, tipo, rateio=rateio)
                st.success(f"Categoria {nome.strip()} criada.")
            except ValueError as erro:
                st.error(str(erro))
