-- O que buscar: as faixas de aceite por km do card, a meta de ganho por hora e as melhores escolhas.
--   recusar = só o custo variável (abaixo disso a corrida não paga nem o combustível e o desgaste)
--   piso    = custo total do km (variável + fixos diluídos pelos km que o carro roda)
--   boa     = piso + margem fixa por km            (opção A)
--   boa_meta= piso + meta de lucro/h ÷ km por hora (opção B)
-- Tudo dividido pelo fator do card, porque nem todo km rodado aparece no R$/km da oferta.
with par as (select * from {{ ref('stg_parametros') }}),
km as (select * from {{ ref('int_km_medias') }}),
custo as (
    select coalesce(sum(r_por_km), 0) as custo_km_total,
           coalesce(sum(r_por_km) filter (where tipo = 'Variável'), 0) as custo_km_variavel,
           coalesce(sum(r_por_km) filter (where tipo <> 'Variável'), 0) as custo_km_fixo,
           coalesce(sum(por_dia) filter (where tipo <> 'Variável'), 0)  as fixos_dia
    from {{ ref('int_custo_km_itens') }}
),
uso as (
    -- parte dos km do carro que foi nos apps (km dos turnos ÷ km totais, nos dias medidos)
    select {{ divide('sum(t.km_usado)', 'sum(k.km)') }} as parte_apps
    from (select dia, sum(km_dia) as km from {{ ref('int_km_combustivel_diario') }}, par
          where dia > current_date - par.janela_dias group by dia) k
    left join (select data, sum(km_usado) as km_usado from {{ ref('int_turnos_km') }} group by data) t
        on t.data = k.dia
),
janela as (
    select t.* from {{ ref('fct_turnos') }} t, par
    where t.encerrado and t.data > current_date - par.janela_dias
),
com_km as (select * from janela where tem_km),
custo_hora as (
    select {{ divide('sum(ganho_total - lucro)', 'sum(horas)') }} as custo_hora,
           {{ divide('sum(lucro)', 'sum(horas)') }}               as lucro_hora,
           (select {{ divide('sum(ganho_total)', 'sum(horas)') }} from janela) as ganho_hora
    from com_km
),
base_ranking as (
    select (select count(*) from com_km) > 0 as usa_lucro
),
faixas as (
    select faixa_horaria as grupo,
           case when b.usa_lucro then {{ divide('sum(lucro) filter (where tem_km)', 'sum(horas) filter (where tem_km)') }}
                else {{ divide('sum(ganho_total)', 'sum(horas)') }} end as valor
    from janela, base_ranking b group by 1, b.usa_lucro
),
dias as (
    select dia_semana as grupo,
           case when b.usa_lucro then {{ divide('sum(lucro) filter (where tem_km)', 'sum(horas) filter (where tem_km)') }}
                else {{ divide('sum(ganho_total)', 'sum(horas)') }} end as valor
    from janela, base_ranking b group by 1, b.usa_lucro
),
categorias as (
    select categoria as grupo,
           coalesce({{ divide('sum(ganho) filter (where minutos is not null) * 60', 'sum(minutos)') }}, avg(ganho)) as valor
    from {{ ref('fct_corridas') }}, par
    where data > current_date - par.janela_dias
    group by 1
)

select
    c.custo_km_total,
    c.custo_km_variavel,
    c.custo_km_fixo,
    o.ocupacao,
    o.ocupacao_medida,
    {{ divide('c.custo_km_variavel', 'o.ocupacao') }}                     as recusar_km,
    {{ divide('c.custo_km_total', 'o.ocupacao') }}                        as piso_km,
    {{ divide('c.custo_km_total', 'o.ocupacao') }} + par.margem_boa_km    as boa_km,
    {{ divide('c.custo_km_total', 'o.ocupacao') }}
        + {{ divide('par.meta_lucro_hora', 'km.km_por_hora * o.ocupacao') }} as boa_meta_km,
    par.margem_boa_km,
    km.km_dia_medio * 30.4                                                as km_mes,
    km.km_dia_medido,
    km.km_por_hora,
    km.turnos_com_odometro,
    u.parte_apps,
    par.meta_lucro_hora,
    par.meta_lucro_hora + ch.custo_hora                                   as meta_ganho_hora,
    ch.lucro_hora,
    ch.ganho_hora,
    b.usa_lucro                                                           as ranking_por_lucro,
    c.fixos_dia,
    (select grupo from faixas where valor is not null order by valor desc limit 1)     as melhor_faixa,
    (select grupo from dias where valor is not null order by valor desc limit 1)       as melhor_dia,
    (select grupo from categorias where valor is not null order by valor desc limit 1) as melhor_categoria,
    par.janela_dias
from custo c
cross join {{ ref('int_ocupacao') }} o
cross join par
cross join custo_hora ch
cross join base_ranking b
cross join km
cross join uso u
