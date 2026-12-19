"""Login que sobrevive a recarregar a página.

Depois da senha, o app grava no endereço um passe assinado (`?acesso=...`) com data de validade.
A assinatura usa a própria senha do app como chave (HMAC-SHA256): ninguém consegue fabricar um passe
sem saber a senha, e trocar a senha invalida todos os passes já emitidos.
"""
from __future__ import annotations

import hashlib
import hmac
import time

DIAS_PADRAO = 30


def _assinatura(expira: int, senha: str) -> str:
    return hmac.new(senha.encode(), f"livro-caixa|{expira}".encode(), hashlib.sha256).hexdigest()[:32]


def criar_passe(senha: str, dias: int = DIAS_PADRAO, agora: float | None = None) -> str:
    expira = int((agora or time.time()) + dias * 86400)
    return f"{expira}.{_assinatura(expira, senha)}"


def passe_valido(passe: str | None, senha: str, agora: float | None = None) -> bool:
    if not passe or "." not in passe:
        return False
    expira_txt, assinatura = passe.split(".", 1)
    if not expira_txt.isdigit():
        return False
    expira = int(expira_txt)
    if expira < (agora or time.time()):
        return False
    return hmac.compare_digest(assinatura, _assinatura(expira, senha))


def validade(passe: str) -> int:
    """Timestamp de expiração (para mostrar 'conectado até')."""
    return int(passe.split(".", 1)[0])
