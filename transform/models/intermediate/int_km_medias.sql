-- Quanto o carro roda: km por dia (pessoal + apps, pelo histórico de abastecimentos),
-- km por hora de turno (pelos turnos com odômetro) e a parte dos km que é dos apps.
with par as (select * from {{ ref('stg_parametros') }}),

janela as (
    select greatest(current_date - par.janela_dias + 1, coalesce(min(c.dia), current_date)) as inicio
    from par cross join {{ ref('int_calendario') }} c
    group by par.janela_dias
),

ciclos as (
    select k.dia, sum(k.km_dia) as km
    from {{ ref('int_km_combustivel_diario') }} k, janela j
    where k.dia between j.inicio and current_date
    group by k.dia
),

turnos_medidos as (
    select t.*
    from {{ ref('stg_turnos') }} t, janela j
    where t.encerrado and t.tem_km and t.horas > 0 and t.data >= j.inicio
),

turnos_todos_medidos as (
    select * from {{ ref('stg_turnos') }} where encerrado and tem_km and horas > 0
)

select
    coalesce({{ divide('(select sum(km) from ciclos)', '(select count(*) from ciclos)') }},
             par.km_mes_padrao / 30.4)                                 as km_dia_medio,
    (select count(*) from ciclos) > 0                                  as km_dia_medido,
    (select count(*) from ciclos)                                      as dias_com_km,
    coalesce({{ divide('(select sum(km) from turnos_medidos)', '(select sum(horas) from turnos_medidos)') }},
             {{ divide('(select sum(km) from turnos_todos_medidos)', '(select sum(horas) from turnos_todos_medidos)') }})
                                                                       as km_por_hora,
    (select count(*) from turnos_todos_medidos)                        as turnos_com_odometro,
    (select current_date - inicio + 1 from janela)                     as dias_janela
from par
