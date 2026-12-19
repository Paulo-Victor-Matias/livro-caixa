"""Encontrar e excluir registros lançados por engano.

Cada registro tem uma referência curta que junta a tabela e o id: L12 (lançamento), T5 (turno),
C33 (corrida importada), P2 (promoção importada). Excluir um lançamento de abastecimento apaga junto
os litros e km (on delete cascade). As análises são views do dbt, então tudo se recalcula na hora.
"""
from __future__ import annotations

import re
from datetime import date

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

TIPOS = ["Lançamentos e turnos", "Todos", "Despesas", "Receitas", "Abastecimentos", "Turnos", "Corridas importadas", "Promoções importadas"]
TABELAS = {"L": "lancamentos", "T": "turnos", "C": "corridas", "P": "promocoes"}

_SQL = {
    "L": """
        select 'L' || l.id as ref, l.id, l.data,
               case when a.id is not null then 'Abastecimento'
                    when l.tipo = 'despesa' then 'Despesa' else 'Receita' end as origem,
               c.nome as categoria, l.descricao, l.valor, l.status,
               case when a.id is not null
                    then replace(to_char(a.litros, 'FM990.00'), '.', ',') || ' L · '
                         || replace(to_char(a.km_rodados, 'FM99990'), '.', ',') || ' km'
                    else coalesce(l.rateio, '') end as detalhe,
               l.criado_em
        from raw.lancamentos l
        join raw.categorias c on c.id = l.categoria_id
        left join raw.abastecimentos a on a.lancamento_id = l.id""",
    "T": """
        select 'T' || t.id as ref, t.id, t.data, 'Turno' as origem, t.app as categoria,
               to_char(t.hora_inicio, 'HH24:MI') || coalesce(' às ' || to_char(t.hora_fim, 'HH24:MI'), ' (aberto)')
                 as descricao,
               coalesce(t.ganhos_corridas, 0) + t.promocoes as valor, null::text as status,
               coalesce(t.qtd_corridas || ' corridas', '') as detalhe, t.criado_em
        from raw.turnos t""",
    "C": """
        select 'C' || id as ref, id, data, 'Corrida' as origem, categoria,
               app || ' ' || to_char(hora, 'HH24:MI') as descricao, ganho as valor, null::text as status,
               coalesce(replace(km::text, '.', ',') || ' km', '') as detalhe, criado_em
        from raw.corridas""",
    "P": """
        select 'P' || id as ref, id, data, 'Promoção' as origem, app as categoria,
               coalesce(descricao, 'Promoção') as descricao, valor, null::text as status, '' as detalhe, criado_em
        from raw.promocoes""",
}

_FILTRO_TIPO = {
    "Lançamentos e turnos": ("LT", None), "Todos": ("LTCP", None), "Despesas": ("L", "Despesa"), "Receitas": ("L", "Receita"),
    "Abastecimentos": ("L", "Abastecimento"), "Turnos": ("T", None),
    "Corridas importadas": ("C", None), "Promoções importadas": ("P", None),
}


def ler_referencia(texto: str) -> str | None:
    """'#L12', 'l12', 'L 12' -> 'L12'. Só número ('12') -> 'L12' (lançamento é o caso comum)."""
    m = re.search(r"#?\b([ltcp])\s*-?\s*(\d+)\b", texto.strip(), re.IGNORECASE)
    if m:
        return m.group(1).upper() + m.group(2)
    m = re.search(r"#?\b(\d+)\b", texto)
    return f"L{m.group(1)}" if m else None


def buscar(engine: Engine, *, texto: str | None = None, tipo: str = "Lançamentos e turnos", desde: date | None = None,
           ate: date | None = None, referencia: str | None = None, limite: int = 100) -> pd.DataFrame:
    """Busca em lançamentos, turnos, corridas e promoções. Mais recentes primeiro."""
    letras, origem = _FILTRO_TIPO[tipo]
    if referencia:
        letras = referencia[0]
    partes = [f"select * from ({_SQL[letra]}) x_{letra}" for letra in letras]
    sql = "select * from (" + " union all ".join(partes) + ") r where true"
    params: dict = {"limite": limite}
    if referencia:
        sql += " and r.ref = :ref"
        params["ref"] = referencia
    if origem:
        sql += " and r.origem = :origem"
        params["origem"] = origem
    if texto:
        sql += " and (r.descricao ilike :texto or r.categoria ilike :texto or r.detalhe ilike :texto)"
        params["texto"] = f"%{texto.strip()}%"
    if desde:
        sql += " and r.data >= :desde"
        params["desde"] = desde
    if ate:
        sql += " and r.data <= :ate"
        params["ate"] = ate
    sql += " order by r.data desc, r.criado_em desc limit :limite"
    with engine.connect() as conn:
        return pd.read_sql(text(sql), conn, params=params)


def rotulo(linha) -> str:
    icone = {"Abastecimento": "⛽", "Despesa": "💸", "Receita": "💰", "Turno": "🕒", "Corrida": "🚗",
             "Promoção": "🎁"}.get(linha.origem, "•")
    valor = f"R$ {float(linha.valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{icone} {linha.data:%d/%m} · {linha.categoria} · {valor} · #{linha.ref}"


def excluir(engine: Engine, referencias: list[str]) -> int:
    """Exclui os registros (numa transação só). Retorna quantos saíram."""
    total = 0
    with engine.begin() as conn:
        for ref in referencias:
            tabela = TABELAS.get(ref[:1].upper())
            if tabela is None or not ref[1:].isdigit():
                raise ValueError(f"Referência inválida: {ref}")
            total += conn.execute(text(f"delete from raw.{tabela} where id = :id"), {"id": int(ref[1:])}).rowcount
    return total
