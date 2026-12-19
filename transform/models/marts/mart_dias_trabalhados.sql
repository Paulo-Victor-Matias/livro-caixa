-- Um dia trabalhado por linha: a base das projeções e do planejador de metas.
with t as (
    select * from {{ ref('fct_turnos') }} where encerrado
),

faixa_do_dia as (
    -- faixa horária em que o dia teve mais horas rodadas
    select distinct on (data) data, faixa_horaria as faixa_principal
    from t
    group by data, faixa_horaria
    order by data, sum(horas) desc
)

select
    t.data,
    {{ dia_semana('t.data') }}                      as dia_semana,
    count(*)                                        as turnos,
    string_agg(distinct t.app, ', ')                as apps,
    sum(t.horas)                                    as horas,
    sum(t.ganho_total)                              as ganho_total,
    sum(t.qtd_corridas)                             as corridas,
    bool_and(t.tem_km)                              as tem_km,
    sum(t.km)                                       as km,
    sum(t.custo_combustivel)                        as custo_combustivel,
    sum(t.custo_desgaste)                           as custo_desgaste,
    sum(t.custo_fixo)                               as custo_fixo,
    sum(t.lucro_operacional)                        as lucro_operacional,
    sum(t.lucro)                                    as lucro,
    max(f.faixa_principal)                          as faixa_principal
from t
left join faixa_do_dia f using (data)
group by t.data
