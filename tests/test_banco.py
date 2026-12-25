from datetime import date, time

import pytest
from sqlalchemy.exc import IntegrityError

from livro_caixa import db


def _veiculo(engine):
    db.inserir(engine, "veiculos", {"apelido": "Carro", "valor_atual": 50000, "valor_residual": 40000,
                                    "anos_restantes": 4, "taxa_oportunidade_aa": 0.1})


def test_migrations_sao_idempotentes(banco_vazio):
    engine, _ = banco_vazio
    assert db.migrar(engine) == []
    assert len(db.parametros(engine)) >= 8


def test_lancamento_herda_centro_e_rateio_da_categoria(banco_vazio):
    engine, _ = banco_vazio
    _veiculo(engine)
    db.lancar(engine, data=date(2026, 1, 10), descricao="Seguro", valor=2400, tipo="despesa", categoria="Seguro",
              competencia_inicio=date(2026, 1, 10), competencia_fim=date(2027, 1, 9), veiculo="Carro")
    r = db.consultar(engine, """select l.rateio, cc.nome as centro from raw.lancamentos l
                                join raw.centros_custo cc on cc.id = l.centro_custo_id""").iloc[0]
    assert r.rateio == "periodo" and r.centro == "Carro"


def test_periodo_sem_datas_e_rejeitado_pelo_banco(banco_vazio):
    engine, _ = banco_vazio
    with pytest.raises(IntegrityError):
        db.lancar(engine, data=date(2026, 1, 10), descricao="Seguro", valor=2400, tipo="despesa", categoria="Seguro")


def test_abastecimento_grava_dinheiro_e_operacao_juntos(banco_vazio):
    engine, _ = banco_vazio
    _veiculo(engine)
    db.lancar_abastecimento(engine, veiculo="Carro", data=date(2026, 12, 3), hora=time(12, 42), km_rodados=350.5,
                            litros=37.44, preco_litro=3.95, valor_pago=147.89)
    r = db.consultar(engine, """select l.valor, l.rateio, a.km_rodados from raw.abastecimentos a
                                join raw.lancamentos l on l.id = a.lancamento_id""").iloc[0]
    assert float(r.valor) == 147.89 and r.rateio == "consumo" and float(r.km_rodados) == 350.5


def test_importar_abastecimentos_nao_duplica(banco_vazio):
    engine, _ = banco_vazio
    _veiculo(engine)
    regs = [{"data": date(2026, 12, 3), "hora": None, "km_rodados": 131.9, "litros": 42.28, "preco_litro": 3.95,
             "valor_pago": 166.99, "tanque_cheio": True, "chave_origem": "x1"}]
    assert db.importar_abastecimentos(engine, "Carro", regs) == (1, 0)
    assert db.importar_abastecimentos(engine, "Carro", regs) == (0, 1)


def test_csv_completa_corrida_que_veio_do_pdf(banco_vazio):
    engine, _ = banco_vazio
    base = {"data": date(2026, 1, 2), "hora": time(10, 6), "app": "Uber", "categoria": "Uber X", "ganho": 11.0,
            "valor_passageiro": None, "origem": "pdf_semanal", "chave_unica": "Uber|2026-01-02|10:06|11.00"}
    assert db.mesclar_corridas(engine, [{**base, "km": None, "minutos": None}]) == (1, 0)
    assert db.mesclar_corridas(engine, [{**base, "km": 9.31, "minutos": 13.1}]) == (0, 1)
    c = db.tabela(engine, "corridas")
    assert len(c) == 1 and float(c.iloc[0].km) == 9.31


def test_exclusao_busca_e_apaga_abastecimento_junto(banco_vazio):
    from datetime import date

    from livro_caixa import db, exclusao

    engine, _ = banco_vazio
    db.inserir(engine, "veiculos", {"apelido": "Carro"})
    db.lancar_abastecimento(engine, veiculo="Carro", data=date(2026, 12, 18), hora=None, km_rodados=350,
                            litros=37.5, preco_litro=4.0)
    db.lancar(engine, data=date(2026, 12, 18), descricao="Seguro anual", valor=2400, tipo="despesa",
              categoria="Seguro", competencia_inicio=date(2026, 12, 18), competencia_fim=date(2027, 12, 17))
    achados = exclusao.buscar(engine, tipo="Abastecimentos")
    assert len(achados) == 1 and achados["origem"].iloc[0] == "Abastecimento"
    assert len(exclusao.buscar(engine, texto="seguro")) == 1
    assert exclusao.excluir(engine, achados["ref"].tolist()) == 1
    assert db.tabela(engine, "abastecimentos").empty and len(db.tabela(engine, "lancamentos")) == 1
    assert exclusao.ler_referencia("#l12") == "L12" and exclusao.ler_referencia("45") == "L45"


def test_app_so_do_carro_sem_categorias_pessoais(banco_vazio):
    from livro_caixa import db

    engine, _ = banco_vazio
    nomes = set(db.categorias(engine)["nome"])
    assert {"Seguro", "Pneus", "Alimentação no turno", "Gorjetas", "Bônus e incentivos", "Outros ganhos"} <= nomes
    assert not nomes & {"Mercado", "Aluguel ou prestação", "Salário", "Lazer", "Escola dos filhos"}
    assert set(db.consultar(engine, "select nome from raw.centros_custo")["nome"]) == {"Carro"}


def test_criar_categoria_com_nome_livre(banco_vazio):
    from datetime import date

    from livro_caixa import db

    engine, _ = banco_vazio
    id_ = db.criar_categoria(engine, "  Uber   Shop ", "despesa")
    assert db.criar_categoria(engine, "uber shop", "despesa") == id_  # sem duplicar
    db.atualizar(engine, "categorias", id_, {"ativo": False})
    assert "Uber Shop" not in set(db.categorias(engine)["nome"])
    assert db.criar_categoria(engine, "Uber Shop", "despesa") == id_  # criar de novo reativa
    db.lancar(engine, data=date(2026, 12, 22), descricao="Kit", valor=32.9, tipo="despesa", categoria="Uber Shop")
    cats = db.categorias(engine, "despesa")
    assert cats["nome"].iloc[0] == "Uber Shop"  # a mais usada aparece primeiro
    with pytest.raises(ValueError):
        db.criar_categoria(engine, "   ", "despesa")


def test_registrar_troca_atualiza_o_plano_e_lanca_no_caixa(banco_vazio):
    from datetime import date

    from livro_caixa import db

    engine, _ = banco_vazio
    db.inserir(engine, "veiculos", {"apelido": "Carro"})
    oleo = int(db.consultar(engine, "select id from raw.manutencao_plano where item like 'Óleo%'")["id"].iloc[0])
    id_ = db.registrar_troca(engine, oleo, data=date(2026, 12, 22), valor=280, odometro=60_120, vida_km=8_000,
                             veiculo="Carro")
    p = db.consultar(engine, "select * from raw.manutencao_plano where id = :i", i=oleo).iloc[0]
    assert (float(p.preco), float(p.vida_km), float(p.ultima_troca_odometro)) == (280, 8000, 60120)
    lanc = db.consultar(engine, "select * from raw.lancamentos where id = :i", i=id_).iloc[0]
    assert (lanc.rateio, int(lanc.plano_id), float(lanc.valor)) == ("plano", oleo, 280)
    assert db.odometro_atual(engine) == 60120


def test_categorias_sabem_quanto_tempo_duram(banco_vazio):
    from livro_caixa import db

    engine, _ = banco_vazio
    c = db.categorias(engine).set_index("nome")
    assert c.loc["Financiamento do carro", "rateio_sugerido"] == "periodo"
    assert float(c.loc["Financiamento do carro", "duracao_meses"]) == 1
    assert float(c.loc["IPVA e licenciamento", "duracao_meses"]) == 12
    assert c.loc["Pneus", "rateio_sugerido"] == "plano"
    assert db.parametros(engine)["incluir_custos_economicos"] == 0  # visão caixa


def _corrida(hora, ganho, origem, chave, km=None):
    return {"data": date(2026, 12, 23), "hora": hora, "app": "Uber", "categoria": "Uber X", "ganho": ganho,
            "km": km, "minutos": None, "valor_passageiro": None, "origem": origem, "chave_unica": chave}


def test_mesma_corrida_pelo_pdf_e_pelo_csv_com_horas_diferentes_fica_uma_so(banco_vazio):
    engine, _ = banco_vazio
    # PDF primeiro (hora do evento), CSV depois (hora da atividade, com km): o CSV assume a linha
    assert db.mesclar_corridas(engine, [_corrida(time(7, 40), 8.30, "pdf_semanal", "pdf|1")]) == (1, 0)
    assert db.mesclar_corridas(engine, [_corrida(time(7, 12), 8.30, "csv", "csv|1", km=4.9)]) == (0, 1)
    c = db.tabela(engine, "corridas")
    assert len(c) == 1 and c.iloc[0].origem == "csv" and float(c.iloc[0].km) == 4.9
    # e o PDF importado de novo depois do CSV não duplica
    assert db.mesclar_corridas(engine, [_corrida(time(7, 40), 8.30, "pdf_semanal", "pdf|1")]) == (0, 1)
    assert len(db.tabela(engine, "corridas")) == 1


def test_corridas_diferentes_com_o_mesmo_valor_continuam_separadas(banco_vazio):
    engine, _ = banco_vazio
    db.mesclar_corridas(engine, [_corrida(time(7, 12), 8.30, "csv", "csv|1"),
                                 _corrida(time(7, 50), 8.30, "csv", "csv|2"),   # mesma origem: não casa
                                 _corrida(time(12, 0), 8.30, "pdf_semanal", "pdf|9")])  # longe demais
    assert len(db.tabela(engine, "corridas")) == 3


def test_migracao_007_descarta_transferencia_e_repetidas_sem_perder_nada(banco_vazio):
    from sqlalchemy import text

    engine, _ = banco_vazio
    with engine.begin() as conn:  # dados como ficaram com o importador antigo
        for hora, ganho, cat, origem, chave in [
            ("04:16", 548.72, "Transferido para a conta bancária", "pdf_semanal", "t1"),
            ("07:12", 8.30, "Uber X", "csv", "c1"), ("07:40", 8.30, "Uber X", "pdf_semanal", "p1"),
            ("09:00", 15.00, "Uber X", "pdf_semanal", "p2"),  # só no PDF: fica
        ]:
            conn.execute(text("insert into raw.corridas (data, hora, app, categoria, ganho, origem, chave_unica) "
                              "values ('2026-12-23', :h, 'Uber', :c, :g, :o, :k)"),
                         {"h": hora, "c": cat, "g": ganho, "o": origem, "k": chave})
        conn.exec_driver_sql(db.MIGRATIONS.joinpath("007_limpa_corridas_pdf.sql").read_text(encoding="utf-8"))
    ficaram = sorted(db.tabela(engine, "corridas")["chave_unica"])
    assert ficaram == ["c1", "p2"]
    fora = db.consultar(engine, "select chave_unica, motivo from raw.corridas_descartadas order by chave_unica")
    assert fora["chave_unica"].tolist() == ["p1", "t1"]
    assert "transferencia" in fora["motivo"].iloc[1]
