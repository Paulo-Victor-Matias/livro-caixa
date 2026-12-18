-- Resultado do mês (DRE) nos dois regimes, por centro de custo e grupo.
select date_trunc('month', dia)::date as mes, 'Competência' as regime, centro_custo, grupo, categoria,
       sum(valor) as valor
from {{ ref('fct_competencia_diaria') }}
group by 1, 2, 3, 4, 5

union all

select date_trunc('month', dia)::date, 'Caixa', centro_custo, grupo, categoria, sum(valor)
from {{ ref('fct_caixa') }}
group by 1, 2, 3, 4, 5
