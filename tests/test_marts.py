"""Regras de negócio verificadas nas views do dbt, com os dados fictícios."""
import pytest
from conftest import rodar_dbt

from livro_caixa import db, exemplo


def test_recomendacao_e_coerente(banco_exemplo):
    engine, _ = banco_exemplo
    r = db.consultar(engine, "select * from gold.mart_recomendacao").iloc[0]
    fator = float(r.ocupacao)
    assert float(r.recusar_km) == pytest.approx(float(r.custo_km_variavel) / fator)
    assert float(r.piso_km) == pytest.approx(float(r.custo_km_total) / fator)
    assert float(r.boa_km) == pytest.approx(float(r.piso_km) + float(r.margem_boa_km))
    meta_por_km = float(r.meta_lucro_hora) / (float(r.km_por_hora) * fator)
    assert float(r.boa_meta_km) == pytest.approx(float(r.piso_km) + meta_por_km)
    assert float(r.recusar_km) < float(r.piso_km) < float(r.boa_km)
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


def test_fixos_viram_custo_por_km_pelos_km_do_carro(banco_exemplo):
    """Seguro, IPVA e parcela: R$ por dia ÷ km que o carro roda por dia (pessoal + apps)."""
    engine, _ = banco_exemplo
    km = db.consultar(engine, "select * from silver.int_km_medias").iloc[0]
    itens = db.consultar(engine, "select * from silver.int_custo_km_itens where por_dia is not null")
    assert km.km_dia_medido and not itens.empty
    for item in itens.itertuples():
        assert float(item.r_por_km) == pytest.approx(float(item.por_dia) / float(km.km_dia_medio))
    parcela = itens[itens["componente"] == "Financiamento do carro"]
    assert len(parcela) == 1  # parcela do mês, sem contar duas vezes


def test_plano_de_manutencao_entra_no_custo_e_a_troca_nao_duplica(banco_exemplo):
    engine, _ = banco_exemplo
    itens = db.consultar(engine, "select * from gold.mart_composicao_custo_km")
    oleo = itens[itens["componente"] == "Óleo e filtro do motor"]
    assert len(oleo) == 1 and float(oleo["r_por_km"].iloc[0]) == pytest.approx(260 / 10_000)  # preço real da troca
    # a troca registrada entra no caixa, mas não vira um segundo custo por km
    assert not (itens["origem"] == "por_km").any()
    trocas = db.consultar(engine, """select count(*) as n from raw.lancamentos
                                     where rateio = 'plano' and plano_id is not null""")["n"]
    assert int(trocas.iloc[0]) == 1


def test_turno_sem_odometro_estima_km_pelas_horas(banco_exemplo):
    engine, _ = banco_exemplo
    r = db.consultar(engine, "select km_por_hora from silver.int_km_medias").iloc[0]
    t = db.consultar(engine, "select * from silver.int_turnos_km where encerrado and km is not null limit 1").iloc[0]
    assert float(t.km_usado) == float(t.km) and not t.km_estimado
    assert float(r.km_por_hora) > 0


def test_uso_do_carro_separa_apps_e_pessoal(banco_exemplo):
    engine, _ = banco_exemplo
    uso = db.consultar(engine, "select * from gold.mart_uso_carro where km_total is not null")
    assert not uso.empty
    assert ((uso["km_apps"] + uso["km_pessoal"]).astype(float) >= uso["km_total"].astype(float) - 0.01).all()
    assert ((uso["parte_apps"].astype(float) > 0) & (uso["parte_apps"].astype(float) < 1)).all()


def test_turno_misto_separa_uber_e_99_pelo_relatorio(banco_exemplo):
    engine, _ = banco_exemplo
    apps = db.consultar(engine, "select * from gold.fct_turno_apps")
    mistos = apps[apps["misto"]]
    assert set(mistos["app"]) == {"Uber", "99"}  # o exemplo tem corridas da Uber importadas em todos os dias
    assert (mistos["fonte"] == "relatorio_uber").all()
    assert mistos["horas"].isna().all()
    # a parte da Uber é a soma das corridas da Uber no horário do turno; a da 99, o resto
    uber = mistos[mistos["app"] == "Uber"].iloc[0]
    t = db.consultar(engine, "select * from raw.turnos where id = :i", i=int(uber.turno_id)).iloc[0]
    soma = db.consultar(engine, """select coalesce(sum(ganho), 0) as g, count(*) as n from raw.corridas
                                   where app = 'Uber' and (data + hora) between
                                     (cast(:d as date) + cast(:hi as time)) - interval '5 minutes'
                                     and (cast(:d as date) + cast(:hf as time)
                                          + case when cast(:hf as time) <= cast(:hi as time)
                                                 then interval '1 day' else interval '0' end)
                                     + interval '5 minutes'""",
                        d=t.data, hi=str(t.hora_inicio), hf=str(t.hora_fim)).iloc[0]
    noventa = mistos[(mistos["app"] == "99") & (mistos["turno_id"] == uber.turno_id)].iloc[0]
    assert float(noventa.ganhos) == pytest.approx(float(t.ganhos_corridas) - float(soma.g), abs=0.01)
    assert float(uber.ganhos) == float(soma.g)
    assert int(uber.corridas) == int(soma.n)
    unicos = apps[~apps["misto"]]
    assert (unicos["fonte"] == "turno_unico").all() and unicos["horas"].notna().all()


def test_turno_misto_usa_a_parte_da_99_informada(banco_vazio):
    engine, url = banco_vazio
    exemplo.carregar(engine, dias=10)
    t = db.consultar(engine, "select id, ganhos_corridas, qtd_corridas from raw.turnos where qtd_corridas >= 4 "
                              "and ganhos_corridas > 40 order by id limit 1").iloc[0]
    db.atualizar(engine, "turnos", int(t.id), {"app": "Uber + 99", "ganhos_99": 40.0, "corridas_99": 3,
                                                "promocoes_99": 0})
    assert rodar_dbt(url).returncode == 0
    linhas = db.consultar(engine, "select * from gold.fct_turno_apps where turno_id = :i", i=int(t.id)).set_index("app")
    assert (linhas["fonte"] == "informado").all()
    assert float(linhas.loc["99", "ganhos"]) == 40.0 and int(linhas.loc["99", "corridas"]) == 3
    assert float(linhas.loc["Uber", "ganhos"]) == round(float(t.ganhos_corridas) - 40.0, 2)
    assert int(linhas.loc["Uber", "corridas"]) == int(t.qtd_corridas) - 3


def test_relatorio_diario_fecha_com_turnos_e_ganhos_extras(banco_exemplo):
    engine, _ = banco_exemplo
    r = db.consultar(engine, "select sum(ganho_total) g, sum(lucro) l, sum(custo_combustivel) c, "
                             "sum(ganhos_uber + ganhos_99 + ganhos_sem_separacao) apps, sum(ganhos_corridas) corridas, "
                             "count(*) n, count(distinct data) d from gold.mart_relatorio_diario").iloc[0]
    t = db.consultar(engine, "select sum(ganho_total) g, sum(lucro) l, sum(custo_combustivel) c "
                             "from gold.fct_turnos where encerrado").iloc[0]
    extras = db.consultar(engine, "select coalesce(sum(valor), 0) v from silver.stg_lancamentos "
                                  "where tipo = 'receita' and status = 'realizado'")["v"].iloc[0]
    assert r.n == r.d  # um dia por linha
    assert float(r.g) == pytest.approx(float(t.g) + float(extras), abs=0.01)
    assert float(r.l) == pytest.approx(float(t.l) + float(extras), abs=0.01)
    assert float(r.c) == pytest.approx(float(t.c), abs=0.01)
    assert float(r["apps"]) == pytest.approx(float(r["corridas"]), abs=0.01)  # a divisão por app fecha com o total


def test_ganho_estimado_da_99_fecha_com_a_parte_da_99_do_turno(banco_vazio):
    from datetime import date, time

    engine, url = banco_vazio
    exemplo.carregar(engine, dias=5)
    tid = db.inserir(engine, "turnos", {"veiculo_id": 1, "data": date(2026, 12, 23), "app": "Uber + 99",
                                        "hora_inicio": time(6, 30), "hora_fim": time(9, 0),
                                        "ganhos_corridas": 100, "promocoes": 0, "qtd_corridas": 4,
                                        "ganhos_99": 17.50, "odometro_inicio": 90000, "odometro_fim": 90060})
    db.mesclar_corridas(engine, [
        {"data": date(2026, 12, 23), "hora": time(7, 7), "app": "99", "categoria": "99", "ganho": None, "km": 4.89,
         "minutos": 10.3, "valor_passageiro": 8.6, "origem": "99_baixar_dados", "chave_unica": "99|a"},
        {"data": date(2026, 12, 23), "hora": time(8, 7), "app": "99", "categoria": "99", "ganho": None, "km": 6.99,
         "minutos": 15.4, "valor_passageiro": 14.3, "origem": "99_baixar_dados", "chave_unica": "99|b"},
        {"data": date(2026, 11, 1), "hora": time(23, 0), "app": "99", "categoria": "99", "ganho": None, "km": 3,
         "minutos": 8, "valor_passageiro": 9, "origem": "99_baixar_dados", "chave_unica": "99|sem-turno"},
    ])
    assert rodar_dbt(url).returncode == 0
    c = db.consultar(engine, "select ganho, ganho_estimado, valor_passageiro from gold.fct_corridas "
                             "where app = '99' and turno_id = :t order by hora", t=tid)
    assert c["ganho_estimado"].all()
    assert float(c["ganho"].sum()) == pytest.approx(17.50, abs=0.02)
    assert float(c["ganho"].iloc[0]) == pytest.approx(17.50 * 8.6 / 22.9, abs=0.01)  # pela tarifa
    sem_turno = db.consultar(engine, "select count(*) n from gold.fct_corridas where data = '2026-11-01' "
                                     "and app = '99' and valor_passageiro = 9")["n"].iloc[0]
    assert sem_turno == 0  # sem turno, sem ganho: fica fora até o turno ser lançado


def test_conferencia_99_aponta_turno_que_nao_fecha(banco_vazio):
    from datetime import date, time

    engine, url = banco_vazio
    exemplo.carregar(engine, dias=3)

    def turno(dia, app, total, **extra):
        return db.inserir(engine, "turnos", {"veiculo_id": 1, "data": dia, "app": app, "hora_inicio": time(6, 30),
                                             "hora_fim": time(9, 0), "ganhos_corridas": total, "promocoes": 0,
                                             "qtd_corridas": 6, **extra})

    def corrida_99(dia, chave, valor):
        return {"data": dia, "hora": time(7, 30), "app": "99", "categoria": "99", "ganho": None, "km": 5,
                "minutos": 12, "valor_passageiro": valor, "origem": "99_baixar_dados", "chave_unica": chave}

    so_uber = turno(date(2026, 11, 2), "Uber", 80)
    zerada = turno(date(2026, 11, 3), "Uber + 99", 80, ganhos_99=0)
    demais = turno(date(2026, 11, 4), "Uber + 99", 80, ganhos_99=27)
    certo = turno(date(2026, 11, 5), "Uber + 99", 80, ganhos_99=15)
    db.mesclar_corridas(engine, [corrida_99(date(2026, 11, d), f"99|{d}", 19.10) for d in (2, 3, 4, 5)])
    assert rodar_dbt(url).returncode == 0
    sit = db.consultar(engine, "select turno_id, situacao from gold.mart_conferencia_99").set_index("turno_id")
    assert sit.loc[so_uber, "situacao"] == "turno_so_uber"
    assert sit.loc[zerada, "situacao"] == "parte_99_zerada"
    assert sit.loc[demais, "situacao"] == "parte_99_maior_que_tarifa"
    assert sit.loc[certo, "situacao"] == "ok"
    # só a do turno que fecha entra nas medidas por corrida, e as corridas da 99 vêm do arquivo
    ganhos = db.consultar(engine, "select turno_id, ganho from gold.fct_corridas where app = '99' "
                                  "and data between '2026-11-02' and '2026-11-05'")
    assert ganhos["turno_id"].tolist() == [certo] and float(ganhos["ganho"].iloc[0]) == 15.0
    n99 = db.consultar(engine, "select corridas from gold.fct_turno_apps where turno_id = :t and app = '99'",
                       t=demais)["corridas"].iloc[0]
    assert n99 == 1
