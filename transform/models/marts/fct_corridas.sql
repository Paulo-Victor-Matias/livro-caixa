-- Uma corrida por linha, em cascata: o que o passageiro pagou, a parte do app,
-- o seu ganho e o custo estimado de rodar com tudo incluído (até o passageiro e os km vazios).
-- Na 99 o ganho é estimado pela parte da 99 do turno (int_corridas_ganho, ganho_estimado = true).
-- Corridas ainda sem ganho (sem turno lançado) ficam de fora até o turno existir.
with veiculo as (
    select min(veiculo_id) as veiculo_id from {{ ref('stg_veiculos') }} where ativo
)

select
    c.*,
    c.valor_passageiro - c.ganho                                      as taxa_app,
    1 - {{ divide('c.ganho', 'c.valor_passageiro') }}                 as pct_taxa_app,
    (c.km + par.km_ate_passageiro) / o.ocupacao                       as km_total_estimado,
    (c.km + par.km_ate_passageiro) / o.ocupacao
        * (tx.custo_combustivel_km + tx.desgaste_km + tx.fixos_km)    as custo_variavel_estimado,
    c.ganho - (c.km + par.km_ate_passageiro) / o.ocupacao
        * (tx.custo_combustivel_km + tx.desgaste_km + tx.fixos_km)    as lucro_estimado,
    {{ divide('c.ganho', 'c.km + par.km_ate_passageiro') }}           as r_por_km_card,
    {{ divide('c.ganho', 'c.km') }}                                   as r_por_km,
    {{ divide('c.ganho * 60', 'c.minutos') }}                         as r_por_hora_em_viagem
from {{ ref('int_corridas_ganho') }} c
cross join {{ ref('int_ocupacao') }} o
cross join {{ ref('stg_parametros') }} par
cross join veiculo v
left join {{ ref('int_taxas_custo_diarias') }} tx on tx.veiculo_id = v.veiculo_id and tx.dia = c.data
where c.ganho is not null
