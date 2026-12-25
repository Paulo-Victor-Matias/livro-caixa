"""Conexão, acesso, navegação e formatação compartilhados pelas telas."""
from __future__ import annotations

import functools
import hmac
import os
from datetime import date, datetime

import pandas as pd
import streamlit as st

from livro_caixa import acesso, db, relogio

APPS = ["Uber", "99", "Uber + 99"]
CENTRO = "Carro"  # o app é só para o trabalho com o carro; outros centros ficam fora das telas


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


def sair() -> None:
    """Até quando o acesso vale e botão de sair (fica em Mais)."""
    if not segredo("APP_PASSWORD"):
        return
    passe = st.query_params.get("acesso")
    if passe and "." in passe:
        try:
            st.caption(f"Conectado até {datetime.fromtimestamp(acesso.validade(passe)):%d/%m/%Y}. "
                       "Salve o endereço nos favoritos ou na tela inicial do celular.")
        except (ValueError, OverflowError, OSError):
            pass
    if st.button("Sair", key="sair"):
        st.session_state["autenticado"] = False
        st.query_params.clear()
        st.rerun()


# ---------------------------------------------------------------- navegação --
def abas(chave: str, opcoes: dict[str, str]) -> str:
    """Barra de abas de um toque. O valor vai para o endereço (?chave=...), então recarregar mantém a tela."""
    if st.session_state.get(chave) not in opcoes:
        do_endereco = st.query_params.get(chave)
        st.session_state[chave] = do_endereco if do_endereco in opcoes else next(iter(opcoes))
    return st.segmented_control(chave, list(opcoes), format_func=opcoes.get, key=chave, required=True,
                                bind="query-params", label_visibility="collapsed", width="stretch")


def ir(aba: str, **subabas: str) -> None:
    """Callback de botão: troca de aba (e sub-aba) sem precisar do menu."""
    st.session_state["aba"] = aba
    for chave, valor in subabas.items():
        st.session_state[chave] = valor
    st.session_state["_navegar"] = True  # dentro de um fragmento, pede para redesenhar o app inteiro


def fragmento(func):
    """Tela que se atualiza sozinha: mexer num campo redesenha só ela, não o app inteiro.

    Mantém a mesma proteção de erro das telas e, se um botão pedir para trocar de aba (ir), redesenha tudo.
    """
    from atualizacao import tela_com_protecao

    @st.fragment
    @functools.wraps(func)
    def envolvida(*args, **kwargs):
        tela_com_protecao(lambda: func(*args, **kwargs), aviso_sem_marts, falta_view)
        if st.session_state.pop("_navegar", False):
            st.rerun(scope="app")

    return envolvida


def estilo() -> None:
    """Visual de app de celular: sem menu lateral, pouca margem, títulos menores, botões altos."""
    st.html("""<style>
      [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"],
      [data-testid="stExpandSidebarButton"], header[data-testid="stHeader"] { display: none !important; }
      .block-container { padding-top: .6rem !important; padding-bottom: 6rem; }
      h1 { font-size: 1.45rem !important; padding-top: .4rem !important; }
      h2, h3 { font-size: 1.15rem !important; }
      .stButton button, .stFormSubmitButton button { min-height: 2.9rem; }
      /* colunas lado a lado também no celular (o padrão do Streamlit empilha) */
      [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; gap: .5rem !important; }
      [data-testid="stColumn"], [data-testid="column"] { min-width: 0 !important; width: auto !important;
                                                          flex: 1 1 0 !important; }
      [data-testid="stMetricValue"] { font-size: 1.25rem; }
      [data-testid="stMetricLabel"] p { font-size: .8rem; }
      [data-testid="stMetricDelta"] { font-size: .75rem; }
      /* abas: uma linha só, compactas; a principal fica presa no topo ao rolar */
      [data-testid="stButtonGroup"] [role="radiogroup"] { flex-wrap: nowrap !important; }
      [data-testid="stButtonGroup"] [role="radiogroup"] button { min-width: 0 !important; flex: 1 1 auto !important;
          padding: .35rem .15rem !important; white-space: nowrap; }
      [data-testid="stButtonGroup"] [role="radiogroup"] button p { font-size: .82rem !important;
          overflow: hidden; text-overflow: ellipsis; }
      .st-key-aba { position: sticky; top: 0; z-index: 99; background: var(--background-color, white);
                    padding: .35rem 0; }
    </style>""")


def consultar(sql: str, **params) -> pd.DataFrame:
    return db.consultar(engine(), sql, **params)


VIEWS_GOLD = ("fct_turnos", "fct_corridas", "fct_competencia_diaria", "fct_caixa", "mart_resultado_mensal",
              "mart_desempenho_turnos", "mart_desempenho_corridas", "mart_composicao_custo_km",
              "mart_recomendacao", "mart_conferencia", "mart_dias_trabalhados", "fct_turno_apps",
              "mart_relatorio_diario", "mart_conferencia_99")


# Colunas que só existem na versão atual das views: se faltarem, o banco está com as views de uma
# publicação anterior (ex.: rodou de novo um workflow antigo) e as telas quebrariam.
COLUNAS_VERSAO_ATUAL = {"mart_recomendacao": ("recusar_km", "boa_meta_km", "custo_km_fixo"),
                        "fct_turnos": ("fixos_km",)}


def views_faltando() -> list[str]:
    existem = set(consultar("select table_name from information_schema.views where table_schema = 'gold'")
                  ["table_name"])
    return [v for v in VIEWS_GOLD if v not in existem]


def views_desatualizadas() -> list[str]:
    colunas = consultar("""select table_name, column_name from information_schema.columns
                           where table_schema = 'gold' and table_name = any(:nomes)""",
                        nomes=list(COLUNAS_VERSAO_ATUAL))
    tem = set(zip(colunas["table_name"], colunas["column_name"], strict=True))
    return [v for v, cols in COLUNAS_VERSAO_ATUAL.items()
            if any((v, c) not in tem for c in cols) and any(t == v for t, _ in tem)]


def marts_prontas() -> bool:
    """As views do dbt existem e são da versão atual? Senão a página mostra o aviso em vez de quebrar."""
    return not views_faltando() and not views_desatualizadas()


def aviso_sem_marts():
    if not views_faltando() and views_desatualizadas():
        st.warning("As análises no banco são de uma versão anterior do app. No GitHub, abra **Actions → Publicar "
                   "no Supabase**, clique em **Run workflow** (branch *main*) e confirme. Não use *Re-run* de uma "
                   "execução antiga: ele publica a versão antiga. Quando ficar verde, recarregue a página. "
                   "Os lançamentos continuam funcionando normalmente.")
        return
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
