-- R$/km de combustível válido em cada dia: média ponderada dos 3 últimos ciclos fechados.
with taxa_ciclo as (
    select
        veiculo_id,
        data_fim,
        sum(valor) over w / sum(km) over w                             as custo_km_recente,
        lead(data_fim) over (partition by veiculo_id order by data_fim, ciclo) as proximo_fim
    from {{ ref('int_ciclos_tanque') }}
    window w as (partition by veiculo_id order by data_fim, ciclo rows between 2 preceding and current row)
),

primeira as (
    select distinct on (veiculo_id) veiculo_id, custo_km_recente
    from taxa_ciclo
    order by veiculo_id, data_fim
)

select
    v.veiculo_id,
    cal.dia,
    coalesce(t.custo_km_recente, p.custo_km_recente) as custo_combustivel_km
from {{ ref('stg_veiculos') }} v
cross join {{ ref('int_calendario') }} cal
left join taxa_ciclo t
    on t.veiculo_id = v.veiculo_id
   and cal.dia >= t.data_fim
   and (t.proximo_fim is null or cal.dia < t.proximo_fim)
left join primeira p on p.veiculo_id = v.veiculo_id
