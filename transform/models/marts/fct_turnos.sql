-- Um turno por linha, com todos os custos alocados e o lucro.
with turnos as (
    select * from {{ ref('stg_turnos') }}
),

por_dia as (
    select veiculo_id, data, count(*) as turnos_no_dia
    from turnos
    group by 1, 2
),

custos as (
    select
        t.*,
        tx.custo_combustivel_km,
        tx.desgaste_km,
        t.km * tx.custo_combustivel_km                                 as custo_combustivel,
        t.km * tx.desgaste_km                                          as custo_desgaste,
        tx.custos_fixos_dia * par.percentual_fixo_app / pd.turnos_no_dia as custo_fixo
    from turnos t
    join por_dia pd using (veiculo_id, data)
    cross join {{ ref('stg_parametros') }} par
    left join {{ ref('int_taxas_custo_diarias') }} tx on tx.veiculo_id = t.veiculo_id and tx.dia = t.data
)

select
    *,
    ganho_total - custo_combustivel - custo_desgaste                 as lucro_operacional,
    ganho_total - custo_combustivel - custo_desgaste - custo_fixo    as lucro,
    {{ divide('ganho_total - custo_combustivel - custo_desgaste - custo_fixo', 'horas') }} as lucro_hora,
    {{ divide('ganho_total', 'horas') }}                              as ganho_hora,
    {{ divide('ganho_total', 'km') }}                                 as r_por_km
from custos
