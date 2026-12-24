from datetime import time
from pathlib import Path

import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


@pytest.fixture(autouse=True)
def limpar_cache():
    """A conexão fica em cache no processo; cada teste precisa da do seu próprio banco."""
    st.cache_resource.clear()
    st.cache_data.clear()
    yield
    st.cache_resource.clear()


SUBABAS = {"gastos": ("sub_gastos", ["abastecer", "despesa", "ganho"]),
           "painel": ("sub_painel", ["desempenho", "apps", "custos", "metas", "mes"]),
           "mais": ("sub_mais", ["corrigir", "importar", "ajustes"])}


def abrir(at, aba: str, sub: str | None = None):
    """Toca na aba (e na sub-aba) como no celular."""
    at.segmented_control(key="aba").set_value(aba).run()
    if sub:
        at.segmented_control(key=SUBABAS[aba][0]).set_value(sub).run()
    return at


def tem_menu(at) -> bool:
    return any(s.key == "aba" for s in at.segmented_control)


def test_todas_as_paginas_abrem(banco_exemplo, monkeypatch):
    _, url = banco_exemplo
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    at = AppTest.from_file(APP, default_timeout=90).run()
    assert not at.exception
    assert tem_menu(at) and "Iniciar turno" in " ".join(b.label for b in at.button)
    for aba in ("hoje", "turno", "gastos", "painel", "mais"):
        for sub in SUBABAS.get(aba, (None, [None]))[1]:
            abrir(at, aba, sub)
            assert not at.exception, f"erro em {aba}/{sub}: {at.exception}"


def test_painel_mostra_recomendacao(banco_exemplo, monkeypatch):
    _, url = banco_exemplo
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    at = AppTest.from_file(APP, default_timeout=90).run()
    abrir(at, "painel", "desempenho")
    rotulos = [m.label for m in at.metric]
    assert {"🔴 Recusar", "🟡 Mínimo", "🟢 Boa", "Lucro por hora"} <= set(rotulos)


def test_app_pede_senha_e_mantem_conectado(banco_vazio, monkeypatch):
    from livro_caixa import acesso

    _, url = banco_vazio
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    monkeypatch.setenv("APP_PASSWORD", "segredo")
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert at.text_input[0].label == "Senha" and not tem_menu(at)
    at.text_input[0].input("errada")
    at.button[0].click().run()
    assert not tem_menu(at) and at.error
    at.text_input[0].input("segredo")
    at.button[0].click().run()
    assert tem_menu(at)
    passe = at.query_params["acesso"]
    assert acesso.passe_valido(passe, "segredo")

    # recarregar a página = sessão nova com o mesmo endereço: entra direto
    recarregado = AppTest.from_file(APP, default_timeout=60)
    recarregado.query_params["acesso"] = passe
    recarregado.run()
    assert tem_menu(recarregado) and not recarregado.text_input

    # passe de outra senha não entra
    falso = AppTest.from_file(APP, default_timeout=60)
    falso.query_params["acesso"] = acesso.criar_passe("outra")
    falso.run()
    assert not tem_menu(falso)


def _app_com_veiculo(banco_vazio, monkeypatch):
    from livro_caixa import db

    engine, url = banco_vazio
    db.inserir(engine, "veiculos", {"apelido": "Carro"})
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    return engine, AppTest.from_file(APP, default_timeout=60).run()


def test_chat_abastecimento_numa_frase(banco_vazio, monkeypatch):
    from livro_caixa import db

    engine, at = _app_com_veiculo(banco_vazio, monkeypatch)
    at.chat_input[0].set_value("abasteci 150 reais, 37,5 litros, rodei 350 km, tanque cheio").run()
    assert any("Abastecimento" in m.value for m in at.markdown)
    at.button(key="op_conta_1").click().run()          # Cartão de crédito
    at.button(key="salvar").click().run()
    r = db.consultar(engine, """select l.valor, ct.nome as conta, a.litros from raw.abastecimentos a
                                join raw.lancamentos l on l.id = a.lancamento_id
                                join raw.contas ct on ct.id = l.conta_id""").iloc[0]
    assert (float(r.valor), r.conta, float(r.litros)) == (150.0, "Cartão de crédito", 37.5)


def test_chat_seguro_dividido_em_12_meses(banco_vazio, monkeypatch):
    from livro_caixa import db

    engine, at = _app_com_veiculo(banco_vazio, monkeypatch)
    at.chat_input[0].set_value("seguro 2400").run()
    at.button(key="op_competencia_1").click().run()    # 12 meses a partir de hoje
    at.button(key="op_conta_0").click().run()
    at.button(key="salvar").click().run()
    r = db.consultar(engine, "select valor, rateio, competencia_fim - competencia_inicio as dias, veiculo_id "
                             "from raw.lancamentos").iloc[0]
    assert (float(r.valor), r.rateio, int(r.dias), int(r.veiculo_id)) == (2400.0, "periodo", 364, 1)


def test_chat_turno_inicia_e_encerra(banco_vazio, monkeypatch):
    from livro_caixa import db

    engine, at = _app_com_veiculo(banco_vazio, monkeypatch)
    at.chat_input[0].set_value("iniciar turno uber 52310").run()
    at.button(key="salvar").click().run()
    at.chat_input[0].set_value("encerrar turno 52420 ganhei 180,50 sem promo").run()
    at.button(key="op_promocoes_0").click().run()      # Não teve
    at.chat_input[0].set_value("14").run()             # corridas
    at.button(key="salvar").click().run()
    t = db.tabela(engine, "turnos").iloc[0]
    assert (float(t.odometro_inicio), float(t.odometro_fim), float(t.ganhos_corridas), int(t.qtd_corridas)) == \
        (52310, 52420, 180.5, 14)


def test_chat_exclui_ultimo_abastecimento(banco_vazio, monkeypatch):
    from livro_caixa import db

    engine, at = _app_com_veiculo(banco_vazio, monkeypatch)
    at.chat_input[0].set_value("abasteci 150 reais, 37,5 litros, rodei 350 km, tanque cheio").run()
    at.button(key="op_conta_0").click().run()
    at.button(key="salvar").click().run()
    assert any("#L" in m.value for m in at.markdown)
    at.chat_input[0].set_value("excluir último abastecimento").run()
    assert at.button(key="op_alvo_0").label.startswith("⛽")
    at.button(key="op_alvo_0").click().run()
    at.button(key="salvar").click().run()
    assert db.tabela(engine, "lancamentos").empty and db.tabela(engine, "abastecimentos").empty


def test_buscar_e_excluir_pela_pagina(banco_vazio, monkeypatch):
    from livro_caixa import db

    engine, at = _app_com_veiculo(banco_vazio, monkeypatch)
    from datetime import date
    db.lancar(engine, data=date.today(), descricao="Óleo errado", valor=250, tipo="despesa",
              categoria="Manutenção preventiva", vida_util_km=10000, veiculo="Carro")
    abrir(at, "mais", "corrigir")
    at.text_input[0].input("óleo").run()
    assert not at.exception and at.dataframe


def test_projecoes_e_custos(banco_exemplo, monkeypatch):
    _, url = banco_exemplo
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    at = AppTest.from_file(APP, default_timeout=90).run()
    abrir(at, "painel", "metas")
    assert not at.exception
    rotulos = [m.label for m in at.metric]
    assert "Lucro líquido provável" in rotulos
    projetar = next(r for r in at.radio if r.label == "Projetar")
    projetar.set_value("Até uma data").run()
    assert not at.exception and any("até 31/12" in s.value for s in at.subheader)
    folga = next(r for r in at.radio if r.label == "Margem de segurança")
    folga.set_value("Com folga (80% de chance)").run()
    assert not at.exception
    abrir(at, "painel", "custos")
    assert not at.exception and "Maior ofensor" in [m.label for m in at.metric]
    for periodo in ("Últimos 3 meses", "Tudo"):
        at.selectbox[0].set_value(periodo).run()
        assert not at.exception
    next(r for r in at.radio if r.label == "Regime").set_value("Caixa").run()
    assert not at.exception


def _tela_corrigir_turno(turno_id: int):
    import sys
    from pathlib import Path

    raiz = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(raiz / "app"), str(raiz / "src")]
    from paginas.buscar import _editar_turno

    _editar_turno(turno_id)


def test_corrigir_hora_de_um_turno(banco_vazio, monkeypatch):
    from datetime import date, time

    from livro_caixa import db

    engine, _ = _app_com_veiculo(banco_vazio, monkeypatch)
    tid = db.inserir(engine, "turnos", {"veiculo_id": 1, "data": date(2026, 12, 18), "app": "Uber",
                                        "hora_inicio": time(14, 5), "hora_fim": time(22, 51),
                                        "ganhos_corridas": 150, "qtd_corridas": 12})
    at = AppTest.from_function(_tela_corrigir_turno, args=(tid,), default_timeout=60).run()
    assert not at.exception
    at.time_input[1].set_value(time(19, 51))
    at.button[0].click().run()
    t = db.consultar(engine, "select hora_inicio, hora_fim, ganhos_corridas from raw.turnos where id = :i", i=tid)
    assert t["hora_fim"].iloc[0] == time(19, 51) and t["hora_inicio"].iloc[0] == time(14, 5)
    assert float(t["ganhos_corridas"].iloc[0]) == 150


def _tela_editar(funcao: str, id_: int):
    import sys
    from pathlib import Path

    raiz = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(raiz / "app"), str(raiz / "src")]
    from paginas import buscar

    getattr(buscar, funcao)(id_)


def test_corrigir_abastecimento_e_lancamento(banco_vazio, monkeypatch):
    from datetime import date

    from livro_caixa import db

    engine, _ = _app_com_veiculo(banco_vazio, monkeypatch)
    db.lancar_abastecimento(engine, veiculo="Carro", data=date(2026, 12, 18), hora=None, km_rodados=35,
                            litros=37.5, preco_litro=4.0)
    lid = int(db.consultar(engine, "select lancamento_id from raw.abastecimentos")["lancamento_id"].iloc[0])
    at = AppTest.from_function(_tela_editar, args=("_editar_abastecimento", lid), default_timeout=60).run()
    assert not at.exception
    at.number_input[0].set_value(350.0)  # km digitado errado: 35 -> 350
    at.button[0].click().run()
    assert float(db.consultar(engine, "select km_rodados from raw.abastecimentos")["km_rodados"].iloc[0]) == 350

    sid = db.lancar(engine, data=date(2026, 12, 18), descricao="Seguro", valor=2400, tipo="despesa",
                    categoria="Seguro", competencia_inicio=date(2026, 12, 18), competencia_fim=date(2027, 12, 17))
    at = AppTest.from_function(_tela_editar, args=("_editar_lancamento", sid), default_timeout=60).run()
    assert not at.exception
    at.number_input[0].set_value(2160.0)
    at.text_input[0].set_value("Seguro 2027")
    at.button[0].click().run()
    r = db.consultar(engine, "select valor, descricao from raw.lancamentos where id = :i", i=sid).iloc[0]
    assert float(r.valor) == 2160 and r.descricao == "Seguro 2027"


def test_view_faltando_mostra_aviso_em_vez_de_erro(banco_exemplo, monkeypatch):
    from sqlalchemy import text

    engine, url = banco_exemplo
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    with engine.begin() as conn:
        conn.execute(text("alter view gold.mart_desempenho_turnos rename to mart_desempenho_turnos_x"))
    try:
        at = AppTest.from_file(APP, default_timeout=90).run()
        for pagina in ("desempenho", "metas", "custos"):
            abrir(at, "painel", pagina)
            assert not at.exception, pagina
            assert any("Publicar no Supabase" in w.value for w in at.warning), pagina
    finally:
        with engine.begin() as conn:
            conn.execute(text("alter view gold.mart_desempenho_turnos_x rename to mart_desempenho_turnos"))


def test_hoje_mostra_turno_aberto_e_leva_ao_encerrar(banco_vazio, monkeypatch):
    from livro_caixa import db, relogio

    engine, at = _app_com_veiculo(banco_vazio, monkeypatch)
    db.inserir(engine, "turnos", {"veiculo_id": 1, "data": relogio.hoje(), "app": "Uber",
                                  "hora_inicio": relogio.hora_atual(), "odometro_inicio": 52310})
    at.run()
    assert any("Turno aberto" in m.value for m in at.markdown)
    at.button(key="ir_encerrar").click().run()
    assert at.segmented_control(key="aba").value == "turno"
    assert at.segmented_control(key="modo_turno").value == "Encerrar turno"


def test_despesa_com_categoria_nova(banco_vazio, monkeypatch):
    from livro_caixa import db

    engine, at = _app_com_veiculo(banco_vazio, monkeypatch)
    abrir(at, "gastos", "despesa")
    at.selectbox(key="cat_despesa").set_value("➕ Criar categoria nova").run()
    at.text_input(key="nova_despesa").input("Uber Shop")
    at.number_input(key="valor_despesa").set_value(32.9)
    at.button(key="salvar_despesa").click().run()
    assert not at.exception and any("Uber Shop" in s.value for s in at.success)
    r = db.consultar(engine, """select c.nome, c.criada_pelo_usuario, l.valor from raw.lancamentos l
                                join raw.categorias c on c.id = l.categoria_id""").iloc[0]
    assert r.nome == "Uber Shop" and r.criada_pelo_usuario and float(r.valor) == 32.9


def test_registrar_troca_pela_tela_de_manutencao(banco_vazio, monkeypatch):
    from livro_caixa import db

    engine, at = _app_com_veiculo(banco_vazio, monkeypatch)
    abrir(at, "gastos", "manutencao")
    assert not at.exception and "Manutenção por km" in [m.label for m in at.metric]
    at.selectbox(key="troca_item").set_value("Pneus (jogo de 4)").run()
    at.number_input(key="troca_valor").set_value(1600.0)
    at.number_input(key="troca_odometro").set_value(60120.0)
    next(b for b in at.button if "Registrar troca" in b.label).click().run()
    assert not at.exception
    p = db.consultar(engine, "select * from raw.manutencao_plano where item = 'Pneus (jogo de 4)'").iloc[0]
    assert float(p.preco) == 1600 and float(p.ultima_troca_odometro) == 60120
    assert db.consultar(engine, "select count(*) as n from raw.lancamentos where rateio = 'plano'")["n"].iloc[0] == 1


def test_parcela_do_financiamento_dura_um_mes(banco_vazio, monkeypatch):
    from datetime import timedelta

    from livro_caixa import db, relogio

    engine, at = _app_com_veiculo(banco_vazio, monkeypatch)
    abrir(at, "gastos", "despesa")
    at.selectbox(key="cat_despesa").set_value("Financiamento do carro").run()
    assert at.selectbox(key="duracao_Financiamento do carro").value == "1"
    at.number_input(key="valor_despesa").set_value(750.0)
    at.button(key="salvar_despesa").click().run()
    r = db.consultar(engine, "select rateio, competencia_inicio, competencia_fim from raw.lancamentos").iloc[0]
    hoje = relogio.hoje()
    assert r.rateio == "periodo" and r.competencia_inicio == hoje
    assert 27 <= (r.competencia_fim - hoje).days <= 30 and r.competencia_fim < hoje + timedelta(days=31)


def test_views_de_versao_antiga_mostram_aviso_em_vez_de_erro(banco_exemplo, monkeypatch):
    """Rodar de novo um workflow antigo publica views sem as colunas novas: o app avisa, não quebra."""
    from sqlalchemy import text

    engine, url = banco_exemplo
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    with engine.begin() as conn:
        conn.execute(text("alter view gold.mart_recomendacao rename to mart_recomendacao_atual"))
        conn.execute(text("create view gold.mart_recomendacao as "
                          "select custo_km_total, piso_km, boa_km from gold.mart_recomendacao_atual"))
    try:
        at = AppTest.from_file(APP, default_timeout=90).run()
        assert not at.exception  # tela Hoje
        for sub in ("desempenho", "custos", "metas"):
            abrir(at, "painel", sub)
            assert not at.exception, sub
            assert any("versão anterior" in w.value for w in at.warning), sub
    finally:
        with engine.begin() as conn:
            conn.execute(text("drop view gold.mart_recomendacao"))
            conn.execute(text("alter view gold.mart_recomendacao_atual rename to mart_recomendacao"))


def test_codigo_antigo_na_memoria_e_recarregado(banco_vazio, monkeypatch):
    """Depois de um git push o servidor seguia com o db antigo: as telas novas não achavam as funções."""
    import livro_caixa
    from livro_caixa import db

    engine, at = _app_com_veiculo(banco_vazio, monkeypatch)
    monkeypatch.delattr(db, "plano_manutencao")          # como era o db antigo
    monkeypatch.delattr(livro_caixa, "_versao_arquivos", raising=False)  # processo de antes desta proteção
    abrir(at, "gastos", "manutencao")
    assert not at.exception and "Manutenção por km" in [m.label for m in at.metric]
    assert hasattr(db, "plano_manutencao")


def test_erro_inesperado_vira_mensagem_e_nao_tela_vermelha(banco_vazio, monkeypatch):
    from livro_caixa import relogio

    _, at = _app_com_veiculo(banco_vazio, monkeypatch)
    assert not at.exception  # primeira execução registra a versão do código

    original = relogio.agora

    def quebra():
        raise RuntimeError("falha de teste")

    monkeypatch.setattr(relogio, "agora", quebra)
    at.run()
    assert not at.exception
    assert any("não pôde ser exibida" in e.value for e in at.error)
    assert any("RuntimeError: falha de teste" in c.value for c in at.code)
    monkeypatch.setattr(relogio, "agora", original)  # problema resolvido
    at.button(key="tentar_de_novo").click().run()
    assert not at.exception and not at.error and any("Nenhum turno aberto" in m.value for m in at.markdown)


def _campo(at, rotulo: str):
    return next(w for w in at.number_input if w.label == rotulo)


def test_encerrar_turno_uber_e_99_guarda_a_parte_da_99(banco_vazio, monkeypatch):
    from livro_caixa import db, relogio

    engine, at = _app_com_veiculo(banco_vazio, monkeypatch)
    tid = db.inserir(engine, "turnos", {"veiculo_id": 1, "data": relogio.hoje(), "app": "Uber + 99",
                                        "hora_inicio": time(6, 0), "odometro_inicio": 52300})
    abrir(at, "turno")
    assert at.segmented_control(key="modo_turno").value == "Encerrar turno"
    _campo(at, "Odômetro de fim").set_value(52420)
    _campo(at, "Ganhos das corridas (R$)").set_value(230)
    _campo(at, "Corridas").set_value(18)
    _campo(at, "Ganhos 99").set_value(80)
    _campo(at, "Corridas 99").set_value(7)
    at.button[[b.label for b in at.button].index("🏁 Encerrar")].click().run()
    assert not at.exception and not at.error
    t = db.consultar(engine, "select * from raw.turnos where id = :i", i=tid).iloc[0]
    assert (float(t.ganhos_corridas), float(t.ganhos_99), int(t.corridas_99)) == (230, 80, 7)
    assert t.promocoes_99 is None or pd.isna(t.promocoes_99)


def test_encerrar_recusa_parte_da_99_maior_que_o_total(banco_vazio, monkeypatch):
    from livro_caixa import db, relogio

    engine, at = _app_com_veiculo(banco_vazio, monkeypatch)
    tid = db.inserir(engine, "turnos", {"veiculo_id": 1, "data": relogio.hoje(), "app": "Uber + 99",
                                        "hora_inicio": time(6, 0)})
    abrir(at, "turno")
    _campo(at, "Ganhos das corridas (R$)").set_value(100)
    _campo(at, "Ganhos 99").set_value(150)
    at.button[[b.label for b in at.button].index("🏁 Encerrar")].click().run()
    assert any("não podem passar" in e.value for e in at.error)
    assert db.consultar(engine, "select hora_fim from raw.turnos where id = :i", i=tid)["hora_fim"].isna().all()


def test_chat_encerra_turno_misto_com_a_parte_de_cada_app(banco_vazio, monkeypatch):
    from livro_caixa import db, relogio

    engine, at = _app_com_veiculo(banco_vazio, monkeypatch)
    db.inserir(engine, "turnos", {"veiculo_id": 1, "data": relogio.hoje(), "app": "Uber",
                                  "hora_inicio": time(6, 0), "odometro_inicio": 52300})
    at.chat_input[0].set_value("encerrar turno 52420 uber 150 99 80 promo 20 18 corridas").run()
    at.button(key="salvar").click().run()
    t = db.tabela(engine, "turnos").iloc[0]
    assert (t.app, float(t.ganhos_corridas), float(t.ganhos_99), int(t.qtd_corridas)) == ("Uber + 99", 230, 80, 18)


def test_aba_apps_compara_uber_e_99(banco_exemplo, monkeypatch):
    _, url = banco_exemplo
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    at = AppTest.from_file(APP, default_timeout=90).run()
    abrir(at, "painel", "apps")
    at.segmented_control(key="periodo_apps").set_value("Tudo").run()
    assert not at.exception
    tabela = at.dataframe[0].value
    assert list(tabela.columns) == ["", "Uber", "99"]
    assert "R$ por corrida" in tabela[""].tolist()
    assert tabela.astype(str).apply(lambda c: c.str.contains("🏆")).any().any()


def test_despesa_nao_recarrega_campos_e_salva_no_botao(banco_vazio, monkeypatch):
    from livro_caixa import db

    engine, at = _app_com_veiculo(banco_vazio, monkeypatch)
    abrir(at, "gastos", "despesa")
    at.selectbox(key="cat_despesa").set_value("Lavagem e limpeza").run()
    at.number_input(key="valor_despesa").set_value(60)  # sem .run(): é só um campo do formulário
    assert db.consultar(engine, "select count(*) as n from raw.lancamentos")["n"].iloc[0] == 0
    at.button(key="salvar_despesa").click().run()
    assert not at.error
    r = db.consultar(engine, "select valor, rateio from raw.lancamentos").iloc[0]
    assert (float(r.valor), r.rateio) == (60.0, "periodo")


def test_resumo_da_semana_e_do_mes(banco_exemplo, monkeypatch):
    _, url = banco_exemplo
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    at = AppTest.from_file(APP, default_timeout=90).run()
    abrir(at, "painel", "mes")
    assert not at.exception
    assert any("Sobrou de verdade" in m.value for m in at.markdown)
    at.button(key="rel_semana_ant").click().run()  # semana passada, completa
    assert not at.exception
    assert any("Combustível" in m.value for m in at.markdown)
    assert {"Corridas", "Horas de turno", "Sobrou por hora"} <= {m.label for m in at.metric}
    at.segmented_control(key="modo_relatorio").set_value("Mês").run()
    assert not at.exception and any("Sobrou de verdade" in m.value for m in at.markdown)
    at.segmented_control(key="modo_relatorio").set_value("Caixa x competência").run()
    assert not at.exception and at.radio  # o resultado contábil antigo continua aqui
