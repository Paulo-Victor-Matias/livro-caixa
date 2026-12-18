"""Conexão, acesso e formatação compartilhados pelas páginas."""
from __future__ import annotations

import hmac
import os
from datetime import date

import pandas as pd
import streamlit as st

from livro_caixa import db

APPS = ["Uber", "99", "Uber + 99"]


def segredo(nome: str) -> str | None:
    try:
        if nome in st.secrets:
            return str(st.secrets[nome])
    except Exception:  # sem secrets.toml
        pass
    return os.getenv(nome)


@st.cache_resource
def engine():
    e = db.get_engine(segredo("DATABASE_URL"))
    db.migrar(e)
    return e


def checar_senha() -> bool:
    senha = segredo("APP_PASSWORD")
    if not senha or st.session_state.get("autenticado"):
        return True
    st.title("Livro-caixa")
    tentativa = st.text_input("Senha", type="password")
    if tentativa:
        if hmac.compare_digest(tentativa, senha):
            st.session_state["autenticado"] = True
            st.rerun()
        st.error("Senha incorreta.")
    return False


def consultar(sql: str, **params) -> pd.DataFrame:
    return db.consultar(engine(), sql, **params)


def marts_prontas() -> bool:
    """As views do dbt existem? (rodar `dbt build` uma vez após instalar)."""
    df = consultar("select count(*) as n from information_schema.views where table_schema = 'gold'")
    return int(df["n"].iloc[0]) > 0


def aviso_sem_marts():
    st.warning("As views de análise ainda não foram criadas. Rode `dbt build` na pasta `transform` "
               "(veja o README) e recarregue a página.")


def veiculos() -> pd.DataFrame:
    return consultar("select id, apelido from raw.veiculos where ativo order by id")


def brl(v) -> str:
    if v is None or pd.isna(v):
        return "–"
    return f"R$ {float(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def num(v, casas: int = 1) -> str:
    if v is None or pd.isna(v):
        return "–"
    return f"{float(v):,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pct(v) -> str:
    return "–" if v is None or pd.isna(v) else f"{float(v):.0%}"


def razao(a, b):
    a, b = float(a or 0), float(b or 0)
    return a / b if b else None


def meses_do_periodo(opcao: str) -> date | None:
    hoje = date.today()
    inicio_mes = date(hoje.year, hoje.month, 1)
    if opcao == "Mês atual":
        return inicio_mes
    if opcao == "Últimos 3 meses":
        m = hoje.month - 2
        return date(hoje.year + (m - 1) // 12, (m - 1) % 12 + 1, 1)
    if opcao == "Este ano":
        return date(hoje.year, 1, 1)
    return None
