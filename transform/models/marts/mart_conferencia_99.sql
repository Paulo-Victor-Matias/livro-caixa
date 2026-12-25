-- Conferência dos turnos que têm corridas da 99 importadas (arquivo "Baixar dados").
-- O arquivo da 99 não traz o ganho, então a parte da 99 do turno vem do total lançado (total − Uber,
-- ou o que você informou). Aqui aparecem os turnos em que essa conta não fecha com as corridas:
--   turno_so_uber             corridas da 99 caíram num turno lançado como "Uber"
--   sem_separacao             turno Uber + 99 sem relatório da Uber nem parte da 99 informada
--   parte_99_zerada           há corridas da 99, mas total − Uber deu zero (o total parece só da Uber)
--   parte_99_maior_que_tarifa a parte da 99 passou do que os passageiros pagaram (o total parece ter
--                             ganhos da 99 de outros dias, ou a Uber está incompleta)
with arquivo as (
    select i.turno_id, count(*) as corridas_99, sum(c.valor_passageiro) as pago_passageiros_99
    from {{ ref('int_importados_turno') }} i
    join {{ ref('stg_corridas') }} c on c.corrida_id = i.id
    where i.tipo = 'corrida' and i.app = '99' and i.turno_id is not null
    group by i.turno_id
),

partes as (
    select
        turno_id,
        max(fonte)                                          as fonte,
        sum(ganhos) filter (where app = 'Uber')             as ganhos_uber,
        sum(ganhos) filter (where app = '99')               as ganhos_99
    from {{ ref('int_turno_apps') }}
    group by turno_id
)

select
    t.turno_id,
    t.data,
    t.hora_inicio,
    t.app,
    t.ganhos_corridas                                       as total_lancado,
    p.fonte,
    p.ganhos_uber,
    p.ganhos_99,
    a.corridas_99,
    a.pago_passageiros_99,
    case
        when t.app = 'Uber' then 'turno_so_uber'
        when p.fonte = 'sem_separacao' then 'sem_separacao'
        when t.app = 'Uber + 99' and coalesce(p.ganhos_99, 0) = 0 then 'parte_99_zerada'
        when p.ganhos_99 > a.pago_passageiros_99 then 'parte_99_maior_que_tarifa'
        else 'ok'
    end                                                     as situacao
from arquivo a
join {{ ref('stg_turnos') }} t using (turno_id)
left join partes p using (turno_id)
