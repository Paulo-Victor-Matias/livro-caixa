{{ config(severity='warn') }}
-- Turno encerrado com duração zero ou acima de 16 horas é erro de lançamento.
select turno_id, horas from {{ ref('stg_turnos') }}
where encerrado and (horas <= 0 or horas > 16)
