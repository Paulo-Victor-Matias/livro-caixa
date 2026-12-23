"""Lançamentos do motorista: turno, abastecimento, despesas do carro e ganhos extras."""
from __future__ import annotations

from datetime import time, timedelta

import pandas as pd
import streamlit as st
from comum import APPS, brl, consultar, engine, fragmento, ir, num, veiculos

from livro_caixa import db, relogio

UM_MINUTO = timedelta(minutes=1)

def _agora() -> time:
    return relogio.hora_atual()


def _escolher_veiculo(chave: str) -> int | None:
    v = veiculos()
    if v.empty:
        st.warning("Cadastre o carro em **Mais → Carro e ajustes** primeiro.")
        return None
    if len(v) == 1:
        return int(v["id"].iloc[0])
    nomes = dict(zip(v["apelido"], v["id"], strict=True))
    return int(nomes[st.selectbox("Veículo", list(nomes), key=chave)])


# ---------------------------------------------------------------- turno -----
MISTO = "Uber + 99"


def _campos_99(aberto: bool = False) -> tuple[float | None, float | None, int | None]:
    """Parte da 99 num turno Uber + 99 (opcional). Vazio = o app calcula pelo relatório da Uber."""
    with st.expander("Separar Uber e 99 (opcional)", expanded=aberto):
        st.caption("Só para turno **Uber + 99**. Pode deixar vazio: quando você importar o relatório da Uber, "
                   "o app calcula a 99 pela diferença do total.")
        c1, c2, c3 = st.columns(3)
        g = c1.number_input("Ganhos 99", min_value=0.0, step=0.01, format="%.2f", value=None)
        p = c2.number_input("Promo 99", min_value=0.0, step=0.01, format="%.2f", value=None)
        n = c3.number_input("Corridas 99", min_value=0, step=1, value=None)
    return g, p, n


def _validar_99(app: str, ganhos: float, promo: float, n: int, g99, p99, n99) -> tuple[dict, str | None]:
    """Valores da parte da 99 para gravar (vazio se o turno não é misto) ou a mensagem de erro."""
    if app != MISTO or (g99 is None and p99 is None and n99 is None):
        return {}, None
    if g99 is not None and g99 > ganhos:
        return {}, "Os ganhos da 99 não podem passar do total das corridas."
    if p99 is not None and p99 > promo:
        return {}, "As promoções da 99 não podem passar do total de promoções."
    if n99 is not None and n99 > n:
        return {}, "As corridas da 99 não podem passar do total de corridas."
    return {"ganhos_99": g99, "promocoes_99": p99, "corridas_99": None if n99 is None else int(n99)}, None


@fragmento
def pagina_turno():
    st.title("🕒 Turno")
    e = engine()
    veiculo_id = _escolher_veiculo("veiculo_turno")
    if veiculo_id is None:
        return
    abertos = consultar("select * from raw.turnos where hora_fim is null order by data desc, hora_inicio desc")
    if st.session_state.get("modo_turno_aberto") != (not abertos.empty):  # abre na ação que faz sentido agora
        st.session_state["modo_turno"] = "Encerrar turno" if not abertos.empty else "Iniciar turno"
        st.session_state["modo_turno_aberto"] = not abertos.empty
    modo = st.segmented_control("O que você quer fazer?", ["Iniciar turno", "Encerrar turno", "Turno completo"],
                                key="modo_turno", required=True, width="stretch", label_visibility="collapsed")
    ultimo_odo = consultar("select max(greatest(odometro_inicio, odometro_fim)) as km from raw.turnos")["km"].iloc[0]
    ultimo_odo = float(ultimo_odo) if pd.notna(ultimo_odo) else None
    ultimo_app = consultar("select app from raw.turnos order by id desc limit 1")["app"]
    ultimo_app = ultimo_app.iloc[0] if not ultimo_app.empty else MISTO

    if modo == "Iniciar turno":
        with st.form("iniciar", clear_on_submit=True, enter_to_submit=False):
            d = st.date_input("Data", relogio.hoje(), format="DD/MM/YYYY")
            app = st.segmented_control("App", APPS, default=ultimo_app, required=True, width="stretch")
            h = st.time_input("Hora de início", _agora(), step=UM_MINUTO)
            odo = st.number_input("Odômetro de início (km)", min_value=0.0, step=1.0, format="%.0f", value=ultimo_odo,
                                  help="Já vem com o último odômetro anotado. Confira no painel do carro.")
            if st.form_submit_button("▶️ Iniciar", type="primary", width="stretch"):
                db.inserir(e, "turnos", {"veiculo_id": veiculo_id, "data": d, "app": app or ultimo_app, "hora_inicio": h,
                                         "odometro_inicio": odo})
                st.success("Turno iniciado. Bom trabalho!")

    elif modo == "Encerrar turno":
        if abertos.empty:
            st.info("Nenhum turno aberto.")
        else:
            opcoes = {f"{r.data:%d/%m} · {r.app} · desde {r.hora_inicio:%H:%M}": int(r.id) for r in abertos.itertuples()}
            tem_misto = (abertos["app"] == MISTO).any()
            with st.form("encerrar", clear_on_submit=True, enter_to_submit=False):
                if len(opcoes) > 1:
                    escolha = st.selectbox("Turno aberto", list(opcoes))
                else:
                    escolha = next(iter(opcoes))
                    st.markdown(f"**{escolha}**")
                c1, c2 = st.columns(2)
                h = c1.time_input("Hora de fim", _agora(), step=UM_MINUTO)
                odo = c2.number_input("Odômetro de fim", min_value=0.0, step=1.0, format="%.0f", value=None)
                ganhos = c1.number_input("Ganhos das corridas (R$)", min_value=0.0, step=0.01, format="%.2f")
                promo = c2.number_input("Promoções e bônus (R$)", min_value=0.0, step=0.01, format="%.2f")
                n = c1.number_input("Corridas", min_value=0, step=1)
                obs = c2.text_input("Observações")
                g99, p99, n99 = _campos_99() if tem_misto else (None, None, None)
                if st.form_submit_button("🏁 Encerrar", type="primary", width="stretch"):
                    turno = abertos.set_index("id").loc[opcoes[escolha]]
                    parte_99, erro = _validar_99(turno["app"], ganhos, promo, n, g99, p99, n99)
                    if odo is not None and pd.notna(turno["odometro_inicio"]) and odo <= turno["odometro_inicio"]:
                        st.error(f"O odômetro de fim precisa ser maior que o de início ({num(turno['odometro_inicio'], 0)}).")
                    elif erro:
                        st.error(erro)
                    else:
                        db.atualizar(e, "turnos", opcoes[escolha], {
                            "hora_fim": h, "odometro_fim": odo, "ganhos_corridas": ganhos, "promocoes": promo,
                            "qtd_corridas": int(n), "observacoes": obs or None, **parte_99})
                        st.success("Turno encerrado.")

    else:
        with st.form("completo", clear_on_submit=True, enter_to_submit=False):
            c1, c2 = st.columns(2)
            d = c1.date_input("Data", relogio.hoje(), format="DD/MM/YYYY")
            app = c2.selectbox("App", APPS, index=APPS.index(ultimo_app))
            hi = c1.time_input("Início", time(6, 0), step=UM_MINUTO)
            hf = c2.time_input("Fim", time(10, 0), step=UM_MINUTO)
            oi = c1.number_input("Odômetro início", min_value=0.0, step=1.0, format="%.0f", value=None)
            of = c2.number_input("Odômetro fim", min_value=0.0, step=1.0, format="%.0f", value=None)
            ganhos = c1.number_input("Ganhos corridas (R$)", min_value=0.0, step=0.01, format="%.2f")
            promo = c2.number_input("Promoções (R$)", min_value=0.0, step=0.01, format="%.2f")
            n = c1.number_input("Corridas", min_value=0, step=1)
            obs = c2.text_input("Observações")
            g99, p99, n99 = _campos_99()
            if st.form_submit_button("Salvar turno", type="primary", width="stretch"):
                parte_99, erro = _validar_99(app, ganhos, promo, n, g99, p99, n99)
                if oi is not None and of is not None and of <= oi:
                    st.error("O odômetro de fim precisa ser maior que o de início.")
                elif erro:
                    st.error(erro)
                else:
                    db.inserir(e, "turnos", {
                        "veiculo_id": veiculo_id, "data": d, "app": app, "hora_inicio": hi, "hora_fim": hf,
                        "odometro_inicio": oi, "odometro_fim": of, "ganhos_corridas": ganhos, "promocoes": promo,
                        "qtd_corridas": int(n), "observacoes": obs or None, **parte_99})
                    st.success("Turno salvo.")

    st.subheader("Últimos turnos")
    try:
        ult = consultar("""select 'T' || turno_id as "Nº", data, app as "App", horas, km, ganho_total, lucro_hora
                           from gold.fct_turnos order by data desc, hora_inicio desc limit 15""")
    except Exception:
        ult = consultar("""select 'T' || id as "Nº", data, app as "App", null::numeric as horas, null::numeric as km,
                                  ganhos_corridas + promocoes as ganho_total, null::numeric as lucro_hora
                           from raw.turnos order by data desc limit 15""")
    st.dataframe(pd.DataFrame({
        "Nº": ult["Nº"], "Data": ult["data"].map(lambda d: d.strftime("%d/%m")), "App": ult["App"],
        "Horas": ult["horas"].map(num), "Km": ult["km"].map(lambda v: num(v, 0)), "Ganho": ult["ganho_total"].map(brl),
        "Lucro/h": ult["lucro_hora"].map(brl)}), hide_index=True, width="stretch")


# --------------------------------------------------------- abastecimento ----
@fragmento
def pagina_abastecimento():
    st.title("⛽ Abastecimento")
    e = engine()
    veiculo_id = _escolher_veiculo("veiculo_abast")
    if veiculo_id is None:
        return
    v = veiculos()
    apelido = v.loc[v["id"] == veiculo_id, "apelido"].iloc[0]
    contas = consultar("select nome from raw.contas order by id")["nome"].tolist()
    with st.form("abastecer", clear_on_submit=True, enter_to_submit=False):
        c1, c2 = st.columns(2)
        d = c1.date_input("Data", relogio.hoje(), format="DD/MM/YYYY")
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
NOVA = "➕ Criar categoria nova"
DURACOES = {"na_data": "Entra de uma vez (lanche, multa, conserto)", "1": "1 mês (parcela, plano, lavagem mensal)",
            "3": "3 meses", "6": "6 meses", "12": "12 meses (seguro, IPVA, acessórios)", "24": "24 meses (celular)",
            "36": "36 meses", "outro": "Outro período (escolher as datas)"}


def _somar_meses(d, meses: int):
    ano, mes = divmod(d.month - 1 + meses, 12)
    from calendar import monthrange
    return d.replace(year=d.year + ano, month=mes + 1, day=min(d.day, monthrange(d.year + ano, mes + 1)[1]))
GRUPOS_DESPESA = ["Manutenção e pneus", "Seguro e documentos", "Financiamento", "Outros do carro"]


@fragmento
def pagina_gasto(tipo: str = "despesa"):
    """Despesa do carro ou ganho extra. Abastecimento e ganhos das corridas têm telas próprias.

    Só a categoria e a duração ficam fora do formulário (mudam o que aparece embaixo). O resto só
    é enviado no botão Salvar, e a tela não recarrega a cada campo.
    """
    e = engine()
    despesa = tipo == "despesa"
    st.title("💸 Despesa do carro" if despesa else "💰 Ganho extra")
    st.caption("Óleo, pneu, seguro, lavagem, lanche no turno... Abastecimento tem a aba própria."
               if despesa else "Gorjeta, bônus fora do turno, venda de algo do carro. "
                               "Os ganhos das corridas entram ao encerrar o turno.")
    cats = db.categorias(e, tipo)
    if despesa:
        cats = cats[cats["nome"] != "Combustível"]
    por_nome = {r.nome: r for r in cats.itertuples()}
    escolha = st.selectbox("Categoria", [*por_nome, NOVA], key=f"cat_{tipo}")
    cat = por_nome.get(escolha)
    contas = consultar("select nome from raw.contas order by id")["nome"].tolist()

    duracao, plano = "na_data", False
    if despesa and cat is not None and cat.rateio_sugerido == "plano":
        plano = True
        st.info("Troca de óleo, pneus, freios... o custo por km dessas peças já vem do **plano de manutenção**. "
                "Aqui o valor entra só no caixa. Para atualizar o preço e o odômetro da troca, use a aba "
                "**🔧 Manutenção**.")
        st.button("Registrar pela Manutenção", key="ir_manutencao_gasto", on_click=ir, args=("gastos",),
                  kwargs={"sub_gastos": "manutencao"})
    elif despesa:
        sugerido = ("na_data" if cat is None or cat.rateio_sugerido != "periodo"
                    else str(int(cat.duracao_meses)) if pd.notna(cat.duracao_meses) else "12")
        opcoes = list(DURACOES)
        duracao = st.selectbox("Quanto tempo isso dura?", opcoes,
                               index=opcoes.index(sugerido) if sugerido in opcoes else 0,
                               format_func=DURACOES.get, key=f"duracao_{escolha}",
                               help="O valor é diluído nesse tempo e entra no custo por km conforme o carro roda.")

    with st.form(f"form_{tipo}", clear_on_submit=True, enter_to_submit=False):
        nova_nome = nova_grupo = None
        if escolha == NOVA:
            c1, c2 = st.columns(2)
            nova_nome = c1.text_input("Nome da categoria", placeholder="Ex.: Uber Shop, Capa de banco, Seguro APP",
                                      key=f"nova_{tipo}")
            if despesa:
                nova_grupo = c2.selectbox("Entra em qual grupo?", GRUPOS_DESPESA, index=3, key=f"grupo_{tipo}")
        c1, c2 = st.columns(2)
        valor = c1.number_input("Valor (R$)", min_value=0.0, step=0.01, format="%.2f", key=f"valor_{tipo}")
        d = c2.date_input("Data", relogio.hoje(), format="DD/MM/YYYY", key=f"data_{tipo}")
        descricao = c1.text_input("Descrição (opcional)", placeholder="Ex.: troca de óleo 5W30", key=f"desc_{tipo}")
        conta = c2.selectbox("Pago com" if despesa else "Recebido em", contas, key=f"conta_{tipo}")
        ini = fim = None
        if duracao == "outro":
            c1, c2 = st.columns(2)
            ini = c1.date_input("Vale de", relogio.hoje(), format="DD/MM/YYYY", key="ini_gasto")
            fim = c2.date_input("Até", relogio.hoje() + timedelta(days=364), format="DD/MM/YYYY", key="fim_gasto")
        previsto = False
        if despesa and not plano:
            previsto = st.toggle("É uma reserva (ainda não paguei, mas quero contar no custo)", value=False,
                                 help="Ex.: guardar para o IPVA do ano que vem. Entra no custo, não no caixa.",
                                 key="previsto_gasto")
        salvar = st.form_submit_button("Salvar", type="primary", width="stretch", key=f"salvar_{tipo}")

    if salvar:
        rateio = "plano" if plano else "na_data" if duracao == "na_data" else "periodo"
        if duracao not in ("na_data", "outro"):
            ini = d
            fim = _somar_meses(d, int(duracao)) - timedelta(days=1)
        veic = veiculos()
        if not valor:
            st.error("Informe o valor.")
        elif escolha == NOVA and not (nova_nome or "").strip():
            st.error("Dê um nome para a categoria nova.")
        elif rateio == "periodo" and fim < ini:
            st.error("A data final precisa ser depois da inicial.")
        else:
            categoria = escolha
            if escolha == NOVA:
                db.criar_categoria(e, nova_nome, tipo, rateio=rateio, grupo=nova_grupo)
                categoria = db.consultar(e, "select nome from raw.categorias where lower(nome) = lower(:n) "
                                            "and tipo = :t", n=" ".join(nova_nome.split()), t=tipo)["nome"].iloc[0]
            id_ = db.lancar(e, data=d, descricao=(descricao or categoria).strip(), valor=valor, tipo=tipo,
                            categoria=categoria, conta=conta,
                            veiculo=veic["apelido"].iloc[0] if not veic.empty else None,
                            status="previsto" if previsto else "realizado", rateio=rateio,
                            competencia_inicio=ini, competencia_fim=fim)
            extra = (f" Vale de {ini:%d/%m/%Y} a {fim:%d/%m/%Y}: {brl(valor / ((fim - ini).days + 1))} por dia."
                     if rateio == "periodo" else "")
            st.success(f"Salvo (#L{id_}) em {categoria}.{extra}")

    st.subheader("Últimos lançamentos")
    ult = consultar("""select 'L' || l.id as "Nº", l.data as "Data", c.nome as "Categoria", l.descricao as "Descrição",
                              l.valor as "Valor" from raw.lancamentos l join raw.categorias c on c.id = l.categoria_id
                       where l.tipo = :t and c.ativo and c.nome <> 'Combustível'
                       order by l.id desc limit 15""", t=tipo)
    ult["Data"] = ult["Data"].map(lambda x: x.strftime("%d/%m"))
    st.dataframe(ult.assign(Valor=ult["Valor"].map(brl)), hide_index=True, width="stretch")
