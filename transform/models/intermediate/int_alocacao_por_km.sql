-- Itens com vida útil em km (óleo, pneus, freios): o valor vira custo à medida que o carro roda,
-- até completar a vida útil. Ex.: pneus de R$ 1.600 para 40.000 km = R$ 0,04 por km.
with itens as (
    select * from {{ ref('stg_lancamentos') }} where rateio = 'por_km'
),

uso as (
    select
        i.lancamento_id,
        i.veiculo_id,
        i.valor,
        i.vida_util_km,
        k.dia,
        k.km_dia,
        sum(k.km_dia) over (partition by i.lancamento_id order by k.dia) as km_acumulado
    from itens i
    join {{ ref('int_km_combustivel_diario') }} k
        on k.veiculo_id = i.veiculo_id
       and k.dia >= i.data
)

select
    lancamento_id,
    veiculo_id,
    dia,
    km_dia,
    km_acumulado,
    round(least(km_dia, greatest(vida_util_km - (km_acumulado - km_dia), 0)) * valor / vida_util_km, 6)::numeric(14, 6)
        as valor_alocado
from uso
where km_acumulado - km_dia < vida_util_km
