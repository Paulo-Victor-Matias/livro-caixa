-- Uma linha com todos os parâmetros, para cruzar com qualquer modelo.
select
    max(valor) filter (where chave = 'percentual_fixo_app')          as percentual_fixo_app,
    max(valor) filter (where chave = 'incluir_custos_economicos')    as incluir_custos_economicos,
    max(valor) filter (where chave = 'ocupacao_padrao')              as ocupacao_padrao,
    max(valor) filter (where chave = 'margem_minima_km')             as margem_minima_km,
    max(valor) filter (where chave = 'margem_boa_km')                as margem_boa_km,
    max(valor) filter (where chave = 'custo_combustivel_padrao_km')  as custo_combustivel_padrao_km,
    max(valor) filter (where chave = 'meta_lucro_hora')              as meta_lucro_hora,
    max(valor) filter (where chave = 'janela_dias')::int             as janela_dias,
    coalesce(max(valor) filter (where chave = 'km_mes_padrao'), 3000)    as km_mes_padrao,
    coalesce(max(valor) filter (where chave = 'km_ate_passageiro'), 1.5) as km_ate_passageiro
from {{ source('raw', 'parametros') }}
