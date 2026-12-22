-- Um turno por linha, com todos os custos e o lucro. Cada km do turno carrega o custo de rodar
-- 1 km do carro: combustível, desgaste e a parte dos fixos (que é proporcional aos km rodados).
-- Turno sem odômetro usa km estimado (horas × km por hora dos turnos medidos).
with turnos as (
    select * from {{ ref('int_turnos_km') }}
),

custos as (
    select
        t.turno_id, t.veiculo_id, t.data, t.app, t.hora_inicio, t.hora_fim, t.odometro_inicio, t.odometro_fim,
        t.ganhos_corridas, t.promocoes, t.qtd_corridas, t.observacoes, t.horas,
        t.km_usado                                   as km,
        t.km is not null                             as km_medido,
        t.km_estimado,
        t.ganho_total, t.encerrado,
        t.km_usado is not null                       as tem_km,
        t.faixa_horaria, t.dia_semana, t.mes,
        tx.custo_combustivel_km,
        tx.desgaste_km,
        tx.fixos_km,
        t.km_usado * tx.custo_combustivel_km         as custo_combustivel,
        t.km_usado * tx.desgaste_km                  as custo_desgaste,
        t.km_usado * tx.fixos_km                     as custo_fixo
    from turnos t
    left join {{ ref('int_taxas_custo_diarias') }} tx on tx.veiculo_id = t.veiculo_id and tx.dia = t.data
)

select
    *,
    ganho_total - custo_combustivel - custo_desgaste                 as lucro_operacional,
    ganho_total - custo_combustivel - custo_desgaste - custo_fixo    as lucro,
    {{ divide('ganho_total - custo_combustivel - custo_desgaste - custo_fixo', 'horas') }} as lucro_hora,
    {{ divide('ganho_total', 'horas') }}                              as ganho_hora,
    {{ divide('ganho_total', 'km') }}                                 as r_por_km
from custos
