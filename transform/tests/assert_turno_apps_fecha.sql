-- Cada turno aparece no máximo uma vez por app, e a soma das partes bate com o total do turno.
select turno_id, app, count(*) from {{ ref('fct_turno_apps') }} group by turno_id, app having count(*) > 1
union all
select a.turno_id, 'soma', count(*)
from {{ ref('fct_turno_apps') }} a
join {{ ref('fct_turnos') }} t using (turno_id)
group by a.turno_id, t.ganho_total
having abs(sum(a.ganho_total) - t.ganho_total) > 0.01
