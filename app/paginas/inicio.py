"""Hoje: o painel de bordo do motorista. Turno, quanto aceitar por km, números do dia e lançamento rápido."""
from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st
from comum import brl, consultar, ir, num

from livro_caixa import relogio
from paginas import chat


def _turno_aberto():
    t = consultar("""select id, data, app, hora_inicio, odometro_inicio from raw.turnos
                     where hora_fim is null order by data desc, hora_inicio desc limit 1""")
    return None if t.empty else t.iloc[0]


def _cartao_turno() -> None:
    t = _turno_aberto()
    with st.container(border=True):
        if t is None:
            st.markdown("⚪ **Nenhum turno aberto**")
            st.button("▶️ Iniciar turno", type="primary", width="stretch", key="ir_iniciar",
                      on_click=ir, args=("turno",))
            return
        inicio = datetime.combine(t["data"], t["hora_inicio"], tzinfo=relogio.fuso())
        minutos = max(int((relogio.agora() - inicio).total_seconds() // 60), 0)
        odo = f" · saiu com {num(t['odometro_inicio'], 0)} km" if pd.notna(t["odometro_inicio"]) else ""
        st.markdown(f"🟢 **Turno aberto** · {t['app']} · desde {t['hora_inicio']:%H:%M} "
                    f"(**{minutos // 60}h{minutos % 60:02d}**){odo}")
        st.button("🏁 Encerrar turno", type="primary", width="stretch", key="ir_encerrar",
                  on_click=ir, args=("turno",))


def _cartao_aceite() -> None:
    try:
        rec = consultar("select piso_km, boa_km, equilibrio_km, meta_ganho_hora from gold.mart_recomendacao")
    except Exception:  # views ainda não publicadas
        return
    if rec.empty or rec["piso_km"].iloc[0] is None:
        return
    r = rec.iloc[0]
    with st.container(border=True):
        st.markdown("**Vale aceitar a corrida?** (R$ por km, contando o km até o passageiro)")
        c = st.columns(3)
        c[0].metric("🔴 Recusar", brl(r.equilibrio_km), help="Abaixo disso você paga para rodar.")
        c[1].metric("🟡 Mínimo", brl(r.piso_km))
        c[2].metric("🟢 Boa", brl(r.boa_km))
        if r.meta_ganho_hora:
            st.caption(f"Para bater a sua meta de lucro, o ganho precisa ficar perto de {brl(r.meta_ganho_hora)} por hora.")


def _numeros() -> None:
    try:
        n = consultar("""select
              coalesce(sum(ganho_total) filter (where data = current_date), 0)                      as ganho_hoje,
              coalesce(sum(horas) filter (where data = current_date), 0)                            as horas_hoje,
              coalesce(sum(ganho_total) filter (where data >= date_trunc('week', current_date)), 0) as ganho_semana,
              sum(lucro) filter (where data >= date_trunc('week', current_date))                    as lucro_semana,
              sum(horas) filter (where data >= date_trunc('week', current_date) and tem_km)         as horas_km_semana,
              coalesce(sum(ganho_total) filter (where data >= date_trunc('month', current_date)), 0) as ganho_mes,
              sum(lucro) filter (where data >= date_trunc('month', current_date))                   as lucro_mes
            from gold.fct_turnos where encerrado""").iloc[0]
    except Exception:
        return
    c = st.columns(3)
    c[0].metric("Hoje", brl(n.ganho_hoje), f"{num(n.horas_hoje)} h" if n.horas_hoje else None, delta_color="off",
                delta_arrow="off")
    lucro_h = n.lucro_semana / n.horas_km_semana if n.lucro_semana is not None and n.horas_km_semana else None
    c[1].metric("Semana", brl(n.ganho_semana), f"lucro {brl(lucro_h)}/h" if lucro_h else None, delta_color="off",
                delta_arrow="off")
    c[2].metric("Mês", brl(n.ganho_mes), f"lucro {brl(n.lucro_mes)}" if n.lucro_mes is not None else None,
                delta_color="off", delta_arrow="off")


def _atalhos() -> None:
    c = st.columns(3)
    c[0].button("⛽ Abastecer", width="stretch", key="ir_abastecer", on_click=ir, args=("gastos",),
                kwargs={"sub_gastos": "abastecer"})
    c[1].button("💸 Despesa", width="stretch", key="ir_despesa", on_click=ir, args=("gastos",),
                kwargs={"sub_gastos": "despesa"})
    c[2].button("✏️ Corrigir", width="stretch", key="ir_corrigir", on_click=ir, args=("mais",),
                kwargs={"sub_mais": "corrigir"})


def pagina():
    st.markdown(f"#### {relogio.agora():%d/%m} · {['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom'][relogio.hoje().weekday()]}")
    _cartao_turno()
    _numeros()
    _cartao_aceite()
    _atalhos()
    st.divider()
    chat.pagina(compacto=True)
