-- Conferência: o que foi lançado nos turnos x o que veio dos relatórios dos apps, por dia e app.
-- Corridas e promoções importadas contam no dia do turno em que caíram (a corrida depois da
-- meia-noite fica no turno da noite anterior). Turno "Uber + 99" entra separado por app quando dá
-- (int_turno_apps); sem separação, fica na linha "Uber + 99".
with lancado as (
    select data, app, sum(ganhos) as lancado_corridas, sum(promocoes) as lancado_promocoes
    from {{ ref('int_turno_apps') }} group by 1, 2
),
abertos as (  -- turno ainda aberto: o que já foi lançado nele
    select data, app, sum(ganhos_corridas) as lancado_corridas, sum(promocoes) as lancado_promocoes
    from {{ ref('stg_turnos') }} where not encerrado group by 1, 2
),
lancado_total as (
    select data, app, sum(lancado_corridas) as lancado_corridas, sum(lancado_promocoes) as lancado_promocoes
    from (select * from lancado union all select * from abertos) x group by 1, 2
),
corridas as (
    select data_ref as data, app, sum(valor) as relatorio_corridas, count(*) as corridas_relatorio
    from {{ ref('int_importados_turno') }} where tipo = 'corrida' group by 1, 2
),
promos as (
    select data_ref as data, app, sum(valor) as relatorio_promocoes
    from {{ ref('int_importados_turno') }} where tipo = 'promocao' group by 1, 2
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
from lancado_total l
full join corridas c using (data, app)
full join promos p using (data, app)
