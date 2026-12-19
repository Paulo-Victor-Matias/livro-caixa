-- O que buscar: ponto de equilíbrio, piso de aceite, meta de ganho por hora e melhores escolhas.
with par as (select * from {{ ref('stg_parametros') }}),
custo as (
    select coalesce(sum(r_por_km), 0) as custo_km_total,
           coalesce(sum(r_por_km) filter (where tipo = 'Variável'), 0) as custo_km_variavel
    from {{ ref('mart_composicao_custo_km') }}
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
    o.ocupacao,
    o.ocupacao_medida,
    {{ divide('c.custo_km_total', 'o.ocupacao') }}                        as equilibrio_km,
    {{ divide('c.custo_km_total', 'o.ocupacao') }} + par.margem_minima_km as piso_km,
    {{ divide('c.custo_km_total', 'o.ocupacao') }} + par.margem_boa_km    as boa_km,
    par.meta_lucro_hora,
    par.meta_lucro_hora + ch.custo_hora                                   as meta_ganho_hora,
    ch.lucro_hora,
    ch.ganho_hora,
    b.usa_lucro                                                           as ranking_por_lucro,
    (select avg(tx.custos_fixos_dia) from {{ ref('int_taxas_custo_diarias') }} tx
      where tx.dia between current_date - 29 and current_date
        and tx.veiculo_id = (select min(veiculo_id) from {{ ref('stg_veiculos') }} where ativo)
    )                                                                     as fixos_dia,
    par.percentual_fixo_app,
    (select grupo from faixas where valor is not null order by valor desc limit 1)     as melhor_faixa,
    (select grupo from dias where valor is not null order by valor desc limit 1)       as melhor_dia,
    (select grupo from categorias where valor is not null order by valor desc limit 1) as melhor_categoria,
    par.janela_dias
from custo c
cross join {{ ref('int_ocupacao') }} o
cross join par
cross join custo_hora ch
cross join base_ranking b
