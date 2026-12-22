select
    l.id                    as lancamento_id,
    l.data,
    l.descricao,
    l.valor,
    l.tipo,
    case when l.tipo = 'receita' then l.valor else -l.valor end as valor_com_sinal,
    cat.nome                as categoria,
    cat.grupo,
    cc.nome                 as centro_custo,
    ct.nome                 as conta,
    l.veiculo_id,
    l.forma_pagamento,
    l.status,
    l.rateio,
    l.competencia_inicio,
    l.competencia_fim,
    l.vida_util_km,
    l.origem,
    l.plano_id
from {{ source('raw', 'lancamentos') }} l
join {{ source('raw', 'categorias') }} cat on cat.id = l.categoria_id
join {{ source('raw', 'centros_custo') }} cc on cc.id = l.centro_custo_id
left join {{ source('raw', 'contas') }} ct on ct.id = l.conta_id
