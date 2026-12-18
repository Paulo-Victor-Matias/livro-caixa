-- Para cada veículo e dia: quanto custa rodar 1 km (variáveis) e quanto custa o dia (fixos).
with veiculo_padrao as (
    select min(veiculo_id) as veiculo_id from {{ ref('stg_veiculos') }} where ativo
),

desgaste as (
    select v.veiculo_id, cal.dia, sum(i.custo_km) as desgaste_km
    from {{ ref('stg_veiculos') }} v
    cross join {{ ref('int_calendario') }} cal
    join {{ ref('int_itens_por_km') }} i
        on i.veiculo_id = v.veiculo_id
       and i.data <= cal.dia
       and (i.esgotado_em is null or cal.dia <= i.esgotado_em)
    group by 1, 2
),

fixos as (
    -- custos de período do centro Carro; sem veículo informado, vão para o veículo ativo
    select coalesce(l.veiculo_id, vp.veiculo_id) as veiculo_id, p.dia, sum(p.valor_alocado) as fixos_periodo_dia
    from {{ ref('int_alocacao_periodo') }} p
    join {{ ref('stg_lancamentos') }} l using (lancamento_id)
    cross join veiculo_padrao vp
    where l.centro_custo = 'Carro' and l.tipo = 'despesa'
    group by 1, 2
)

select
    v.veiculo_id,
    cal.dia,
    coalesce(tc.custo_combustivel_km, par.custo_combustivel_padrao_km)  as custo_combustivel_km,
    coalesce(d.desgaste_km, 0)                                          as desgaste_km,
    coalesce(f.fixos_periodo_dia, 0)                                    as fixos_periodo_dia,
    v.depreciacao_dia,
    v.oportunidade_dia,
    coalesce(f.fixos_periodo_dia, 0)
        + par.incluir_custos_economicos * (v.depreciacao_dia + v.oportunidade_dia) as custos_fixos_dia
from {{ ref('stg_veiculos') }} v
cross join {{ ref('int_calendario') }} cal
cross join {{ ref('stg_parametros') }} par
left join {{ ref('int_taxa_combustivel_diaria') }} tc on tc.veiculo_id = v.veiculo_id and tc.dia = cal.dia
left join desgaste d on d.veiculo_id = v.veiculo_id and d.dia = cal.dia
left join fixos f on f.veiculo_id = v.veiculo_id and f.dia = cal.dia
