-- O rateio por período precisa somar exatamente o valor pago.
select l.lancamento_id, l.valor, sum(p.valor_alocado) as alocado
from {{ ref('stg_lancamentos') }} l
join {{ ref('int_alocacao_periodo') }} p using (lancamento_id)
group by 1, 2
having abs(sum(p.valor_alocado) - l.valor) > 0.05
