-- Custo de rodar 1 km hoje, item por item (visão caixa).
-- Tudo vira R$/km do carro inteiro (pessoal + apps): os custos por tempo (seguro, IPVA, parcela,
-- bateria) são divididos pelos km que o carro roda por dia, medidos nos abastecimentos.
-- Assim cada km, seja de corrida ou pessoal, carrega a sua parte, e a parte dos apps sai sozinha.
--
-- origem: combustivel | plano_km | por_km | plano_tempo | periodo | eventual | economico
with par as (select * from {{ ref('stg_parametros') }}),
km as (select * from {{ ref('int_km_medias') }}),
veiculo as (select * from {{ ref('stg_veiculos') }} where ativo order by veiculo_id limit 1),

combustivel as (
    select coalesce(
        (select tc.custo_combustivel_km from {{ ref('int_taxa_combustivel_diaria') }} tc
          join veiculo v using (veiculo_id) where tc.dia = current_date),
        par.custo_combustivel_padrao_km) as r_por_km
    from par
),

plano as (
    select p.* from {{ ref('stg_manutencao_plano') }} p where p.ativo
),

periodo as (
    -- custos com período ativo hoje; contas mensais que venceram há pouco (ex.: a parcela do mês
    -- passado, enquanto a deste mês não é lançada) continuam valendo, sem contar duas vezes
    select l.lancamento_id, l.categoria, l.descricao,
           l.valor / (l.competencia_fim - l.competencia_inicio + 1) as por_dia
    from {{ ref('stg_lancamentos') }} l
    where l.rateio = 'periodo' and l.tipo = 'despesa' and l.centro_custo = 'Carro'
      and (
          current_date between l.competencia_inicio and l.competencia_fim
          or (l.competencia_fim between current_date - 35 and current_date - 1
              and l.competencia_fim - l.competencia_inicio <= 62
              and not exists (
                  select 1 from {{ ref('stg_lancamentos') }} n
                  where n.rateio = 'periodo' and n.categoria = l.categoria and n.lancamento_id <> l.lancamento_id
                    and current_date between n.competencia_inicio and n.competencia_fim))
      )
),

eventuais as (
    -- gastos que entram de uma vez (corretiva, multa, estacionamento, lanche): média por dia da janela
    select l.categoria, sum(l.valor) / max(km.dias_janela) as por_dia, count(*) as lancamentos
    from {{ ref('stg_lancamentos') }} l, km
    where l.rateio = 'na_data' and l.tipo = 'despesa' and l.centro_custo = 'Carro' and l.status = 'realizado'
      and l.categoria <> 'Combustível' and l.data > current_date - km.dias_janela
    group by l.categoria
)

select 'Variável' as tipo, 'combustivel' as origem, 'Combustível' as componente,
       'Média dos 3 últimos tanques cheios' as detalhe, c.r_por_km, null::numeric as por_dia
from combustivel c

union all
select 'Variável', 'plano_km', p.item,
       'R$ ' || replace(to_char(p.preco, 'FM999990.00'), '.', ',') || ' a cada '
           || replace(to_char(p.vida_km, 'FM999G999'), ',', '.') || ' km',
       p.custo_km, null
from plano p where p.base = 'km'

union all
select 'Variável', 'por_km', i.categoria, i.descricao || case when i.status = 'previsto' then ' (reserva)' else '' end,
       i.custo_km, null
from {{ ref('int_itens_por_km') }} i join veiculo v using (veiculo_id)
where i.data <= current_date and (i.esgotado_em is null or i.esgotado_em >= current_date)

union all
select 'Fixo', 'plano_tempo', p.item,
       'R$ ' || replace(to_char(p.preco, 'FM999990.00'), '.', ',') || ' a cada '
           || replace(to_char(p.vida_meses, 'FM990'), '.', ',') || ' meses',
       p.custo_dia / km.km_dia_medio, p.custo_dia
from plano p cross join km where p.base = 'tempo'

union all
select 'Fixo', 'periodo', p.categoria, p.descricao, p.por_dia / km.km_dia_medio, p.por_dia
from periodo p cross join km

union all
select 'Eventual', 'eventual', e.categoria,
       e.lancamentos || ' lançamento(s) nos últimos ' || km.dias_janela || ' dias',
       e.por_dia / km.km_dia_medio, e.por_dia
from eventuais e cross join km

union all
select 'Econômico', 'economico', 'Depreciação do carro', 'Perda de valor até a venda',
       v.depreciacao_dia / km.km_dia_medio, v.depreciacao_dia
from veiculo v cross join km cross join par
where par.incluir_custos_economicos = 1 and v.depreciacao_dia > 0

union all
select 'Econômico', 'economico', 'Custo de oportunidade', 'Rendimento que o dinheiro do carro teria',
       v.oportunidade_dia / km.km_dia_medio, v.oportunidade_dia
from veiculo v cross join km cross join par
where par.incluir_custos_economicos = 1 and v.oportunidade_dia > 0
