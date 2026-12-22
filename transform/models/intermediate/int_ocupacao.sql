-- Fator do card: quanto dos km rodados nos turnos aparece no R$/km da oferta.
-- O card da Uber conta o km até o passageiro + o km da viagem; o resto (voltar, esperar em movimento) não.
-- Fator = (km das viagens + corridas × km até o passageiro) ÷ km do turno, nos dias com os dois dados.
with par as (select * from {{ ref('stg_parametros') }}),
km_turnos as (
    select data, sum(km) as km
    from {{ ref('stg_turnos') }}, par
    where tem_km and data > current_date - par.janela_dias
    group by data
),
km_corridas as (
    select c.data, sum(c.km) + count(*) * par.km_ate_passageiro as km_card
    from {{ ref('stg_corridas') }} c, par
    where c.km is not null
    group by c.data, par.km_ate_passageiro
),
dias as (
    select t.data, t.km as km_turnos, c.km_card
    from km_turnos t join km_corridas c using (data)
)
select
    least(coalesce({{ divide('(select sum(km_card) from dias)', '(select sum(km_turnos) from dias)') }},
                   par.ocupacao_padrao), 1)    as ocupacao,
    (select count(*) from dias) > 0            as ocupacao_medida,
    (select count(*) from dias)                as dias_medidos
from par
