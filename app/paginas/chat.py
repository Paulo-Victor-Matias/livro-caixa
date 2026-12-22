"""Lançar rápido: escreva do seu jeito e o assistente pergunta só o que faltar."""
from __future__ import annotations

import streamlit as st
from comum import consultar, engine, veiculos

from livro_caixa import assistente, db, exclusao

EXEMPLOS = ("abasteci 150, 38 litros, rodei 350 km · paguei 250 de óleo · lanche 18 · gorjeta 10 · "
            "iniciar turno uber 52310 · encerrar turno 52420 ganhei 180 promo 20 e 14 corridas · "
            "excluir último abastecimento · apagar #L12")


def _dizer(papel: str, texto: str) -> None:
    st.session_state.chat.append({"papel": papel, "texto": texto})


def _contexto():
    cats = db.categorias(engine())
    abertos = consultar("select id, data, app, hora_inicio from raw.turnos where hora_fim is null order by id")
    return {
        "categorias": {r.nome: (r.tipo, r.rateio_sugerido) for r in cats.itertuples()},
        "contas": consultar("select nome from raw.contas order by id")["nome"].tolist(),
        "turnos_abertos": [(int(r.id), f"{r.data:%d/%m} · {r.app} · desde {r.hora_inicio:%H:%M}")
                           for r in abertos.itertuples()],
    }


def _candidatos(r) -> list[tuple[str, str]]:
    """Registros que podem ser o alvo da exclusão: o número pedido ou os 5 mais recentes do tipo."""
    if r.alvo:
        df = exclusao.buscar(engine(), referencia=r.alvo, limite=1)
        if not df.empty:
            return [(df["ref"].iloc[0], exclusao.rotulo(df.iloc[0]))]
    df = exclusao.buscar(engine(), tipo=r.alvo_tipo, texto=r.categoria, limite=5)
    return [(linha.ref, exclusao.rotulo(linha)) for linha in df.itertuples()]


def _novo(texto: str) -> None:
    r = assistente.interpretar(texto)
    st.session_state.rascunho = r
    msg = assistente.entendi(r)
    if msg:
        _dizer("assistant", msg)


def _responder(r, pergunta, valor, rotulo: str) -> None:
    _dizer("user", rotulo)
    erro = assistente.aplicar_resposta(r, pergunta.campo, valor)
    if erro:
        _dizer("assistant", erro)


def _cancelar() -> None:
    st.session_state.rascunho = None
    _dizer("assistant", "Cancelado. Pode mandar outro lançamento.")


def pagina(compacto: bool = False):
    if compacto:
        st.markdown("**💬 Lançar rápido** · escreva do seu jeito na caixa lá embaixo")
        st.caption(f"Ex.: {EXEMPLOS}")
    else:
        st.title("💬 Lançar rápido")
        st.caption(f"Escreva do seu jeito. Exemplos: {EXEMPLOS}")
    st.session_state.setdefault("chat", [])
    st.session_state.setdefault("rascunho", None)

    v = veiculos()
    veiculo = v["apelido"].iloc[0] if not v.empty else None
    ctx = _contexto()

    for m in st.session_state.chat[-12:]:
        with st.chat_message(m["papel"]):
            st.markdown(m["texto"])

    r = st.session_state.rascunho
    pergunta = None
    if r is not None:
        precisa_veiculo = r.intencao in ("abastecimento", "iniciar_turno") or r.vida_util_km is not None
        if precisa_veiculo and veiculo is None:
            with st.chat_message("assistant"):
                st.warning("Cadastre o carro em **Mais → Carro e ajustes** antes.")
            st.session_state.rascunho = None
            r = None
    if r is not None:
        if r.intencao == "excluir":
            ctx["candidatos"] = _candidatos(r)
        pergunta = assistente.proxima_pergunta(r, **ctx)
        with st.chat_message("assistant"):
            if pergunta is None:
                st.markdown("Confere?  \n" + assistente.resumo(r))
                c1, c2 = st.columns(2)
                rotulo_salvar = "🗑️ Excluir de vez" if r.intencao == "excluir" else "✅ Salvar"
                if c1.button(rotulo_salvar, type="primary", width="stretch", key="salvar"):
                    try:
                        _dizer("assistant", assistente.gravar(engine(), r, veiculo=veiculo))
                    except Exception as erro:  # noqa: BLE001 - mostra qualquer recusa do banco
                        _dizer("assistant", f"Não consegui salvar: {erro}")
                    st.session_state.rascunho = None
                    st.rerun()
                if c2.button("Cancelar", width="stretch", key="cancelar"):
                    _cancelar()
                    st.rerun()
            else:
                st.markdown(pergunta.texto)
                for i, (rotulo, valor) in enumerate(pergunta.opcoes):
                    if st.button(rotulo, key=f"op_{pergunta.campo}_{i}", width="stretch"):
                        _responder(r, pergunta, valor, rotulo)
                        st.rerun()
                if st.button("Cancelar", key="cancelar_pergunta"):
                    _cancelar()
                    st.rerun()
    elif not compacto:
        st.write("Ou toque em um atalho:")
        atalhos = [("⛽ Abasteci", "abastecimento"), ("💸 Gasto", "despesa"), ("💰 Ganho", "receita"),
                   ("🕒 Iniciar turno", "iniciar_turno"), ("🏁 Encerrar turno", "encerrar_turno"),
                   ("🗑️ Excluir um lançamento", "excluir")]
        for rotulo, intencao in atalhos:
            if st.button(rotulo, key=f"atalho_{intencao}", width="stretch"):
                _dizer("user", rotulo)
                st.session_state.rascunho = assistente.Rascunho(intencao=intencao)
                st.rerun()

    texto = st.chat_input("Escreva aqui, ex.: abasteci 150, 38 litros")
    if texto:
        _dizer("user", texto)
        if texto.strip().lower() in ("cancelar", "cancela", "sair"):
            _cancelar()
        elif r is not None and pergunta is not None and pergunta.aceita_texto:
            erro = assistente.aplicar_resposta(r, pergunta.campo, texto)
            if erro:
                _dizer("assistant", erro)
        elif r is not None and pergunta is not None:
            escolhida = next(((rot, val) for rot, val in pergunta.opcoes
                              if texto.strip().lower() in rot.lower()), None)
            if escolhida:
                assistente.aplicar_resposta(r, pergunta.campo, escolhida[1])
            else:
                _novo(texto)
        else:
            _novo(texto)
        st.rerun()
