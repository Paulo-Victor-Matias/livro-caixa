-- Cada turno dividido por app (uma linha por turno × app).
-- Turno de um app só: tudo é daquele app.
-- Turno "Uber + 99": a 99 não tem relatório para baixar, então a divisão sai por diferença do total:
--   1) informado: você digitou a parte da 99 ao encerrar → Uber = total − 99;
--   2) relatório da Uber: há corridas da Uber importadas no dia → Uber = corridas e promoções da Uber
--      ligadas ao turno pelo horário (int_importados_turno) → 99 = total − Uber;
--   3) sem separação: nem um nem outro; o turno fica numa linha "Uber + 99" até você importar.
-- Horas e km não se dividem (os dois apps ficam abertos juntos); só valem no turno de um app só.
with turnos as (
    select * from {{ ref('stg_turnos') }} where encerrado
),

dias_com_relatorio as (
    select distinct data from {{ ref('stg_corridas') }} where app = 'Uber'
),

uber_importado as (
    select
        turno_id,
        sum(valor) filter (where tipo = 'corrida')  as ganhos,
        count(*) filter (where tipo = 'corrida')    as corridas,
        sum(valor) filter (where tipo = 'promocao') as promocoes
    from {{ ref('int_importados_turno') }}
    where app = 'Uber' and turno_id is not null
    group by turno_id
),

noventa_importado as (  -- corridas da 99 do arquivo "Baixar dados" ligadas ao turno
    select turno_id, count(*) as corridas
    from {{ ref('int_importados_turno') }}
    where app = '99' and tipo = 'corrida' and turno_id is not null
    group by turno_id
),

mistos as (
    select
        t.*,
        r.data is not null                   as tem_relatorio,
        case
            when t.ganhos_99 is not null then 'informado'
            when r.data is not null then 'relatorio_uber'
            else 'sem_separacao'
        end                                  as fonte,
        coalesce(u.ganhos, 0)                as uber_ganhos_rel,
        coalesce(u.corridas, 0)              as uber_corridas_rel,
        coalesce(u.promocoes, 0)             as uber_promos_rel,
        n.corridas                           as corridas_99_arquivo
    from turnos t
    left join dias_com_relatorio r on r.data = t.data
    left join uber_importado u on u.turno_id = t.turno_id
    left join noventa_importado n on n.turno_id = t.turno_id
    where t.app = 'Uber + 99'
),

-- Campo a campo: o que você informou; se não informou, total − Uber do relatório (quando há relatório).
-- Promoção sem app informado e sem relatório: dividida na proporção dos ganhos.
-- Corridas: o que você informou; senão as corridas da 99 importadas do arquivo; senão total − Uber.
-- Corridas sem informação: ficam vazias (o R$ por corrida desse turno não entra na conta).
partes_99 as (
    select
        m.*,
        case when ganhos_99 is not null then least(ganhos_99, ganhos_corridas)
             when tem_relatorio then greatest(ganhos_corridas - uber_ganhos_rel, 0) end          as ganhos_99_calc,
        case when promocoes_99 is not null then least(promocoes_99, promocoes)
             when tem_relatorio then greatest(promocoes - uber_promos_rel, 0) end                as promocoes_99_rel,
        case when qtd_corridas is null then null
             when corridas_99 is not null then least(corridas_99, qtd_corridas)
             when corridas_99_arquivo is not null then least(corridas_99_arquivo, qtd_corridas)
             when tem_relatorio then greatest(qtd_corridas - uber_corridas_rel, 0) end           as corridas_99_calc
    from mistos m
),

partes_99_final as (
    select
        p.*,
        coalesce(promocoes_99_rel,
                 round(promocoes * {{ divide('ganhos_99_calc', 'ganhos_corridas') }}, 2), 0)    as promocoes_99_calc
    from partes_99 p
)

-- turnos de um app só
select
    turno_id, data, hora_inicio, mes, app, false as misto, 'turno_unico' as fonte,
    ganhos_corridas as ganhos, promocoes, qtd_corridas as corridas, horas, km_usado as km
from {{ ref('int_turnos_km') }}
where encerrado and app in ('Uber', '99')

union all

-- misto separado: a parte da Uber
select
    turno_id, data, hora_inicio, mes, 'Uber', true, fonte,
    ganhos_corridas - ganhos_99_calc, promocoes - promocoes_99_calc, qtd_corridas - corridas_99_calc,
    null::numeric, null::numeric
from partes_99_final
where fonte <> 'sem_separacao'

union all

-- misto separado: a parte da 99
select
    turno_id, data, hora_inicio, mes, '99', true, fonte,
    ganhos_99_calc, promocoes_99_calc, corridas_99_calc, null::numeric, null::numeric
from partes_99_final
where fonte <> 'sem_separacao'

union all

-- misto ainda sem separação
select
    turno_id, data, hora_inicio, mes, 'Uber + 99', true, fonte,
    ganhos_corridas, promocoes, qtd_corridas, null::numeric, null::numeric
from partes_99_final
where fonte = 'sem_separacao'
