-- Método do tanque cheio: abastecimentos parciais acumulam km, litros e valor até o
-- próximo tanque cheio, que fecha o ciclo. Cada ciclo fechado dá o consumo real.
with ordenado as (
    select
        *,
        coalesce(sum(case when tanque_cheio then 1 else 0 end) over (
            partition by veiculo_id order by data, hora nulls first, abastecimento_id
            rows between unbounded preceding and 1 preceding
        ), 0) as ciclo
    from {{ ref('stg_abastecimentos') }}
),

ciclos as (
    select
        veiculo_id,
        ciclo,
        max(data)          as data_fim,
        sum(km_rodados)    as km,
        sum(litros)        as litros,
        sum(valor_pago)    as valor,
        count(*)           as abastecimentos,
        bool_or(tanque_cheio) as fechado
    from ordenado
    group by veiculo_id, ciclo
),

fechados as (
    select * from ciclos where fechado
)

select
    veiculo_id,
    ciclo,
    -- o ciclo cobre os dias desde o abastecimento cheio anterior; o primeiro ciclo, a última semana
    least(
        coalesce(lag(data_fim) over (partition by veiculo_id order by ciclo) + 1, data_fim - 6),
        data_fim
    )                         as data_inicio,
    data_fim,
    km::numeric(10, 1)                   as km,
    litros::numeric(10, 2)               as litros,
    valor::numeric(12, 2)                as valor,
    abastecimentos,
    round(km / litros, 2)::numeric(6, 2)  as consumo_km_l,
    round(valor / km, 4)::numeric(8, 4)  as custo_km
from fechados
