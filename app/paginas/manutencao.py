"""Plano de manutenção: itens de desgaste com preço e vida útil, próxima troca e registro de trocas."""
from __future__ import annotations

import pandas as pd
import streamlit as st
from comum import brl, consultar, engine, fragmento, num, veiculos

from livro_caixa import db, relogio


def _situacao(faltam) -> str:
    if faltam is None or pd.isna(faltam):
        return "⚪ Sem registro"
    if faltam < 0:
        return f"🔴 Passou {num(-faltam, 0)} km"
    if faltam < 1000:
        return f"🟡 Faltam {num(faltam, 0)} km"
    return f"🟢 Faltam {num(faltam, 0)} km"


@fragmento
def pagina():
    e = engine()
    st.title("🔧 Manutenção")
    st.caption("Cada item entra no custo por km desde já, mesmo antes da troca: preço ÷ vida útil. "
               "Os valores iniciais são referências; ajuste para o seu carro. Ao trocar, registre abaixo "
               "e o valor real passa a valer.")
    plano = db.plano_manutencao(e)
    odo = db.odometro_atual(e)
    km_dia = consultar("select km_dia_medio from silver.int_km_medias") if _tem_silver() else pd.DataFrame()
    km_dia = float(km_dia["km_dia_medio"].iloc[0]) if not km_dia.empty else None

    ativos = plano[plano["ativo"]]
    por_km = (ativos["preco"].astype(float) / ativos["vida_km"].astype(float)).where(ativos["vida_km"].notna())
    por_tempo = (ativos["preco"].astype(float) / (ativos["vida_meses"].astype(float) * 30.4)).where(
        ativos["vida_meses"].notna() & ativos["vida_km"].isna())
    total_km = por_km.sum() + (por_tempo.sum() / km_dia if km_dia else 0)
    c = st.columns(3)
    c[0].metric("Manutenção por km", f"R$ {total_km:.3f}".replace(".", ","))
    c[1].metric("Por mês", brl(total_km * km_dia * 30.4) if km_dia else "–", help="No ritmo de km do seu carro.")
    c[2].metric("Odômetro conhecido", f"{num(odo, 0)} km" if odo else "–", help="Último odômetro de turno ou troca.")

    st.subheader("Itens")
    faltam = (plano["ultima_troca_odometro"].astype(float) + plano["vida_km"].astype(float) - odo) if odo else None
    situacao = [_situacao(f) for f in (faltam if faltam is not None else [None] * len(plano))]
    resumo = pd.DataFrame({
        "Item": plano["item"],
        "Custo": [f"R$ {float(r.preco) / float(r.vida_km):.3f}/km".replace(".", ",") if pd.notna(r.vida_km)
                  else f"{brl(float(r.preco) / float(r.vida_meses))}/mês" for r in plano.itertuples()],
        "Próxima troca": situacao,
    })[plano["ativo"].to_numpy()]
    st.dataframe(resumo, hide_index=True, width="stretch")
    st.caption("⚪ Sem registro = ainda não tem a data e o odômetro da última troca. Preencha em **Editar itens** "
               "ou registre a próxima troca abaixo.")
    tabela = pd.DataFrame({
        "id": plano["id"], "Usar": plano["ativo"], "Item": plano["item"], "Preço (R$)": plano["preco"].astype(float),
        "Vida (km)": plano["vida_km"].astype(float), "Vida (meses)": plano["vida_meses"].astype(float),
        "Última troca": plano["ultima_troca_data"], "Odômetro da troca": plano["ultima_troca_odometro"].astype(float),
        "Próxima troca": situacao,
    })
    editor = st.expander("✏️ Editar itens (preço, vida útil, última troca, novos itens)")
    editada = editor.data_editor(
        tabela, hide_index=True, width="stretch", key="editor_plano", num_rows="dynamic",
        disabled=["id", "Próxima troca"],
        column_config={
            "id": None, "Usar": st.column_config.CheckboxColumn(width="small"),
            "Preço (R$)": st.column_config.NumberColumn(format="%.2f", min_value=0.01),
            "Vida (km)": st.column_config.NumberColumn(format="%d", min_value=1),
            "Vida (meses)": st.column_config.NumberColumn(format="%.0f", min_value=1),
            "Última troca": st.column_config.DateColumn(format="DD/MM/YYYY"),
            "Odômetro da troca": st.column_config.NumberColumn(format="%d"),
        })
    if editor.button("Salvar itens", key="salvar_plano"):
        erros = _salvar(e, tabela, editada)
        if erros:
            st.error(" ".join(erros))
        else:
            st.success("Plano atualizado.")
            st.rerun()

    st.subheader("Registrar uma troca")
    st.caption("Ex.: trocou o óleo hoje por R$ 280 com 60.120 km no painel, vale 10.000 km. "
               "O valor entra no caixa e atualiza o plano.")
    nomes = dict(zip(plano.loc[plano["ativo"], "item"], plano.loc[plano["ativo"], "id"], strict=True))
    if not nomes:
        return
    item = st.selectbox("Item", list(nomes), key="troca_item")
    atual = plano.set_index("id").loc[nomes[item]]
    contas = consultar("select nome from raw.contas order by id")["nome"].tolist()
    with st.form("registrar_troca", clear_on_submit=True, enter_to_submit=False):
        c1, c2 = st.columns(2)
        data = c1.date_input("Data", relogio.hoje(), format="DD/MM/YYYY")
        valor = c2.number_input("Valor pago (R$)", min_value=0.0, step=10.0, value=float(atual["preco"]),
                                key="troca_valor")
        odometro = c1.number_input("Odômetro na troca", min_value=0.0, step=1.0, format="%.0f", value=odo,
                                   key="troca_odometro")
        if pd.notna(atual["vida_km"]):
            vida_km = c2.number_input("Vale por quantos km", min_value=1.0, step=500.0, value=float(atual["vida_km"]))
            vida_meses = None
        else:
            vida_meses = c2.number_input("Vale por quantos meses", min_value=1.0, step=1.0,
                                         value=float(atual["vida_meses"]))
            vida_km = None
        conta = st.selectbox("Pago com", contas)
        if st.form_submit_button("🔧 Registrar troca", type="primary", width="stretch"):
            if not valor:
                st.error("Informe o valor pago.")
            else:
                v = veiculos()
                id_ = db.registrar_troca(e, nomes[item], data=data, valor=valor, odometro=odometro, vida_km=vida_km,
                                         vida_meses=vida_meses, conta=conta,
                                         veiculo=v["apelido"].iloc[0] if not v.empty else None)
                st.success(f"Troca registrada (#L{id_}). {item}: {brl(valor)}"
                           + (f", próxima com {num(odometro + vida_km, 0)} km." if odometro and vida_km else "."))


def _tem_silver() -> bool:
    return not consultar("select 1 from information_schema.views where table_schema = 'silver' "
                         "and table_name = 'int_km_medias'").empty


def _salvar(e, antes: pd.DataFrame, depois: pd.DataFrame) -> list[str]:
    erros = []
    for linha in depois.itertuples(index=False):
        dados = {"ativo": bool(linha.Usar) if pd.notna(linha.Usar) else True,
                 "item": str(linha.Item).strip() if pd.notna(linha.Item) else "",
                 "preco": None if pd.isna(linha[3]) else float(linha[3]),
                 "vida_km": None if pd.isna(linha[4]) else float(linha[4]),
                 "vida_meses": None if pd.isna(linha[5]) else float(linha[5]),
                 "ultima_troca_data": None if pd.isna(linha[6]) else linha[6],
                 "ultima_troca_odometro": None if pd.isna(linha[7]) else float(linha[7])}
        if not dados["item"] or not dados["preco"] or not (dados["vida_km"] or dados["vida_meses"]):
            erros.append(f"'{dados['item'] or 'sem nome'}' precisa de nome, preço e vida em km ou meses.")
            continue
        if pd.isna(linha.id):
            db.inserir(e, "manutencao_plano", dados)
        else:
            db.atualizar(e, "manutencao_plano", int(linha.id), dados)
    removidos = set(antes["id"]) - {int(i) for i in depois["id"].dropna()}
    for id_ in removidos:  # linha apagada no editor: só esconde (pode ter trocas lançadas)
        db.atualizar(e, "manutencao_plano", int(id_), {"ativo": False})
    return erros
