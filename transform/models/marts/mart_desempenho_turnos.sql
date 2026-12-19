-- Turnos agregados por mês e por dimensão (faixa horária, dia da semana, app).
-- Somas, para o app filtrar períodos e calcular as razões sem distorcer médias.
{% set dimensoes = {'Faixa horária': 'faixa_horaria', 'Dia da semana': 'dia_semana', 'App': 'app'} %}
with t as (
    select * from {{ ref('fct_turnos') }} where encerrado
)
{% for nome, coluna in dimensoes.items() %}
select
    mes,
    app,
    '{{ nome }}'                                          as dimensao,
    {{ coluna }}::text                                    as grupo,
    count(*)                                              as turnos,
    sum(horas)                                            as horas,
    sum(ganho_total)                                      as ganho_total,
    count(*) filter (where tem_km)                        as turnos_com_km,
    coalesce(sum(horas) filter (where tem_km), 0)         as horas_com_km,
    coalesce(sum(ganho_total) filter (where tem_km), 0)   as ganho_com_km,
    coalesce(sum(km), 0)                                  as km,
    coalesce(sum(lucro), 0)                               as lucro,
    coalesce(sum(custo_combustivel), 0)                   as custo_combustivel,
    coalesce(sum(custo_desgaste), 0)                      as custo_desgaste,
    coalesce(sum(custo_fixo) filter (where tem_km), 0)    as custo_fixo
from t
group by 1, 2, 3, 4
{% if not loop.last %}union all{% endif %}
{% endfor %}
