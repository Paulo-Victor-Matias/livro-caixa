with base as (
    select
        id as turno_id,
        veiculo_id,
        data,
        app,
        hora_inicio,
        hora_fim,
        odometro_inicio,
        odometro_fim,
        coalesce(ganhos_corridas, 0) as ganhos_corridas,
        coalesce(promocoes, 0)       as promocoes,
        qtd_corridas,
        ganhos_99,
        promocoes_99,
        corridas_99,
        observacoes,
        -- turno que passa da meia-noite soma 24 h
        case
            when hora_fim is null then null
            when hora_fim > hora_inicio then extract(epoch from hora_fim - hora_inicio) / 3600
            else extract(epoch from (hora_fim - hora_inicio) + interval '24 hours') / 3600
        end::numeric as horas,
        odometro_fim - odometro_inicio as km
    from {{ source('raw', 'turnos') }}
)

select
    *,
    ganhos_corridas + promocoes      as ganho_total,
    hora_fim is not null             as encerrado,
    km is not null                   as tem_km,
    {{ faixa_horaria('hora_inicio') }} as faixa_horaria,
    {{ dia_semana('data') }}           as dia_semana,
    date_trunc('month', data)::date  as mes
from base
