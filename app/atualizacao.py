"""Mantém o código de src/livro_caixa em dia no servidor e protege as telas de erros inesperados.

Por que existe: o Streamlit só recarrega sozinho os arquivos da pasta app/. O pacote livro_caixa
(src/) fica fora dela, então depois de um git push o servidor seguia com o db antigo na memória, e as
telas novas quebravam com AttributeError (ex.: "module 'livro_caixa.db' has no attribute 'plano_manutencao'").
"""
from __future__ import annotations

import importlib
import logging
import sys
from pathlib import Path

import streamlit as st

log = logging.getLogger("livro_caixa.app")

PASTA = Path(__file__).resolve().parents[1] / "src" / "livro_caixa"
# ordem de dependência: quem é importado primeiro recarrega primeiro
ORDEM = ["relogio", "acesso", "db", "exclusao", "importadores", "assistente", "projecao", "exemplo"]


def _versao_arquivos() -> dict[str, int]:
    return {p.stem: p.stat().st_mtime_ns for p in PASTA.glob("*.py")}


def recarregar_codigo(forcar: bool = False) -> list[str]:
    """Recarrega os módulos de livro_caixa se os arquivos mudaram desde o último carregamento.

    Na primeira execução de um processo que não registrou a versão (ex.: servidor que já estava no ar
    antes desta proteção existir), recarrega tudo uma vez, porque não dá para saber se está em dia.
    """
    pacote = importlib.import_module("livro_caixa")
    atual = _versao_arquivos()
    anterior = getattr(pacote, "_versao_arquivos", None)
    if not forcar and anterior == atual:
        return []
    carregados = [n.split(".", 1)[1] for n in sys.modules if n.startswith("livro_caixa.")]
    nomes = [n for n in ORDEM if n in carregados] + sorted(set(carregados) - set(ORDEM) - {"__main__"})
    for nome in nomes:
        importlib.reload(sys.modules[f"livro_caixa.{nome}"])
    pacote._versao_arquivos = atual
    if nomes and anterior is not None:
        log.info("Código de livro_caixa atualizado: %s", ", ".join(nomes))
    return nomes


def _modulo_desatualizado(erro: BaseException) -> bool:
    """AttributeError dizendo que um módulo nosso não tem a função: sinal de código antigo na memória."""
    return isinstance(erro, AttributeError) and "livro_caixa" in str(erro) and "module" in str(erro)


def tela_com_protecao(desenhar, aviso_views, falta_view) -> None:
    """Desenha a tela; se algo der errado, mostra uma mensagem clara no lugar do erro vermelho."""
    try:
        desenhar()
    except Exception as erro:
        if falta_view(erro):  # views do dbt sendo recriadas
            aviso_views()
            return
        if _modulo_desatualizado(erro) and not st.session_state.get("_ja_recarregou"):
            st.session_state["_ja_recarregou"] = True  # tenta uma vez só, para não entrar em loop
            recarregar_codigo(forcar=True)
            st.cache_resource.clear()
            st.rerun()
        log.exception("Erro ao desenhar a tela")
        st.error("**Esta tela encontrou um problema e não pôde ser exibida.** Seus lançamentos estão salvos. "
                 "Toque em *Tentar de novo*; se continuar, use as outras abas e me mande o detalhe abaixo.")
        if st.button("🔄 Tentar de novo", key="tentar_de_novo"):
            recarregar_codigo(forcar=True)
            st.cache_resource.clear()
            st.session_state.pop("_ja_recarregou", None)
            st.rerun()
        with st.expander("Detalhe técnico"):
            st.code(f"{type(erro).__name__}: {erro}")
    else:
        st.session_state.pop("_ja_recarregou", None)
