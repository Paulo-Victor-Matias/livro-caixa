from datetime import date

import pandas as pd
import pytest

from livro_caixa import projecao as pj


def _dias(lucros_hora, horas=5.0, com_km=True):
    linhas = []
    for i, lh in enumerate(lucros_hora):
        ganho = 40 * horas
        linhas.append({"data": date(2026, 12, 1 + i), "dia_semana": pj.DIAS_SEMANA[i % 7], "horas": horas,
                       "ganho_total": ganho, "tem_km": com_km, "km": 100 if com_km else None,
                       "custo_combustivel": ganho - lh * horas if com_km else None,
                       "custo_desgaste": 0.0 if com_km else None,
                       "lucro_operacional": lh * horas if com_km else None})
    return pd.DataFrame(linhas)


def test_historico_calcula_taxas():
    h = pj.historico(_dias([20, 25, 30]))
    assert h.dias == 3 and h.lucro_hora == pytest.approx(25) and h.ganho_hora == pytest.approx(40)
    assert h.custo_var_hora == pytest.approx(15) and h.custo_origem == "medido"


def test_sem_odometro_usa_proporcao_das_corridas():
    h = pj.historico(_dias([0, 0], com_km=False), proporcao_padrao=0.25)
    assert h.custo_origem == "estimado" and h.lucro_hora == pytest.approx(30)


def test_previsao_desconta_fixos_e_tem_faixa():
    h = pj.historico(_dias([20, 25, 30]))
    p = pj.prever(h, n_dias=10, horas_dia=5, fixos=100)
    assert p.lucro == pytest.approx(10 * 5 * 25 - 100)
    assert p.lucro_baixo < p.lucro < p.lucro_alto
    assert p.chance_de_passar(p.lucro) == pytest.approx(0.5)


def test_faixa_estreita_com_mais_historico():
    pouco = pj.prever(pj.historico(_dias([20, 30] * 2)), 20, 6, 0)
    muito = pj.prever(pj.historico(_dias([20, 30] * 15)), 20, 6, 0)
    assert (muito.lucro_alto - muito.lucro_baixo) < (pouco.lucro_alto - pouco.lucro_baixo)


def test_horas_para_meta_fecha_a_conta():
    h = pj.historico(_dias([25, 25, 25, 25]))  # sem variação
    t = pj.horas_para_meta(h, meta=4000, fixos_mes=500, opcoes_dias=[20, 25])
    assert t.loc[0, "horas_dia"] == pytest.approx(4500 / (20 * 25))
    assert t.loc[1, "horas_mes"] == pytest.approx(4500 / 25)


def test_com_folga_pede_mais_horas():
    h = pj.historico(_dias([15, 35, 20, 30, 25]))
    media = pj.horas_para_meta(h, 4000, 0, [22], chance=0.5).loc[0, "horas_dia"]
    folga = pj.horas_para_meta(h, 4000, 0, [22], chance=0.8)
    assert folga.loc[0, "horas_dia"] > media and folga.loc[0, "chance"] >= 0.8


def test_ritmo_semanal():
    d = _dias([25] * 3)
    assert pj.historico(d).dias_por_semana == 6.0  # pouco histórico
    d = pd.DataFrame({"data": pd.date_range("2026-11-01", periods=28, freq="D")})
    d = d[d["data"].dt.weekday < 4]  # 4 dias por semana durante 4 semanas
    base = _dias([25] * len(d))
    base["data"] = d["data"].dt.date.to_list()
    assert pj.historico(base).dias_por_semana == pytest.approx(4.0)


def test_dias_de_trabalho_respeita_dias_da_semana():
    # 18/12/2026 é sexta; até 31/12 (quinta), só sábados e domingos: 19, 20, 26, 27
    datas = pj.dias_de_trabalho(date(2026, 12, 18), date(2026, 12, 31), ["Sáb", "Dom"])
    assert [d.day for d in datas] == [19, 20, 26, 27]


def test_regressao_precisa_de_cinco_dias():
    assert pj.regressao_horas(_dias([25] * 4)) is None
    d = _dias([25] * 6)
    d["horas"] = [3, 4, 5, 6, 7, 8]
    d["ganho_total"] = d["horas"] * 40
    r = pj.regressao_horas(d)
    assert r["por_hora"] == pytest.approx(40) and r["r2"] == pytest.approx(1)
