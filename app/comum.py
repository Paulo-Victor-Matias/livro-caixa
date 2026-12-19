"""Conexão, acesso e formatação compartilhados pelas páginas."""
from __future__ import annotations

import hmac
import os
from datetime import date, datetime

import pandas as pd
import streamlit as st

from livro_caixa import acesso, db, relogio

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


def _dias_login() -> int:
    try:
        return int(segredo("LOGIN_DIAS") or acesso.DIAS_PADRAO)
    except ValueError:
        return acesso.DIAS_PADRAO


def checar_senha() -> bool:
    """Senha uma vez; depois um passe assinado no endereço mantém o acesso por LOGIN_DIAS (padrão 30)."""
    senha = segredo("APP_PASSWORD")
    if not senha or st.session_state.get("autenticado"):
        return True
    if acesso.passe_valido(st.query_params.get("acesso"), senha):
        st.session_state["autenticado"] = True
        return True
    st.title("Livro-caixa")
    with st.form("login"):
        tentativa = st.text_input("Senha", type="password")
        lembrar = st.checkbox(f"Manter conectado neste aparelho por {_dias_login()} dias", value=True)
        entrou = st.form_submit_button("Entrar", type="primary")
    if entrou:
        if hmac.compare_digest(tentativa, senha):
            st.session_state["autenticado"] = True
            if lembrar:
                st.query_params["acesso"] = acesso.criar_passe(senha, _dias_login())
            st.rerun()
        st.error("Senha incorreta.")
    return False


def menu_sair() -> None:
    """Rodapé do menu: até quando o acesso vale e botão de sair."""
    if not segredo("APP_PASSWORD"):
        return
    passe = st.query_params.get("acesso")
    if passe and "." in passe:
        try:
            st.sidebar.caption(f"Conectado até {datetime.fromtimestamp(acesso.validade(passe)):%d/%m/%Y}. "
                               "Salve este endereço nos favoritos ou na tela inicial.")
        except (ValueError, OverflowError, OSError):
            pass
    if st.sidebar.button("Sair", key="sair"):
        st.session_state["autenticado"] = False
        st.query_params.clear()
        st.rerun()


def consultar(sql: str, **params) -> pd.DataFrame:
    return db.consultar(engine(), sql, **params)


VIEWS_GOLD = ("fct_turnos", "fct_corridas", "fct_competencia_diaria", "fct_caixa", "mart_resultado_mensal",
              "mart_desempenho_turnos", "mart_desempenho_corridas", "mart_composicao_custo_km",
              "mart_recomendacao", "mart_conferencia", "mart_dias_trabalhados")


def views_faltando() -> list[str]:
    existem = set(consultar("select table_name from information_schema.views where table_schema = 'gold'")
                  ["table_name"])
    return [v for v in VIEWS_GOLD if v not in existem]


def marts_prontas() -> bool:
    """Todas as views do dbt existem? Se faltar alguma, a página mostra o aviso em vez de quebrar."""
    return not views_faltando()


def aviso_sem_marts():
    faltando = views_faltando()
    if len(faltando) == len(VIEWS_GOLD):
        st.warning("As views de análise ainda não foram criadas. Rode `dbt build` na pasta `transform` "
                   "(veja o README) e recarregue a página.")
        return
    st.warning(f"Faltam {len(faltando)} análises no banco ({', '.join(faltando)}). Elas são recriadas pelo GitHub: "
               "**Actions → Publicar no Supabase → Run workflow**. Quando ficar verde, recarregue a página. "
               "Os lançamentos continuam funcionando normalmente.")


def falta_view(erro: BaseException) -> bool:
    """O erro é 'tabela/view não existe'? (procura na cadeia de causas: pandas -> SQLAlchemy -> psycopg)."""
    atual: BaseException | None = erro
    while atual is not None:
        if type(atual).__name__ == "UndefinedTable":
            return True
        atual = atual.__cause__ or atual.__context__
    return False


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
    hoje = relogio.hoje()
    inicio_mes = date(hoje.year, hoje.month, 1)
    if opcao == "Mês atual":
        return inicio_mes
    if opcao == "Últimos 3 meses":
        m = hoje.month - 2
        return date(hoje.year + (m - 1) // 12, (m - 1) % 12 + 1, 1)
    if opcao == "Este ano":
        return date(hoje.year, 1, 1)
    return None
