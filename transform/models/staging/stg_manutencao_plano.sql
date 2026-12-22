-- Itens de desgaste do plano de manutenção, já com o custo por km (itens por km)
-- ou por dia (itens por tempo, como a bateria).
select
    id                                          as plano_id,
    coalesce(veiculo_id, (select min(id) from {{ source('raw', 'veiculos') }} where ativo)) as veiculo_id,
    item,
    preco,
    vida_km,
    vida_meses,
    ultima_troca_data,
    ultima_troca_odometro,
    ativo,
    case when vida_km is not null then 'km' else 'tempo' end as base,
    preco / vida_km                             as custo_km,
    preco / (vida_meses * 30.4)                 as custo_dia
from {{ source('raw', 'manutencao_plano') }}
