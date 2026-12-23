-- Corridas e promoções importadas, cada uma ligada a no máximo um turno (o primeiro cuja janela
-- contém o horário). Promoção sem hora vai para o primeiro turno do dia. Sem turno: turno_id vazio.
with eventos as (
    select 'corrida' as tipo, corrida_id as id, data, hora, app, ganho as valor from {{ ref('stg_corridas') }}
    union all
    select 'promocao', promocao_id, data, hora, app, valor from {{ ref('stg_promocoes') }}
),
pela_hora as (
    select distinct on (e.tipo, e.id) e.tipo, e.id, j.turno_id, j.data as data_turno
    from eventos e
    join {{ ref('int_turnos_janela') }} j
      on e.hora is not null and (e.data + e.hora) between j.janela_inicio and j.janela_fim
    order by e.tipo, e.id, j.janela_inicio
),
sem_hora as (
    select distinct on (e.tipo, e.id) e.tipo, e.id, j.turno_id, j.data as data_turno
    from eventos e
    join {{ ref('int_turnos_janela') }} j on e.hora is null and j.data = e.data
    order by e.tipo, e.id, j.hora_inicio
)
select
    e.*,
    coalesce(h.turno_id, s.turno_id)               as turno_id,
    coalesce(h.data_turno, s.data_turno, e.data)   as data_ref
from eventos e
left join pela_hora h using (tipo, id)
left join sem_hora s using (tipo, id)
