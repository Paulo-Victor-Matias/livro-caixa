-- Custo por km de verdade (visão caixa):
-- 1) Plano de manutenção: itens de desgaste com preço e vida útil, que entram no custo por km
--    mesmo antes de serem trocados. Ao registrar a troca, o valor real substitui a estimativa.
-- 2) Cada categoria sabe "quanto tempo dura" (ex.: IPVA 12 meses, financiamento 1 mês).
-- 3) Novos parâmetros: km por mês até haver abastecimentos, km até o passageiro.
-- 4) Visão caixa: a parcela do financiamento é o custo do carro; a depreciação sai da conta
--    (contar as duas seria cobrar o carro duas vezes). Dá para religar em Ajustes.

create table if not exists raw.manutencao_plano (
    id                     serial primary key,
    veiculo_id             int references raw.veiculos (id),   -- vazio = veículo ativo
    item                   text not null unique,
    preco                  numeric(10, 2) not null check (preco > 0),
    vida_km                numeric(9, 0) check (vida_km > 0),
    vida_meses             numeric(5, 1) check (vida_meses > 0),
    ultima_troca_data      date,
    ultima_troca_odometro  numeric(9, 1),
    ativo                  boolean not null default true,
    observacao             text,
    atualizado_em          timestamptz not null default now(),
    constraint ck_vida check (vida_km is not null or vida_meses is not null)
);

-- Valores de referência para um carro popular; ajuste ao seu na tela de Manutenção.
insert into raw.manutencao_plano (item, preco, vida_km, vida_meses) values
    ('Óleo e filtro do motor',        250,  10000, null),
    ('Pneus (jogo de 4)',            1400,  40000, null),
    ('Alinhamento e balanceamento',   120,  10000, null),
    ('Pastilhas de freio',            220,  25000, null),
    ('Discos de freio',               450,  50000, null),
    ('Filtros de ar e de cabine',      90,  15000, null),
    ('Velas de ignição',              160,  30000, null),
    ('Correia dentada',               650,  60000, null),
    ('Amortecedores',                1600,  80000, null),
    ('Embreagem',                    1300,  80000, null),
    ('Bateria',                       450,   null,   36),
    ('Palhetas do limpador',           70,   null,   12)
on conflict (item) do nothing;

-- Lançamento de uma troca do plano: entra no caixa no dia; no custo por km quem responde é o plano.
alter table raw.lancamentos add column if not exists plano_id int references raw.manutencao_plano (id);
alter table raw.lancamentos drop constraint if exists lancamentos_rateio_check;
alter table raw.lancamentos add constraint lancamentos_rateio_check
    check (rateio in ('na_data', 'periodo', 'por_km', 'consumo', 'plano'));

-- Pneus e manutenção preventiva passam a ser cobertos pelo plano: o que for lançado nelas entra só no caixa.
alter table raw.categorias drop constraint if exists categorias_rateio_sugerido_check;
alter table raw.categorias add constraint categorias_rateio_sugerido_check
    check (rateio_sugerido in ('na_data', 'periodo', 'por_km', 'consumo', 'plano'));
update raw.categorias set rateio_sugerido = 'plano' where nome in ('Pneus', 'Manutenção preventiva');

-- Quanto tempo cada categoria costuma durar (meses). Vazio = entra de uma vez.
alter table raw.categorias add column if not exists duracao_meses numeric(5, 1);
update raw.categorias set rateio_sugerido = 'periodo', duracao_meses = 12 where nome in ('Seguro', 'IPVA e licenciamento');
update raw.categorias set rateio_sugerido = 'periodo', duracao_meses = 1
 where nome in ('Financiamento do carro', 'Celular e internet (app)', 'Lavagem e limpeza');
update raw.categorias set rateio_sugerido = 'periodo', duracao_meses = 12 where nome = 'Acessórios do carro';

insert into raw.parametros (chave, valor, descricao) values
    ('km_mes_padrao', 3000, 'Km rodados por mês (pessoal + apps) até o histórico de abastecimentos medir'),
    ('km_ate_passageiro', 1.5, 'Km médio até buscar o passageiro (o card da Uber já inclui esse trecho)')
on conflict (chave) do nothing;

-- Visão caixa escolhida: parcela do financiamento no lugar da depreciação.
update raw.parametros set valor = 0 where chave = 'incluir_custos_economicos';
