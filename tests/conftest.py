"""Testes de integração rodam num banco Postgres temporário.

Defina TEST_DATABASE_URL apontando para um servidor Postgres (o banco de teste é criado e apagado).
Sem a variável, os testes de integração são pulados.
"""
from __future__ import annotations

import os
import subprocess
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from livro_caixa import db, exemplo

RAIZ = Path(__file__).resolve().parents[1]
URL_SERVIDOR = os.getenv("TEST_DATABASE_URL")


def _banco_temporario():
    url = make_url(db.normalizar_url(URL_SERVIDOR))
    nome = f"teste_{uuid.uuid4().hex[:8]}"
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f"create database {nome}"))
    return admin, nome, url.set(database=nome)


def rodar_dbt(url) -> subprocess.CompletedProcess:
    env = {**os.environ, "DBT_HOST": url.host or "localhost", "DBT_PORT": str(url.port or 5432),
           "DBT_USER": url.username or "postgres", "DBT_PASSWORD": url.password or "", "DBT_DBNAME": url.database}
    return subprocess.run(["dbt", "build", "--profiles-dir", ".", "--quiet"], cwd=RAIZ / "transform", env=env,
                          capture_output=True, text=True)


@pytest.fixture(scope="session")
def banco_exemplo():
    """Banco com dados fictícios carregados e as views do dbt construídas (e testadas)."""
    if not URL_SERVIDOR:
        pytest.skip("TEST_DATABASE_URL não definida")
    admin, nome, url = _banco_temporario()
    engine = db.get_engine(url.render_as_string(hide_password=False))
    db.migrar(engine)
    exemplo.carregar(engine)
    resultado = rodar_dbt(url)
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    yield engine, url
    engine.dispose()
    with admin.connect() as conn:
        conn.execute(text(f"drop database {nome} with (force)"))


@pytest.fixture
def banco_vazio():
    if not URL_SERVIDOR:
        pytest.skip("TEST_DATABASE_URL não definida")
    admin, nome, url = _banco_temporario()
    engine = db.get_engine(url.render_as_string(hide_password=False))
    db.migrar(engine)
    yield engine, url
    engine.dispose()
    with admin.connect() as conn:
        conn.execute(text(f"drop database {nome} with (force)"))
