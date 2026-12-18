select
    id as veiculo_id,
    apelido,
    modelo,
    ano,
    combustivel,
    valor_atual,
    valor_residual,
    anos_restantes,
    coalesce(taxa_oportunidade_aa, 0) as taxa_oportunidade_aa,
    ativo,
    -- custos econômicos: não saem do bolso todo dia, mas são reais
    coalesce({{ divide('valor_atual - valor_residual', 'anos_restantes * 365') }}, 0) as depreciacao_dia,
    coalesce(valor_atual * coalesce(taxa_oportunidade_aa, 0) / 365, 0)              as oportunidade_dia
from {{ source('raw', 'veiculos') }}
