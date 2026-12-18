from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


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


def test_app_pede_senha(banco_vazio, monkeypatch):
    _, url = banco_vazio
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    monkeypatch.setenv("APP_PASSWORD", "segredo")
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert at.text_input[0].label == "Senha" and len(at.sidebar.radio) == 0
    at.text_input[0].input("segredo").run()
    assert len(at.sidebar.radio) == 1
