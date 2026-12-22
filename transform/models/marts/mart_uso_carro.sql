-- Quanto o carro roda por mês e quanto disso é nos apps (o resto é uso pessoal).
-- Km totais vêm dos abastecimentos (tanque cheio a tanque cheio); km dos apps, dos turnos
-- (odômetro ou estimativa por horas). Mês com tanque ainda aberto aparece como parcial.
with total as (
    select date_trunc('month', dia)::date as mes, sum(km_dia) as km_total, count(*) as dias_medidos
    from {{ ref('int_km_combustivel_diario') }}
    group by 1
),
apps as (
    select mes, sum(km_usado) as km_apps,
           sum(km_usado) filter (where km_estimado) as km_apps_estimado,
           count(*) filter (where encerrado) as turnos
    from {{ ref('int_turnos_km') }}
    group by 1
)
select
    coalesce(t.mes, a.mes)                                     as mes,
    t.km_total,
    t.dias_medidos,
    coalesce(a.km_apps, 0)                                     as km_apps,
    coalesce(a.km_apps_estimado, 0)                            as km_apps_estimado,
    greatest(coalesce(t.km_total, 0) - coalesce(a.km_apps, 0), 0) as km_pessoal,
    {{ divide('a.km_apps', 't.km_total') }}                    as parte_apps,
    coalesce(a.turnos, 0)                                      as turnos
from total t
full join apps a using (mes)
