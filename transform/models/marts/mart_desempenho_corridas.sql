-- Corridas agregadas por mês e por dimensão (categoria, horário, distância).
{% set dimensoes = {'Categoria': 'categoria', 'Faixa horária': 'faixa_horaria', 'Hora do pedido': 'lpad(hora_do_dia::text, 2, \'0\') || \'h\'', 'Distância': 'faixa_distancia'} %}
with c as (
    select * from {{ ref('fct_corridas') }}
)
{% for nome, coluna in dimensoes.items() %}
select
    mes,
    app,
    '{{ nome }}'                                                     as dimensao,
    {{ coluna }}                                                     as grupo,
    count(*)                                                         as corridas,
    sum(ganho)                                                       as ganho,
    coalesce(sum(ganho) filter (where km is not null), 0)            as ganho_com_km,
    coalesce(sum(km), 0)                                             as km,
    coalesce(sum(ganho) filter (where minutos is not null), 0)       as ganho_com_minutos,
    coalesce(sum(minutos), 0)                                        as minutos,
    coalesce(sum(ganho) filter (where valor_passageiro is not null), 0) as ganho_com_valor_passageiro,
    coalesce(sum(valor_passageiro), 0)                               as valor_passageiro,
    coalesce(sum(lucro_estimado), 0)                                 as lucro_estimado,
    -- corridas com todos os dados (valor pago e km), base da cascata
    coalesce(sum(valor_passageiro) filter (where km is not null), 0) as cascata_passageiro,
    coalesce(sum(ganho) filter (where km is not null and valor_passageiro is not null), 0) as cascata_ganho,
    coalesce(sum(custo_variavel_estimado) filter (where valor_passageiro is not null), 0) as cascata_custo
from c
where {{ coluna }} is not null
group by 1, 2, 3, 4
{% if not loop.last %}union all{% endif %}
{% endfor %}
