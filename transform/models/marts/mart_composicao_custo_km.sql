-- Transparência: de onde vem cada centavo do custo por km de hoje, item por item.
with par as (select * from {{ ref('stg_parametros') }}),
veiculo as (select * from {{ ref('stg_veiculos') }} where ativo order by veiculo_id limit 1),
hoje as (
    select tx.* from {{ ref('int_taxas_custo_diarias') }} tx join veiculo v using (veiculo_id)
    where tx.dia = current_date
),
km_app_dia as (
    -- km médio rodado nos apps por dia trabalhado: base para transformar custos fixos em R$/km
    select avg(km) as km_medio
    from (
        select data, sum(km) as km from {{ ref('stg_turnos') }}, par
        where tem_km and data > current_date - par.janela_dias
        group by data
    ) d
),
fator_fixo as (
    select par.percentual_fixo_app / nullif(k.km_medio, 0) as por_km, par.incluir_custos_economicos as econ
    from par, km_app_dia k
)

select 'Variável' as tipo, 'Combustível' as componente, 'Média dos 3 últimos tanques cheios' as detalhe,
       h.custo_combustivel_km as r_por_km
from hoje h

union all
select 'Variável', i.categoria, i.descricao || case when i.status = 'previsto' then ' (provisão)' else '' end,
       i.custo_km
from {{ ref('int_itens_por_km') }} i join veiculo v using (veiculo_id)
where i.data <= current_date and (i.esgotado_em is null or i.esgotado_em >= current_date)

union all
select 'Fixo', l.categoria, l.descricao, p.valor_alocado * f.por_km
from {{ ref('int_alocacao_periodo') }} p
join {{ ref('stg_lancamentos') }} l using (lancamento_id)
cross join fator_fixo f
where p.dia = current_date and l.centro_custo = 'Carro' and l.tipo = 'despesa'

union all
select 'Econômico', 'Depreciação do carro', 'Perda de valor até a venda', v.depreciacao_dia * f.por_km * f.econ
from veiculo v cross join fator_fixo f where v.depreciacao_dia > 0

union all
select 'Econômico', 'Custo de oportunidade', 'Rendimento que o dinheiro do carro teria', v.oportunidade_dia * f.por_km * f.econ
from veiculo v cross join fator_fixo f where v.oportunidade_dia > 0
