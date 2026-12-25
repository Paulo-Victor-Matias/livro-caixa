-- Ganho de cada corrida importada.
-- A Uber informa o ganho de cada corrida. A 99 não: o arquivo "Baixar dados" traz só o valor pago
-- pelo passageiro. Para a 99, o ganho é estimado repartindo a parte da 99 do turno (int_turno_apps:
-- o que você informou, ou total − Uber) entre as corridas da 99 daquele turno, na proporção do valor
-- pago. A soma das estimativas fecha com a parte da 99 do turno. Fica sem ganho (e fora das medidas
-- por corrida) a corrida sem turno, sem valor pago, ou de turno em que a parte da 99 deu zero ou passou
-- do que os passageiros pagaram: aí o total lançado não fecha, e a aba Apps mostra o turno para corrigir.
with corridas as (
    select c.*, i.turno_id
    from {{ ref('stg_corridas') }} c
    left join {{ ref('int_importados_turno') }} i on i.tipo = 'corrida' and i.id = c.corrida_id
),

tarifa_turno as (
    select turno_id, sum(valor_passageiro) as tarifa
    from corridas
    where app = '99' and ganho is null and turno_id is not null
    group by turno_id
),

parte_99 as (
    select turno_id, ganhos from {{ ref('int_turno_apps') }} where app = '99'
)

select
    c.corrida_id, c.data, c.hora, c.app, c.categoria,
    coalesce(c.ganho, case when p.ganhos > 0 and p.ganhos <= t.tarifa  -- conta que fecha (mart_conferencia_99)
                           then round(p.ganhos * c.valor_passageiro / t.tarifa, 2) end)        as ganho,
    c.ganho is null                                                                  as ganho_estimado,
    c.km, c.minutos, c.valor_passageiro, c.origem, c.faixa_horaria, c.hora_do_dia, c.faixa_distancia, c.mes,
    c.turno_id
from corridas c
left join tarifa_turno t using (turno_id)
left join parte_99 p using (turno_id)
