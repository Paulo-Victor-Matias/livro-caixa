from pathlib import Path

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


def test_todas_as_paginas_abrem(banco_exemplo, monkeypatch):
    _, url = banco_exemplo
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    at = AppTest.from_file(APP, default_timeout=90).run()
    assert not at.exception
    for pagina in at.sidebar.radio[0].options:
        at.sidebar.radio[0].set_value(pagina).run()
        assert not at.exception, f"erro em {pagina}: {at.exception}"


def test_painel_mostra_recomendacao(banco_exemplo, monkeypatch):
    _, url = banco_exemplo
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    at = AppTest.from_file(APP, default_timeout=90).run()
    at.sidebar.radio[0].set_value("🎯 Painel do motorista").run()
    rotulos = [m.label for m in at.metric]
    assert "Aceite a partir de" in rotulos and "Lucro por hora" in rotulos


def test_app_pede_senha_e_mantem_conectado(banco_vazio, monkeypatch):
    from livro_caixa import acesso

    _, url = banco_vazio
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    monkeypatch.setenv("APP_PASSWORD", "segredo")
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert at.text_input[0].label == "Senha" and len(at.sidebar.radio) == 0
    at.text_input[0].input("errada")
    at.button[0].click().run()
    assert len(at.sidebar.radio) == 0 and at.error
    at.text_input[0].input("segredo")
    at.button[0].click().run()
    assert len(at.sidebar.radio) == 1
    passe = at.query_params["acesso"]
    assert acesso.passe_valido(passe, "segredo")

    # recarregar a página = sessão nova com o mesmo endereço: entra direto
    recarregado = AppTest.from_file(APP, default_timeout=60)
    recarregado.query_params["acesso"] = passe
    recarregado.run()
    assert len(recarregado.sidebar.radio) == 1 and not recarregado.text_input

    # passe de outra senha não entra
    falso = AppTest.from_file(APP, default_timeout=60)
    falso.query_params["acesso"] = acesso.criar_passe("outra")
    falso.run()
    assert len(falso.sidebar.radio) == 0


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
    at.sidebar.radio[0].set_value("🔎 Buscar e excluir").run()
    at.text_input[0].input("óleo").run()
    assert not at.exception and at.dataframe


def test_projecoes_e_custos(banco_exemplo, monkeypatch):
    _, url = banco_exemplo
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    at = AppTest.from_file(APP, default_timeout=90).run()
    at.sidebar.radio[0].set_value("🔮 Projeções e metas").run()
    assert not at.exception
    rotulos = [m.label for m in at.metric]
    assert "Lucro líquido provável" in rotulos
    projetar = next(r for r in at.radio if r.label == "Projetar")
    projetar.set_value("Até uma data").run()
    assert not at.exception and any("até 31/12" in s.value for s in at.subheader)
    folga = next(r for r in at.radio if r.label == "Margem de segurança")
    folga.set_value("Com folga (80% de chance)").run()
    assert not at.exception
    at.sidebar.radio[0].set_value("🧾 Custos e ofensores").run()
    assert not at.exception and "Maior ofensor" in [m.label for m in at.metric]
    for periodo in ("Últimos 3 meses", "Tudo"):
        at.selectbox[0].set_value(periodo).run()
        assert not at.exception
    next(r for r in at.radio if r.label == "Regime").set_value("Caixa").run()
    assert not at.exception
