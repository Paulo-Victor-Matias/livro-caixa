{{ config(severity='warn') }}
-- Consumo fora de 3 a 30 km/L indica erro de digitação no abastecimento.
select * from {{ ref('int_ciclos_tanque') }}
where consumo_km_l not between 3 and 30
