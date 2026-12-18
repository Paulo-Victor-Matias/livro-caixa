-- Regime de caixa: o dinheiro na data em que entrou ou saiu. Previstos ficam de fora.
select data as dia, lancamento_id, centro_custo, categoria, grupo, conta, valor_com_sinal as valor
from {{ ref('stg_lancamentos') }}
where status = 'realizado'

union all
select data, null, 'Carro', 'Corridas ' || app, 'Receitas', 'Carteira ' || app, ganho_total
from {{ ref('stg_turnos') }}
where ganho_total > 0
