-- Um dia por linha, do primeiro registro até hoje.
with inicio as (
    select least(
        (select min(data) from {{ ref('stg_lancamentos') }}),
        (select min(data) from {{ ref('stg_turnos') }}),
        (select min(data) from {{ ref('stg_abastecimentos') }} )
    ) as primeiro_dia
)
select d::date as dia
from inicio, generate_series(coalesce(primeiro_dia, current_date), current_date, interval '1 day') d
