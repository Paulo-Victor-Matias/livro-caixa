-- Um item por km nunca pode gerar mais custo do que custou.
select l.lancamento_id, l.valor, sum(a.valor_alocado) as alocado
from {{ ref('stg_lancamentos') }} l
join {{ ref('int_alocacao_por_km') }} a using (lancamento_id)
group by 1, 2
having sum(a.valor_alocado) > l.valor + 0.01
