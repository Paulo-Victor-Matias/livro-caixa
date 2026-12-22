-- Regime de competência: cada real é registrado no dia em que foi consumido, não no dia em que foi pago.
-- Receitas positivas, despesas negativas.
with lanc as (
    select * from {{ ref('stg_lancamentos') }}
),

combustivel_sem_abastecimento as (
    select l.* from lanc l
    where l.rateio = 'consumo'
      and not exists (select 1 from {{ ref('stg_abastecimentos') }} a where a.lancamento_id = l.lancamento_id)
),

veiculo_ativo as (
    select * from {{ ref('stg_veiculos') }} where ativo
)

select data as dia, lancamento_id, centro_custo, categoria, grupo, veiculo_id, valor_com_sinal as valor, 'na_data' as regra
from lanc where rateio = 'na_data'

union all
select data, lancamento_id, centro_custo, categoria, grupo, veiculo_id, valor_com_sinal, 'na_data'
from combustivel_sem_abastecimento

union all
select p.dia, l.lancamento_id, l.centro_custo, l.categoria, l.grupo, l.veiculo_id,
       sign(l.valor_com_sinal) * p.valor_alocado, 'periodo'
from {{ ref('int_alocacao_periodo') }} p join lanc l using (lancamento_id)

union all
select a.dia, l.lancamento_id, l.centro_custo, l.categoria, l.grupo, l.veiculo_id, -a.valor_alocado, 'por_km'
from {{ ref('int_alocacao_por_km') }} a join lanc l using (lancamento_id)

union all
select dia, null, 'Carro', 'Combustível', 'Combustível', veiculo_id, -combustivel_dia, 'consumo'
from {{ ref('int_km_combustivel_diario') }}

union all
-- plano de manutenção: o desgaste por km entra conforme o carro roda; os itens por tempo, por dia
select k.dia, null, 'Carro', 'Manutenção (plano)', 'Manutenção e pneus', k.veiculo_id,
       -k.km_dia * pk.plano_km, 'plano'
from {{ ref('int_km_combustivel_diario') }} k
cross join (select sum(r_por_km) as plano_km from {{ ref('int_custo_km_itens') }} where origem = 'plano_km') pk
where pk.plano_km > 0

union all
select cal.dia, null, 'Carro', 'Manutenção (plano)', 'Manutenção e pneus', v.veiculo_id, -pt.plano_dia, 'plano'
from {{ ref('int_calendario') }} cal
cross join veiculo_ativo v
cross join (select sum(por_dia) as plano_dia from {{ ref('int_custo_km_itens') }} where origem = 'plano_tempo') pt
where pt.plano_dia > 0

union all
select data, null, 'Carro', 'Corridas ' || app, 'Receitas', veiculo_id, ganho_total, 'turno'
from {{ ref('stg_turnos') }} where ganho_total > 0

union all
select cal.dia, null, 'Carro', 'Depreciação do carro', 'Custos econômicos', v.veiculo_id, -v.depreciacao_dia, 'economico'
from veiculo_ativo v cross join {{ ref('int_calendario') }} cal cross join {{ ref('stg_parametros') }} par
where v.depreciacao_dia > 0 and par.incluir_custos_economicos = 1  -- visão caixa: a parcela já é o custo do carro

union all
select cal.dia, null, 'Carro', 'Custo de oportunidade', 'Custos econômicos', v.veiculo_id, -v.oportunidade_dia, 'economico'
from veiculo_ativo v cross join {{ ref('int_calendario') }} cal cross join {{ ref('stg_parametros') }} par
where v.oportunidade_dia > 0 and par.incluir_custos_economicos = 1
