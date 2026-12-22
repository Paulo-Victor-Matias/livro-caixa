-- Transparência: de onde vem cada centavo do custo por km de hoje, item por item.
select tipo, origem, componente, detalhe, r_por_km, por_dia
from {{ ref('int_custo_km_itens') }}
where r_por_km > 0
