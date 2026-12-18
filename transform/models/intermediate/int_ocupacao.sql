-- Fração dos km rodados com passageiro, nos dias que têm corridas com km e turnos com odômetro.
with par as (select * from {{ ref('stg_parametros') }}),
km_turnos as (
    select data, sum(km) as km
    from {{ ref('stg_turnos') }}, par
    where tem_km and data > current_date - par.janela_dias
    group by data
),
km_corridas as (
    select data, sum(km) as km
    from {{ ref('stg_corridas') }}
    where km is not null
    group by data
),
dias as (
    select t.data, t.km as km_turnos, c.km as km_corridas
    from km_turnos t join km_corridas c using (data)
)
select
    least(coalesce({{ divide('(select sum(km_corridas) from dias)', '(select sum(km_turnos) from dias)') }},
                   par.ocupacao_padrao), 1)    as ocupacao,
    (select count(*) from dias) > 0            as ocupacao_medida,
    (select count(*) from dias)                as dias_medidos
from par
