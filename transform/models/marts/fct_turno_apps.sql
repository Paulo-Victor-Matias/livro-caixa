-- Ganhos por app em cada turno, para comparar Uber e 99 (aba Painel → Apps).
-- horas e km só aparecem nos turnos de um app só: no misto os dois apps ficam abertos ao mesmo tempo.
select
    turno_id,
    data,
    date_trunc('week', data)::date                    as semana,
    mes,
    hora_inicio,
    app,
    misto,
    fonte,
    ganhos,
    promocoes,
    ganhos + promocoes                                 as ganho_total,
    corridas,
    horas,
    km,
    {{ divide('ganhos + promocoes', 'corridas') }}      as r_por_corrida,
    {{ divide('promocoes', 'ganhos + promocoes') }}     as pct_bonus,
    {{ divide('ganhos + promocoes', 'horas') }}         as ganho_hora
from {{ ref('int_turno_apps') }}
