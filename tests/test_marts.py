"""Regras de negócio verificadas nas views do dbt, com os dados fictícios."""
import pytest

from livro_caixa import db


def test_recomendacao_e_coerente(banco_exemplo):
    engine, _ = banco_exemplo
    r = db.consultar(engine, "select * from gold.mart_recomendacao").iloc[0]
    assert float(r.equilibrio_km) == pytest.approx(float(r.custo_km_total) / float(r.ocupacao))
    assert float(r.piso_km) < float(r.boa_km)
    assert 0 < float(r.ocupacao) <= 1 and r.ocupacao_medida
    assert r.melhor_categoria == "Prioridade"  # o gerador paga 18% a mais na Prioridade


def test_composicao_soma_o_custo_total(banco_exemplo):
    engine, _ = banco_exemplo
    total = db.consultar(engine, "select sum(r_por_km) as s from gold.mart_composicao_custo_km")["s"].iloc[0]
    r = db.consultar(engine, "select custo_km_total from gold.mart_recomendacao").iloc[0]
    assert float(total) == pytest.approx(float(r.custo_km_total))


def test_competencia_dilui_o_seguro_e_caixa_nao(banco_exemplo):
    engine, _ = banco_exemplo
    df = db.consultar(engine, """select regime, sum(valor) as v from gold.mart_resultado_mensal
                                 where categoria = 'Seguro' and mes <= current_date group by regime""").set_index("regime")["v"]
    # no caixa o seguro aparece inteiro no mês do pagamento; na competência, só os dias já cobertos até hoje
    assert float(df["Caixa"]) == pytest.approx(-2400)
    assert -2400 < float(df["Competência"]) < 0


def test_lucro_do_turno_fecha(banco_exemplo):
    engine, _ = banco_exemplo
    t = db.consultar(engine, "select * from gold.fct_turnos where tem_km limit 1").iloc[0]
    esperado = t.ganho_total - t.custo_combustivel - t.custo_desgaste - t.custo_fixo
    assert float(t.lucro) == pytest.approx(float(esperado))


def test_conferencia_zerada_com_dados_consistentes(banco_exemplo):
    engine, _ = banco_exemplo
    dif = db.consultar(engine, "select coalesce(sum(abs(diferenca)), 0) as d from gold.mart_conferencia")["d"].iloc[0]
    assert float(dif) == pytest.approx(0, abs=0.05)


def test_dias_trabalhados_bate_com_turnos(banco_exemplo):
    engine, _ = banco_exemplo
    r = db.consultar(engine, """
        select (select sum(ganho_total) from gold.mart_dias_trabalhados) as dias,
               (select sum(ganho_total) from gold.fct_turnos where encerrado) as turnos,
               (select count(*) from gold.mart_dias_trabalhados) as n,
               (select count(distinct data) from gold.fct_turnos where encerrado) as n_turnos""").iloc[0]
    assert float(r.dias) == pytest.approx(float(r.turnos)) and r.n == r.n_turnos
