"""Lançamentos: turno, abastecimento e qualquer receita ou despesa do livro-caixa."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

import pandas as pd
import streamlit as st
from comum import APPS, brl, consultar, engine, num, veiculos

from livro_caixa import db

UM_MINUTO = timedelta(minutes=1)
RATEIOS = {
    "na_data": "Na data (tudo de uma vez)",
    "periodo": "Por período (ex.: seguro, IPVA, plano mensal)",
    "por_km": "Por km rodado (ex.: pneus, óleo, freios)",
    "consumo": "Consumo de combustível",
}


def _agora() -> time:
    return datetime.now().time().replace(second=0, microsecond=0)


def _escolher_veiculo(chave: str) -> int | None:
    v = veiculos()
    if v.empty:
        st.warning("Cadastre o veículo em **Veículo e ajustes** primeiro.")
        return None
    if len(v) == 1:
        return int(v["id"].iloc[0])
    nomes = dict(zip(v["apelido"], v["id"], strict=True))
    return int(nomes[st.selectbox("Veículo", list(nomes), key=chave)])


# ---------------------------------------------------------------- turno -----
def pagina_turno():
    st.title("🕒 Turno")
    e = engine()
    veiculo_id = _escolher_veiculo("veiculo_turno")
    if veiculo_id is None:
        return
    abertos = consultar("select * from raw.turnos where hora_fim is null order by data desc, hora_inicio desc")
    modo = st.radio("O que você quer fazer?", ["Iniciar turno", "Encerrar turno", "Lançar turno completo"],
                    horizontal=True, index=1 if not abertos.empty else 0)

    if modo == "Iniciar turno":
        with st.form("iniciar", clear_on_submit=True):
            d = st.date_input("Data", date.today(), format="DD/MM/YYYY")
            app = st.selectbox("App", APPS)
            h = st.time_input("Hora de início", _agora(), step=UM_MINUTO)
            odo = st.number_input("Odômetro de início (km)", min_value=0.0, step=1.0, format="%.0f", value=None)
            if st.form_submit_button("Iniciar", type="primary", width="stretch"):
                db.inserir(e, "turnos", {"veiculo_id": veiculo_id, "data": d, "app": app, "hora_inicio": h,
                                         "odometro_inicio": odo})
                st.success("Turno iniciado. Bom trabalho!")

    elif modo == "Encerrar turno":
        if abertos.empty:
            st.info("Nenhum turno aberto.")
        else:
            opcoes = {f"{r.data:%d/%m} · {r.app} · desde {r.hora_inicio:%H:%M}": int(r.id) for r in abertos.itertuples()}
            escolha = st.selectbox("Turno aberto", list(opcoes))
            with st.form("encerrar", clear_on_submit=True):
                h = st.time_input("Hora de fim", _agora(), step=UM_MINUTO)
                odo = st.number_input("Odômetro de fim (km)", min_value=0.0, step=1.0, format="%.0f", value=None)
                ganhos = st.number_input("Ganhos das corridas (R$)", min_value=0.0, step=0.01, format="%.2f")
                promo = st.number_input("Promoções e bônus (R$)", min_value=0.0, step=0.01, format="%.2f")
                n = st.number_input("Quantidade de corridas", min_value=0, step=1)
                obs = st.text_input("Observações")
                if st.form_submit_button("Encerrar", type="primary", width="stretch"):
                    inicio = abertos.set_index("id").loc[opcoes[escolha], "odometro_inicio"]
                    if odo is not None and pd.notna(inicio) and odo <= inicio:
                        st.error(f"O odômetro de fim precisa ser maior que o de início ({num(inicio, 0)}).")
                    else:
                        db.atualizar(e, "turnos", opcoes[escolha], {
                            "hora_fim": h, "odometro_fim": odo, "ganhos_corridas": ganhos, "promocoes": promo,
                            "qtd_corridas": int(n), "observacoes": obs or None})
                        st.success("Turno encerrado.")

    else:
        with st.form("completo", clear_on_submit=True):
            c1, c2 = st.columns(2)
            d = c1.date_input("Data", date.today(), format="DD/MM/YYYY")
            app = c2.selectbox("App", APPS)
            hi = c1.time_input("Início", time(6, 0), step=UM_MINUTO)
            hf = c2.time_input("Fim", time(10, 0), step=UM_MINUTO)
            oi = c1.number_input("Odômetro início", min_value=0.0, step=1.0, format="%.0f", value=None)
            of = c2.number_input("Odômetro fim", min_value=0.0, step=1.0, format="%.0f", value=None)
            ganhos = c1.number_input("Ganhos corridas (R$)", min_value=0.0, step=0.01, format="%.2f")
            promo = c2.number_input("Promoções (R$)", min_value=0.0, step=0.01, format="%.2f")
            n = st.number_input("Corridas", min_value=0, step=1)
            obs = st.text_input("Observações")
            if st.form_submit_button("Salvar turno", type="primary", width="stretch"):
                if oi is not None and of is not None and of <= oi:
                    st.error("O odômetro de fim precisa ser maior que o de início.")
                else:
                    db.inserir(e, "turnos", {
                        "veiculo_id": veiculo_id, "data": d, "app": app, "hora_inicio": hi, "hora_fim": hf,
                        "odometro_inicio": oi, "odometro_fim": of, "ganhos_corridas": ganhos, "promocoes": promo,
                        "qtd_corridas": int(n), "observacoes": obs or None})
                    st.success("Turno salvo.")

    st.subheader("Últimos turnos")
    try:
        ult = consultar("select turno_id, data, app, horas, km, ganho_total, lucro, lucro_hora from gold.fct_turnos "
                        "order by data desc, hora_inicio desc limit 15")
    except Exception:
        ult = consultar("select id as turno_id, data, app, ganhos_corridas from raw.turnos order by data desc limit 15")
    for c in ("ganho_total", "lucro", "lucro_hora"):
        if c in ult:
            ult[c] = ult[c].map(brl)
    if "horas" in ult:
        ult["horas"] = ult["horas"].map(num)
    st.dataframe(ult, hide_index=True, width="stretch")


# --------------------------------------------------------- abastecimento ----
def pagina_abastecimento():
    st.title("⛽ Abastecimento")
    e = engine()
    veiculo_id = _escolher_veiculo("veiculo_abast")
    if veiculo_id is None:
        return
    v = veiculos()
    apelido = v.loc[v["id"] == veiculo_id, "apelido"].iloc[0]
    contas = consultar("select nome from raw.contas order by id")["nome"].tolist()
    with st.form("abastecer", clear_on_submit=True):
        c1, c2 = st.columns(2)
        d = c1.date_input("Data", date.today(), format="DD/MM/YYYY")
        h = c2.time_input("Hora", _agora(), step=UM_MINUTO)
        km = c1.number_input("Km rodados desde o último abastecimento", min_value=0.0, step=0.1)
        litros = c2.number_input("Litros", min_value=0.0, step=0.01)
        preco = c1.number_input("Preço por litro (R$)", min_value=0.0, step=0.01, value=3.95)
        valor = c2.number_input("Valor pago (R$) — vazio = litros × preço", min_value=0.0, step=0.01, value=None)
        cheio = st.toggle("Tanque cheio", value=True)
        conta = st.selectbox("Pago com", contas, index=1 if len(contas) > 1 else 0)
        if st.form_submit_button("Salvar", type="primary", width="stretch"):
            if not (km and litros and preco):
                st.error("Informe km rodados, litros e preço.")
            else:
                db.lancar_abastecimento(e, veiculo=apelido, data=d, hora=h, km_rodados=km, litros=litros,
                                        preco_litro=preco, valor_pago=valor, tanque_cheio=cheio, conta=conta)
                st.success("Abastecimento salvo (também entrou no livro-caixa).")
    try:
        ciclos = consultar("select data_fim, km, litros, valor, consumo_km_l, custo_km from silver.int_ciclos_tanque "
                           "order by data_fim desc limit 12")
    except Exception:
        return
    if not ciclos.empty:
        a, b = st.columns(2)
        a.metric("Consumo do último tanque", f"{num(ciclos['consumo_km_l'].iloc[0], 2)} km/L")
        b.metric("Combustível por km", brl(ciclos["custo_km"].iloc[0]))
        st.dataframe(ciclos, hide_index=True, width="stretch")


# ------------------------------------------------------------ lançamento ----
def pagina_lancamento():
    st.title("💸 Receita ou despesa")
    e = engine()
    st.caption("Tudo que entra ou sai de dinheiro: do seguro do carro à conta de luz. "
               "Abastecimentos e ganhos dos apps têm páginas próprias.")
    tipo = st.radio("Tipo", ["despesa", "receita"], horizontal=True, format_func=str.capitalize)
    cats = consultar("""select c.nome, c.rateio_sugerido, cc.nome as centro from raw.categorias c
                        join raw.centros_custo cc on cc.id = c.centro_custo_id where c.tipo = :t
                        order by cc.id, c.nome""", t=tipo)
    if tipo == "despesa":
        cats = cats[cats["nome"] != "Combustível"]
    rotulos = {f"{r.centro} · {r.nome}": r for r in cats.itertuples()}
    escolha = rotulos[st.selectbox("Categoria", list(rotulos))]
    contas = consultar("select nome from raw.contas order by id")["nome"].tolist()

    c1, c2 = st.columns(2)
    descricao = c1.text_input("Descrição", placeholder="Ex.: Seguro 2027, troca de óleo")
    valor = c2.number_input("Valor (R$)", min_value=0.0, step=0.01, format="%.2f")
    d = c1.date_input("Data do pagamento", date.today(), format="DD/MM/YYYY")
    conta = c2.selectbox("Conta", contas)
    previsto = st.toggle("É uma provisão (ainda não paguei, mas quero considerar no custo)", value=False,
                         help="Ex.: reserva para pneus. Entra na competência, não no caixa.")

    rateio = escolha.rateio_sugerido if tipo == "despesa" else "na_data"
    if tipo == "despesa":
        opcoes = [r for r in RATEIOS if r != "consumo"]
        rateio = st.selectbox("Como esse custo se distribui no tempo?", opcoes,
                              index=opcoes.index(rateio) if rateio in opcoes else 0, format_func=RATEIOS.get)
    ini = fim = vida = None
    if rateio == "periodo":
        c1, c2 = st.columns(2)
        ini = c1.date_input("Vale de", d, format="DD/MM/YYYY")
        fim = c2.date_input("Até", d + timedelta(days=364), format="DD/MM/YYYY")
    elif rateio == "por_km":
        vida = st.number_input("Vida útil (km)", min_value=0.0, step=1000.0, value=10_000.0)

    veic = veiculos()
    if st.button("Salvar lançamento", type="primary", width="stretch"):
        if not valor or not descricao:
            st.error("Informe descrição e valor.")
        elif rateio == "por_km" and veic.empty:
            st.error("Cadastre o veículo antes de lançar custos por km.")
        elif rateio == "periodo" and fim < ini:
            st.error("A data final precisa ser depois da inicial.")
        else:
            db.lancar(e, data=d, descricao=descricao, valor=valor, tipo=tipo, categoria=escolha.nome, conta=conta,
                      veiculo=veic["apelido"].iloc[0] if escolha.centro == "Carro" and not veic.empty else None,
                      status="previsto" if previsto else "realizado", rateio=rateio,
                      competencia_inicio=ini, competencia_fim=fim, vida_util_km=vida)
            st.success("Lançamento salvo.")

    st.subheader("Últimos lançamentos")
    ult = consultar("""select l.id, l.data, l.descricao, c.nome as categoria, l.valor, l.tipo, l.rateio, l.status
                       from raw.lancamentos l join raw.categorias c on c.id = l.categoria_id
                       order by l.id desc limit 20""")
    st.dataframe(ult.assign(valor=ult["valor"].map(brl)), hide_index=True, width="stretch")
