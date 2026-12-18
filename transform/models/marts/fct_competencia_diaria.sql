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
select data, null, 'Carro', 'Corridas ' || app, 'Receitas', veiculo_id, ganho_total, 'turno'
from {{ ref('stg_turnos') }} where ganho_total > 0

union all
select cal.dia, null, 'Carro', 'Depreciação do carro', 'Custos econômicos', v.veiculo_id, -v.depreciacao_dia, 'economico'
from veiculo_ativo v cross join {{ ref('int_calendario') }} cal where v.depreciacao_dia > 0

union all
select cal.dia, null, 'Carro', 'Custo de oportunidade', 'Custos econômicos', v.veiculo_id, -v.oportunidade_dia, 'economico'
from veiculo_ativo v cross join {{ ref('int_calendario') }} cal where v.oportunidade_dia > 0
