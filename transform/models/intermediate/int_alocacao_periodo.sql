-- Custos de período (seguro, IPVA, plano de celular): valor dividido igualmente pelos dias de vigência.
select
    l.lancamento_id,
    d::date                                                        as dia,
    l.valor / (l.competencia_fim - l.competencia_inicio + 1)       as valor_alocado
from {{ ref('stg_lancamentos') }} l
cross join lateral generate_series(l.competencia_inicio, l.competencia_fim, interval '1 day') d
where l.rateio = 'periodo'
