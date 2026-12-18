-- Camada bronze (schema raw): tudo o que é lançado no app ou importado dos relatórios.
-- Nada aqui é calculado; transformações ficam no dbt (schemas silver e gold).

create schema if not exists raw;

-- Parâmetros de negócio editáveis no app ---------------------------------
create table if not exists raw.parametros (
    chave      text primary key,
    valor      numeric not null,
    descricao  text
);

-- Dimensões do livro-caixa --------------------------------------------------
create table if not exists raw.centros_custo (
    id    smallserial primary key,
    nome  text not null unique                        -- Carro, Casa, Pessoal
);

create table if not exists raw.categorias (
    id                  serial primary key,
    nome                text not null,
    tipo                text not null check (tipo in ('receita', 'despesa')),
    grupo               text not null,                -- agrupa linhas do resultado (DRE)
    centro_custo_id     smallint not null references raw.centros_custo (id),
    rateio_sugerido     text not null default 'na_data'
        check (rateio_sugerido in ('na_data', 'periodo', 'por_km', 'consumo')),
    unique (nome, tipo)
);

create table if not exists raw.contas (
    id    serial primary key,
    nome  text not null unique,
    tipo  text not null check (tipo in ('conta_corrente', 'cartao_credito', 'dinheiro', 'carteira_app', 'poupanca'))
);

create table if not exists raw.veiculos (
    id                    serial primary key,
    apelido               text not null unique,
    modelo                text,
    ano                   int,
    combustivel           text,
    valor_atual           numeric(12, 2),            -- ex.: tabela FIPE hoje
    valor_residual        numeric(12, 2),            -- quanto espera vender no fim do uso
    anos_restantes        numeric(4, 1),             -- por quanto tempo ainda pretende usar
    taxa_oportunidade_aa  numeric(6, 4) default 0,   -- rendimento que o dinheiro do carro teria (ex.: 0.10)
    ativo                 boolean not null default true
);

-- Livro-caixa: um lançamento por entrada ou saída de dinheiro --------------
-- O "rateio" diz como o valor vira custo ao longo do tempo (regime de competência):
--   na_data  -> todo o valor na data do lançamento
--   periodo  -> dividido por dia entre competencia_inicio e competencia_fim (seguro, IPVA)
--   por_km   -> dividido pelos km rodados até a vida útil (pneus, óleo, freios)
--   consumo  -> combustível: vale pelos km rodados desde o abastecimento anterior
create table if not exists raw.lancamentos (
    id                  bigserial primary key,
    data                date not null,
    descricao           text not null,
    valor               numeric(12, 2) not null check (valor > 0),
    tipo                text not null check (tipo in ('receita', 'despesa')),
    categoria_id        int not null references raw.categorias (id),
    centro_custo_id     smallint not null references raw.centros_custo (id),
    conta_id            int references raw.contas (id),
    veiculo_id          int references raw.veiculos (id),
    forma_pagamento     text,
    status              text not null default 'realizado' check (status in ('realizado', 'previsto')),
    rateio              text not null default 'na_data' check (rateio in ('na_data', 'periodo', 'por_km', 'consumo')),
    competencia_inicio  date,
    competencia_fim     date,
    vida_util_km        numeric(10, 1),
    origem              text not null default 'manual',
    chave_origem        text unique,
    criado_em           timestamptz not null default now(),
    constraint ck_periodo check (
        rateio <> 'periodo' or (competencia_inicio is not null and competencia_fim >= competencia_inicio)),
    constraint ck_por_km check (rateio <> 'por_km' or (vida_util_km > 0 and veiculo_id is not null))
);
create index if not exists ix_lancamentos_data on raw.lancamentos (data);

-- Operação do carro e dos apps ------------------------------------------------
create table if not exists raw.abastecimentos (
    id             bigserial primary key,
    lancamento_id  bigint not null unique references raw.lancamentos (id) on delete cascade,
    veiculo_id     int not null references raw.veiculos (id),
    data           date not null,
    hora           time,
    km_rodados     numeric(8, 1) not null check (km_rodados > 0),  -- desde o abastecimento anterior
    litros         numeric(7, 2) not null check (litros > 0),
    preco_litro    numeric(6, 3) not null check (preco_litro > 0),
    tanque_cheio   boolean not null default true,
    combustivel    text
);

create table if not exists raw.turnos (
    id               bigserial primary key,
    veiculo_id       int not null references raw.veiculos (id),
    data             date not null,
    app              text not null check (app in ('Uber', '99', 'Uber + 99')),
    hora_inicio      time not null,
    hora_fim         time,
    odometro_inicio  numeric(9, 1),
    odometro_fim     numeric(9, 1),
    ganhos_corridas  numeric(10, 2) check (ganhos_corridas >= 0),
    promocoes        numeric(10, 2) not null default 0 check (promocoes >= 0),
    qtd_corridas     int check (qtd_corridas >= 0),
    observacoes      text,
    criado_em        timestamptz not null default now(),
    constraint ck_odometro check (odometro_fim is null or odometro_inicio is null or odometro_fim > odometro_inicio)
);

create table if not exists raw.corridas (
    id                bigserial primary key,
    data              date not null,
    hora              time not null,
    app               text not null,
    categoria         text not null,                 -- Uber X, Prioridade, 99Pop...
    ganho             numeric(10, 2) not null,
    km                numeric(7, 2),
    minutos           numeric(7, 1),
    valor_passageiro  numeric(10, 2),
    origem            text not null,                 -- pdf_semanal, csv, exemplo
    chave_unica       text not null unique,
    criado_em         timestamptz not null default now()
);

create table if not exists raw.promocoes (
    id           bigserial primary key,
    data         date not null,
    hora         time,
    app          text not null,
    valor        numeric(10, 2) not null,
    descricao    text,
    chave_unica  text not null unique,
    criado_em    timestamptz not null default now()
);
