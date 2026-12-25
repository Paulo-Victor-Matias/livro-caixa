"""Acesso ao Postgres: migrations, gravação na camada bronze (raw) e leitura das marts (gold)."""
from __future__ import annotations

import os
from datetime import date, time
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Connection, Engine

from livro_caixa import relogio

MIGRATIONS = Path(__file__).resolve().parents[2] / "database" / "migrations"
LOCAL_PADRAO = "postgresql+psycopg://postgres:postgres@localhost:5432/livro_caixa"


def normalizar_url(url: str) -> str:
    for prefixo in ("postgres://", "postgresql://"):
        if url.startswith(prefixo):
            return "postgresql+psycopg://" + url[len(prefixo):]
    return url


def get_engine(url: str | None = None) -> Engine:
    engine = create_engine(normalizar_url(url or os.getenv("DATABASE_URL") or LOCAL_PADRAO), pool_pre_ping=True)

    @event.listens_for(engine, "connect")
    def _sessao(dbapi_conn, _registro):
        with dbapi_conn.cursor() as cur:
            # current_date e now() das views no fuso do usuário, não em UTC
            cur.execute(f"set time zone '{relogio.FUSO}'")
            # as views do dbt viram consultas grandes; o JIT do Postgres gasta ~1 s compilando cada uma
            # para economizar milissegundos. Desligado, as telas abrem até 100x mais rápido.
            cur.execute("set jit = off")
        dbapi_conn.commit()

    return engine


def migrar(engine: Engine) -> list[str]:
    """Aplica, em ordem, as migrations ainda não aplicadas. Retorna as que rodaram."""
    aplicadas_agora = []
    with engine.begin() as conn:
        conn.execute(text("create schema if not exists raw"))
        conn.execute(text(
            "create table if not exists raw.schema_migrations (versao text primary key, aplicada_em timestamptz default now())"))
        feitas = {r[0] for r in conn.execute(text("select versao from raw.schema_migrations"))}
        for arquivo in sorted(MIGRATIONS.glob("*.sql")):
            if arquivo.name in feitas:
                continue
            conn.exec_driver_sql(arquivo.read_text(encoding="utf-8"))
            conn.execute(text("insert into raw.schema_migrations (versao) values (:v)"), {"v": arquivo.name})
            aplicadas_agora.append(arquivo.name)
    return aplicadas_agora


# ------------------------------------------------------------------ leitura --
def consultar(engine: Engine, sql: str, **params) -> pd.DataFrame:
    with engine.connect() as conn:
        return pd.read_sql(text(sql), conn, params=params)


def tabela(engine: Engine, nome: str, schema: str = "raw") -> pd.DataFrame:
    return consultar(engine, f'select * from {schema}."{nome}"')


def parametros(engine: Engine) -> dict[str, float]:
    df = consultar(engine, "select chave, valor from raw.parametros")
    return {r.chave: float(r.valor) for r in df.itertuples()}


def salvar_parametro(engine: Engine, chave: str, valor: float) -> None:
    with engine.begin() as conn:
        conn.execute(text("update raw.parametros set valor = :v where chave = :c"), {"v": valor, "c": chave})


def id_por_nome(conn: Connection, tabela_: str, nome: str) -> int:
    campo = "apelido" if tabela_ == "veiculos" else "nome"
    r = conn.execute(text(f"select id from raw.{tabela_} where {campo} = :n"), {"n": nome}).first()
    if r is None:
        raise ValueError(f"'{nome}' não encontrado em {tabela_}")
    return int(r[0])


# ------------------------------------------------------------------ escrita --
def inserir(conn_ou_engine, tabela_: str, registro: dict[str, Any]) -> int:
    colunas = ", ".join(registro)
    valores = ", ".join(f":{c}" for c in registro)
    sql = text(f"insert into raw.{tabela_} ({colunas}) values ({valores}) returning id")
    if isinstance(conn_ou_engine, Engine):
        with conn_ou_engine.begin() as conn:
            return int(conn.execute(sql, registro).scalar_one())
    return int(conn_ou_engine.execute(sql, registro).scalar_one())


def atualizar(engine: Engine, tabela_: str, id_: int, valores: dict[str, Any]) -> None:
    sets = ", ".join(f"{c} = :{c}" for c in valores)
    with engine.begin() as conn:
        conn.execute(text(f"update raw.{tabela_} set {sets} where id = :_id"), {**valores, "_id": id_})


RATEIOS_CATEGORIA = ("na_data", "periodo", "por_km")


def categorias(engine: Engine, tipo: str | None = None, *, so_ativas: bool = True) -> pd.DataFrame:
    """Categorias do carro (as únicas que aparecem no app), as mais usadas primeiro."""
    sql = """select c.id, c.nome, c.tipo, c.grupo, c.rateio_sugerido, c.duracao_meses, c.ativo, c.criada_pelo_usuario,
                    (select count(*) from raw.lancamentos l where l.categoria_id = c.id) as usos
             from raw.categorias c join raw.centros_custo cc on cc.id = c.centro_custo_id
             where cc.nome = 'Carro'"""
    if so_ativas:
        sql += " and c.ativo"
    if tipo:
        sql += " and c.tipo = :tipo"
    return consultar(engine, sql + " order by c.tipo, usos desc, c.nome", tipo=tipo)


def criar_categoria(engine: Engine, nome: str, tipo: str, *, rateio: str = "na_data",
                    grupo: str | None = None) -> int:
    """Categoria com o nome que você quiser. Se já existir (mesmo escondida), reativa e devolve o id."""
    nome = " ".join(nome.split())
    if not nome:
        raise ValueError("Dê um nome para a categoria.")
    if tipo not in ("despesa", "receita"):
        raise ValueError("Tipo deve ser despesa ou receita.")
    if rateio not in RATEIOS_CATEGORIA:
        raise ValueError(f"Rateio inválido: {rateio}")
    grupo = grupo or ("Receitas" if tipo == "receita" else "Outros do carro")
    with engine.begin() as conn:
        existente = conn.execute(text("select id from raw.categorias where lower(nome) = lower(:n) and tipo = :t"),
                                 {"n": nome, "t": tipo}).scalar()
        if existente:
            conn.execute(text("update raw.categorias set ativo = true where id = :i"), {"i": existente})
            return int(existente)
        return int(conn.execute(text("""
            insert into raw.categorias (nome, tipo, grupo, centro_custo_id, rateio_sugerido, criada_pelo_usuario)
            select :n, :t, :g, id, :r, true from raw.centros_custo where nome = 'Carro'
            returning id"""), {"n": nome, "t": tipo, "g": grupo, "r": rateio}).scalar())


def plano_manutencao(engine: Engine) -> pd.DataFrame:
    return consultar(engine, "select * from raw.manutencao_plano order by ativo desc, coalesce(vida_km, 1e9), item")


def odometro_atual(engine: Engine) -> float | None:
    """Maior odômetro conhecido: turnos e trocas do plano de manutenção."""
    v = consultar(engine, """select greatest(
                                 (select max(greatest(odometro_inicio, odometro_fim)) from raw.turnos),
                                 (select max(ultima_troca_odometro) from raw.manutencao_plano)) as km""")["km"].iloc[0]
    return None if pd.isna(v) else float(v)


def registrar_troca(engine: Engine, plano_id: int, *, data: date, valor: float, odometro: float | None,
                    vida_km: float | None = None, vida_meses: float | None = None, conta: str | None = None,
                    veiculo: str | None = None) -> int:
    """Troca feita (óleo, pneus...): atualiza o plano com o preço e a vida reais e lança no caixa.

    O lançamento usa rateio 'plano': conta no caixa do dia, mas o custo por km continua vindo do plano,
    para não cobrar a mesma troca duas vezes.
    """
    item = consultar(engine, "select * from raw.manutencao_plano where id = :i", i=plano_id)
    if item.empty:
        raise ValueError(f"Item {plano_id} não está no plano.")
    item = item.iloc[0]
    mudancas = {"preco": valor, "ultima_troca_data": data, "ultima_troca_odometro": odometro, "ativo": True}
    if vida_km:
        mudancas["vida_km"] = vida_km
    if vida_meses:
        mudancas["vida_meses"] = vida_meses
    atualizar(engine, "manutencao_plano", plano_id, mudancas)
    categoria = "Pneus" if "pneu" in item["item"].lower() else "Manutenção preventiva"
    id_ = lancar(engine, data=data, descricao=f"Troca: {item['item']}", valor=valor, tipo="despesa",
                 categoria=categoria, conta=conta, veiculo=veiculo, rateio="plano")
    atualizar(engine, "lancamentos", id_, {"plano_id": plano_id})
    return id_


def atualizar_abastecimento(engine: Engine, lancamento_id: int, *, data: date, hora: time | None,
                            km_rodados: float, litros: float, preco_litro: float, valor_pago: float,
                            tanque_cheio: bool) -> None:
    """Corrige um abastecimento: o lançamento (valor e data) e os litros/km, juntos numa transação."""
    with engine.begin() as conn:
        conn.execute(text("update raw.lancamentos set data = :d, valor = :v where id = :i"),
                     {"d": data, "v": valor_pago, "i": lancamento_id})
        conn.execute(text("""update raw.abastecimentos set data = :d, hora = :h, km_rodados = :km, litros = :l,
                                    preco_litro = :p, tanque_cheio = :c where lancamento_id = :i"""),
                     {"d": data, "h": hora, "km": km_rodados, "l": litros, "p": preco_litro, "c": tanque_cheio,
                      "i": lancamento_id})


def excluir(engine: Engine, tabela_: str, id_: int) -> None:
    with engine.begin() as conn:
        conn.execute(text(f"delete from raw.{tabela_} where id = :id"), {"id": id_})


def lancar(engine_ou_conn, *, data: date, descricao: str, valor: float, tipo: str, categoria: str,
           centro_custo: str | None = None, conta: str | None = None, veiculo: str | None = None,
           forma_pagamento: str | None = None, status: str = "realizado", rateio: str | None = None,
           competencia_inicio: date | None = None, competencia_fim: date | None = None,
           vida_util_km: float | None = None, origem: str = "manual", chave_origem: str | None = None) -> int:
    """Grava um lançamento no livro-caixa. Centro de custo e rateio vêm da categoria se omitidos."""
    def _gravar(conn: Connection) -> int:
        cat = conn.execute(text(
            "select c.id, c.centro_custo_id, c.rateio_sugerido from raw.categorias c where c.nome = :n and c.tipo = :t"),
            {"n": categoria, "t": tipo}).first()
        if cat is None:
            raise ValueError(f"Categoria '{categoria}' ({tipo}) não existe")
        return inserir(conn, "lancamentos", {
            "data": data, "descricao": descricao, "valor": round(float(valor), 2), "tipo": tipo,
            "categoria_id": cat.id,
            "centro_custo_id": id_por_nome(conn, "centros_custo", centro_custo) if centro_custo else cat.centro_custo_id,
            "conta_id": id_por_nome(conn, "contas", conta) if conta else None,
            "veiculo_id": id_por_nome(conn, "veiculos", veiculo) if veiculo else None,
            "forma_pagamento": forma_pagamento, "status": status, "rateio": rateio or cat.rateio_sugerido,
            "competencia_inicio": competencia_inicio, "competencia_fim": competencia_fim,
            "vida_util_km": vida_util_km, "origem": origem, "chave_origem": chave_origem,
        })

    if isinstance(engine_ou_conn, Engine):
        with engine_ou_conn.begin() as conn:
            return _gravar(conn)
    return _gravar(engine_ou_conn)


def lancar_abastecimento(engine: Engine, *, veiculo: str, data: date, hora: time | None, km_rodados: float,
                         litros: float, preco_litro: float, valor_pago: float | None = None,
                         tanque_cheio: bool = True, combustivel: str | None = None, conta: str | None = None,
                         chave_origem: str | None = None) -> int:
    """Abastecimento = lançamento de despesa (o dinheiro) + registro operacional (km e litros)."""
    valor = valor_pago or round(litros * preco_litro, 2)
    with engine.begin() as conn:
        lanc = lancar(conn, data=data, descricao=f"Abastecimento {litros:.2f} L", valor=valor, tipo="despesa",
                      categoria="Combustível", conta=conta, veiculo=veiculo, origem="app",
                      chave_origem=chave_origem)
        return inserir(conn, "abastecimentos", {
            "lancamento_id": lanc, "veiculo_id": id_por_nome(conn, "veiculos", veiculo), "data": data, "hora": hora,
            "km_rodados": km_rodados, "litros": litros, "preco_litro": preco_litro, "tanque_cheio": tanque_cheio,
            "combustivel": combustivel,
        })


JANELA_MESMA_CORRIDA_MIN = 90  # PDF semanal e página/CSV da Uber anotam horários diferentes da mesma corrida


def mesclar_corridas(engine: Engine, registros: list[dict[str, Any]]) -> tuple[int, int]:
    """Insere corridas novas e completa as que já existem. Retorna (novas, já existentes).

    A mesma corrida pode chegar por fontes diferentes: o PDF semanal (hora do evento, sem km) e o
    CSV/página (hora da atividade, com km, minutos e valor pago). Como os horários diferem, além da
    chave_unica a corrida é reconhecida por app + dia + ganho com até 90 minutos de diferença,
    vinda de outra origem. Nesse caso fica uma linha só, com os dados do CSV.
    """
    inseridas = atualizadas = 0
    with engine.begin() as conn:
        for reg in registros:
            reg = {"origem": None, **reg}
            gemea = None
            if reg.get("ganho") is not None:
                gemea = conn.execute(text("""
                    select id, origem from raw.corridas
                    where app = :app and data = :data and ganho = :ganho
                      and coalesce(origem, '') <> coalesce(:origem, '') and chave_unica <> :chave_unica
                      and (origem = 'pdf_semanal') <> (coalesce(:origem, '') = 'pdf_semanal')
                      and abs(extract(epoch from (hora - cast(:hora as time)))) <= :janela * 60
                    order by abs(extract(epoch from (hora - cast(:hora as time))))
                    limit 1
                """), {**reg, "janela": JANELA_MESMA_CORRIDA_MIN}).first()
            if gemea is not None:
                if reg["origem"] != "pdf_semanal":  # chegou o CSV de uma corrida que veio pelo PDF: ele manda
                    conn.execute(text("""
                        update raw.corridas set hora = :hora, categoria = :categoria, km = :km,
                            minutos = :minutos, valor_passageiro = :valor_passageiro, origem = :origem,
                            chave_unica = :chave_unica
                        where id = :id
                    """), {**reg, "id": gemea.id})
                atualizadas += 1
                continue
            r = conn.execute(text("""
                insert into raw.corridas (data, hora, app, categoria, ganho, km, minutos, valor_passageiro, origem, chave_unica)
                values (:data, :hora, :app, :categoria, :ganho, :km, :minutos, :valor_passageiro, :origem, :chave_unica)
                on conflict (chave_unica) do update set
                    km = coalesce(raw.corridas.km, excluded.km),
                    minutos = coalesce(raw.corridas.minutos, excluded.minutos),
                    valor_passageiro = coalesce(raw.corridas.valor_passageiro, excluded.valor_passageiro)
                returning (xmax = 0) as inserida
            """), reg).scalar_one()
            if r:
                inseridas += 1
            else:
                atualizadas += 1
    return inseridas, atualizadas


def inserir_promocoes(engine: Engine, registros: list[dict[str, Any]]) -> int:
    n = 0
    with engine.begin() as conn:
        for reg in registros:
            n += conn.execute(text("""
                insert into raw.promocoes (data, hora, app, valor, descricao, chave_unica)
                values (:data, :hora, :app, :valor, :descricao, :chave_unica)
                on conflict (chave_unica) do nothing
            """), reg).rowcount
    return n


def importar_abastecimentos(engine: Engine, veiculo: str, registros: list[dict[str, Any]],
                            conta: str | None = None) -> tuple[int, int]:
    """Importa abastecimentos de planilha, ignorando os que já foram importados. Retorna (novos, repetidos)."""
    existentes = set(consultar(engine, "select chave_origem from raw.lancamentos where chave_origem is not null")
                     ["chave_origem"])
    novos = 0
    for r in registros:
        if r["chave_origem"] in existentes:
            continue
        lancar_abastecimento(engine, veiculo=veiculo, data=r["data"], hora=r["hora"], km_rodados=r["km_rodados"],
                             litros=r["litros"], preco_litro=r["preco_litro"], valor_pago=r["valor_pago"],
                             tanque_cheio=r["tanque_cheio"], conta=conta, chave_origem=r["chave_origem"])
        novos += 1
    return novos, len(registros) - novos
