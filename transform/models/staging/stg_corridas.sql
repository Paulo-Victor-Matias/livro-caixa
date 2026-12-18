select
    id as corrida_id,
    data,
    hora,
    app,
    categoria,
    ganho,
    km,
    minutos,
    valor_passageiro,
    origem,
    {{ faixa_horaria('hora') }}       as faixa_horaria,
    extract(hour from hora)::int    as hora_do_dia,
    {{ faixa_distancia('km') }}       as faixa_distancia,
    date_trunc('month', data)::date as mes
from {{ source('raw', 'corridas') }}
