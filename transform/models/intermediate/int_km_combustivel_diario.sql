-- Distribui os km e o combustível de cada ciclo pelos dias que ele cobre.
-- É a estimativa de km rodados por dia (uso pessoal + apps) e a competência do combustível.
select
    c.veiculo_id,
    c.ciclo,
    d::date                                              as dia,
    c.km    / (c.data_fim - c.data_inicio + 1)           as km_dia,
    c.valor / (c.data_fim - c.data_inicio + 1)           as combustivel_dia
from {{ ref('int_ciclos_tanque') }} c
cross join lateral generate_series(c.data_inicio, c.data_fim, interval '1 day') d
