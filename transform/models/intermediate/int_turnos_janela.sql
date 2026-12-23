-- Janela de horário de cada turno encerrado (com 5 min de folga), para ligar corridas e promoções
-- importadas ao turno. Turno que passa da meia-noite termina no dia seguinte.
select
    turno_id,
    data,
    app,
    hora_inicio,
    (data + hora_inicio) - interval '5 minutes'                                         as janela_inicio,
    (data + hora_fim + case when hora_fim <= hora_inicio then interval '1 day' else interval '0' end)
        + interval '5 minutes'                                                          as janela_fim
from {{ ref('stg_turnos') }}
where encerrado
