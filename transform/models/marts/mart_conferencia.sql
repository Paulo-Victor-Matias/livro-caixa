-- Conferência: o que foi lançado nos turnos x o que veio dos relatórios dos apps, por dia.
with lancado as (
    select data, app, sum(ganhos_corridas) as lancado_corridas, sum(promocoes) as lancado_promocoes
    from {{ ref('stg_turnos') }} group by 1, 2
),
corridas as (
    select data, app, sum(ganho) as relatorio_corridas, count(*) as corridas_relatorio
    from {{ ref('stg_corridas') }} group by 1, 2
),
promos as (
    select data, app, sum(valor) as relatorio_promocoes from {{ ref('stg_promocoes') }} group by 1, 2
)
select
    data,
    app,
    coalesce(l.lancado_corridas, 0)     as lancado_corridas,
    coalesce(l.lancado_promocoes, 0)    as lancado_promocoes,
    coalesce(c.relatorio_corridas, 0)   as relatorio_corridas,
    coalesce(p.relatorio_promocoes, 0)  as relatorio_promocoes,
    coalesce(c.corridas_relatorio, 0)   as corridas_relatorio,
    round(coalesce(l.lancado_corridas, 0) + coalesce(l.lancado_promocoes, 0)
        - coalesce(c.relatorio_corridas, 0) - coalesce(p.relatorio_promocoes, 0), 2) as diferenca
from lancado l
full join corridas c using (data, app)
full join promos p using (data, app)
