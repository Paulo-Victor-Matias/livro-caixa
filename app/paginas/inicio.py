"""Hoje: o painel de bordo do motorista. Turno, quanto aceitar por km, números do dia e lançamento rápido."""
from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st
from comum import brl, consultar, engine, ir, num

from livro_caixa import db, relogio
from paginas import chat, custo_km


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
    rec = custo_km.recomendacao()
    if rec is not None:
        custo_km.faixas(rec, compacto=True)


def _alertas_manutencao() -> None:
    """Itens do plano perto da troca (pelo último odômetro conhecido)."""
    try:
        plano = consultar("""select item, vida_km, ultima_troca_odometro from raw.manutencao_plano
                             where ativo and vida_km is not null and ultima_troca_odometro is not null""")
    except Exception:
        return
    odo = db.odometro_atual(engine())
    if plano.empty or odo is None:
        return
    plano["faltam"] = plano["ultima_troca_odometro"].astype(float) + plano["vida_km"].astype(float) - odo
    perto = plano[plano["faltam"] < 1000].sort_values("faltam")
    for r in perto.itertuples():
        quando = f"passou {num(-r.faltam, 0)} km" if r.faltam < 0 else f"faltam {num(r.faltam, 0)} km"
        st.warning(f"🔧 **{r.item}**: {quando} para a troca.")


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
    botoes = [("⛽ Abastecer", "gastos", {"sub_gastos": "abastecer"}), ("💸 Despesa", "gastos", {"sub_gastos": "despesa"}),
              ("🔧 Manutenção", "gastos", {"sub_gastos": "manutencao"}), ("✏️ Corrigir", "mais", {"sub_mais": "corrigir"})]
    for linha in (botoes[:2], botoes[2:]):
        c = st.columns(2)
        for col, (rotulo, aba, sub) in zip(c, linha, strict=True):
            col.button(rotulo, width="stretch", key=f"ir_{sub[next(iter(sub))]}", on_click=ir, args=(aba,), kwargs=sub)


def pagina():
    st.markdown(f"#### {relogio.agora():%d/%m} · {['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom'][relogio.hoje().weekday()]}")
    _cartao_turno()
    _alertas_manutencao()
    _numeros()
    _cartao_aceite()
    _atalhos()
    st.divider()
    chat.pagina(compacto=True)
