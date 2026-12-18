-- Situação de cada item por km: quanto já foi usado e quando esgotou a vida útil.
select
    l.lancamento_id,
    l.veiculo_id,
    l.data,
    l.descricao,
    l.categoria,
    l.status,
    l.valor,
    l.vida_util_km,
    l.valor / l.vida_util_km                                   as custo_km,
    coalesce(max(a.km_acumulado), 0)                           as km_usados,
    min(a.dia) filter (where a.km_acumulado >= l.vida_util_km) as esgotado_em
from {{ ref('stg_lancamentos') }} l
left join {{ ref('int_alocacao_por_km') }} a using (lancamento_id)
where l.rateio = 'por_km'
group by 1, 2, 3, 4, 5, 6, 7, 8
