-- O app passa a ser só do trabalho com o carro (Uber e 99).
-- 1) Categorias ganham "ativo" para esconder sem apagar e podem ser criadas por você.
-- 2) Categorias de casa e pessoais saem das telas; as que nunca foram usadas são apagadas.
-- 3) Novas categorias comuns para motorista.

alter table raw.categorias add column if not exists ativo boolean not null default true;
alter table raw.categorias add column if not exists criada_pelo_usuario boolean not null default false;

update raw.categorias c set ativo = false
from raw.centros_custo cc
where cc.id = c.centro_custo_id and cc.nome <> 'Carro';

delete from raw.categorias c
using raw.centros_custo cc
where cc.id = c.centro_custo_id and cc.nome <> 'Carro'
  and not exists (select 1 from raw.lancamentos l where l.categoria_id = c.id);

delete from raw.centros_custo cc
where cc.nome <> 'Carro'
  and not exists (select 1 from raw.categorias c where c.centro_custo_id = cc.id)
  and not exists (select 1 from raw.lancamentos l where l.centro_custo_id = cc.id);

update raw.categorias set nome = 'Outros ganhos' where nome = 'Outras receitas do carro' and tipo = 'receita'
  and not exists (select 1 from raw.categorias where nome = 'Outros ganhos' and tipo = 'receita');

insert into raw.categorias (nome, tipo, grupo, centro_custo_id, rateio_sugerido)
select c.nome, c.tipo, c.grupo, cc.id, c.rateio
from (values
    ('Água e balas para passageiros', 'despesa', 'Outros do carro',   'na_data'),
    ('Alimentação no turno',          'despesa', 'Outros do carro',   'na_data'),
    ('Acessórios do carro',           'despesa', 'Outros do carro',   'na_data'),
    ('Gorjetas',                      'receita', 'Receitas',          'na_data'),
    ('Bônus e incentivos',            'receita', 'Receitas',          'na_data')
) as c(nome, tipo, grupo, rateio)
cross join raw.centros_custo cc
where cc.nome = 'Carro'
on conflict (nome, tipo) do nothing;
