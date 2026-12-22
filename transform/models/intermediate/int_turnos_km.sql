-- Turnos com km: o medido pelo odômetro ou, sem odômetro, horas × km por hora dos turnos medidos.
select
    t.*,
    coalesce(t.km, case when t.encerrado then t.horas * k.km_por_hora end) as km_usado,
    t.km is null and t.encerrado and k.km_por_hora is not null           as km_estimado
from {{ ref('stg_turnos') }} t
cross join {{ ref('int_km_medias') }} k
