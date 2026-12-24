-- Um dia por linha, para o relatório da semana e do mês (Painel → 📒 Relatório), no estilo do e-mail
-- semanal da Uber, mas descontando o que o carro custou para rodar aqueles km.
-- Custos pela visão caixa: km dos turnos × custo por km do dia (combustível, desgaste do plano de
-- manutenção e fixos, que já trazem seguro, parcela, celular e as despesas eventuais diluídas por km).
-- Por isso as despesas pagas no dia aparecem só como informação (caixa_saiu), sem somar no lucro.
with turnos as (
    select
        data,
        count(*)                                        as turnos,
        sum(ganhos_corridas)                            as ganhos_corridas,
        sum(promocoes)                                  as promocoes,
        sum(qtd_corridas)                               as corridas,
        sum(horas)                                      as horas,
        sum(km)                                         as km_turnos,
        count(*) filter (where km_estimado)             as turnos_km_estimado,
        count(*) filter (where not tem_km)              as turnos_sem_km,
        sum(custo_combustivel)                          as custo_combustivel,
        sum(custo_desgaste)                             as custo_desgaste,
        sum(custo_fixo)                                 as custo_fixo
    from {{ ref('fct_turnos') }}
    where encerrado
    group by data
),

apps as (
    select
        data,
        sum(ganhos) filter (where app = 'Uber')         as ganhos_uber,
        sum(ganhos) filter (where app = '99')           as ganhos_99,
        sum(ganhos) filter (where app = 'Uber + 99')    as ganhos_sem_separacao
    from {{ ref('fct_turno_apps') }}
    group by data
),

extras as (
    select data, sum(valor) as ganhos_extras
    from {{ ref('stg_lancamentos') }}
    where tipo = 'receita' and status = 'realizado' and centro_custo = 'Carro'
    group by data
),

caixa as (
    select data, sum(valor) as caixa_saiu
    from {{ ref('stg_lancamentos') }}
    where tipo = 'despesa' and status = 'realizado' and centro_custo = 'Carro'
    group by data
),

importadas as (  -- corridas do relatório da Uber/99, no dia do turno em que caíram
    select
        i.data_ref                                                  as data,
        count(*)                                                    as corridas_importadas,
        sum(c.km)                                                   as km_passageiro,
        sum(c.ganho) filter (where c.app = 'Uber' and c.valor_passageiro > 0)            as uber_ganho_com_tarifa,
        sum(c.valor_passageiro) filter (where c.app = 'Uber' and c.valor_passageiro > 0) as uber_tarifa
    from {{ ref('int_importados_turno') }} i
    join {{ ref('stg_corridas') }} c on c.corrida_id = i.id
    where i.tipo = 'corrida' and i.turno_id is not null
    group by i.data_ref
),

dias as (
    select data from turnos
    union select data from extras
    union select data from caixa
)

select
    d.data,
    date_trunc('week', d.data)::date                                  as semana,
    date_trunc('month', d.data)::date                                 as mes,
    coalesce(t.turnos, 0)                                             as turnos,
    coalesce(a.ganhos_uber, 0)                                        as ganhos_uber,
    coalesce(a.ganhos_99, 0)                                          as ganhos_99,
    coalesce(a.ganhos_sem_separacao, 0)                               as ganhos_sem_separacao,
    coalesce(t.ganhos_corridas, 0)                                    as ganhos_corridas,
    coalesce(t.promocoes, 0)                                          as promocoes,
    coalesce(e.ganhos_extras, 0)                                      as ganhos_extras,
    coalesce(t.ganhos_corridas, 0) + coalesce(t.promocoes, 0) + coalesce(e.ganhos_extras, 0) as ganho_total,
    t.corridas,
    t.horas,
    t.km_turnos,
    coalesce(t.turnos_km_estimado, 0)                                 as turnos_km_estimado,
    coalesce(t.turnos_sem_km, 0)                                      as turnos_sem_km,
    coalesce(t.custo_combustivel, 0)                                  as custo_combustivel,
    coalesce(t.custo_desgaste, 0)                                     as custo_desgaste,
    coalesce(t.custo_fixo, 0)                                         as custo_fixo,
    coalesce(t.ganhos_corridas, 0) + coalesce(t.promocoes, 0) + coalesce(e.ganhos_extras, 0)
        - coalesce(t.custo_combustivel, 0)                            as lucro_apos_combustivel,
    coalesce(t.ganhos_corridas, 0) + coalesce(t.promocoes, 0) + coalesce(e.ganhos_extras, 0)
        - coalesce(t.custo_combustivel, 0) - coalesce(t.custo_desgaste, 0) - coalesce(t.custo_fixo, 0) as lucro,
    coalesce(c.caixa_saiu, 0)                                         as caixa_saiu,
    coalesce(i.corridas_importadas, 0)                                as corridas_importadas,
    i.km_passageiro,
    i.uber_ganho_com_tarifa,
    i.uber_tarifa
from dias d
left join turnos t using (data)
left join apps a using (data)
left join extras e using (data)
left join caixa c using (data)
left join importadas i using (data)
