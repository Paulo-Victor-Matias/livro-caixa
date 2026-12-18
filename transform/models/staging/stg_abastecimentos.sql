select
    a.id as abastecimento_id,
    a.lancamento_id,
    a.veiculo_id,
    a.data,
    a.hora,
    a.km_rodados,
    a.litros,
    a.preco_litro,
    l.valor as valor_pago,
    a.tanque_cheio,
    a.combustivel
from {{ source('raw', 'abastecimentos') }} a
join {{ source('raw', 'lancamentos') }} l on l.id = a.lancamento_id
