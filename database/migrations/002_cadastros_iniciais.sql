-- Cadastros iniciais (idempotente). Pode editar e acrescentar pelo app.

insert into raw.centros_custo (nome) values ('Carro'), ('Casa'), ('Pessoal')
on conflict (nome) do nothing;

insert into raw.contas (nome, tipo) values
    ('Conta corrente', 'conta_corrente'),
    ('Cartão de crédito', 'cartao_credito'),
    ('Dinheiro', 'dinheiro'),
    ('Carteira Uber', 'carteira_app'),
    ('Carteira 99', 'carteira_app')
on conflict (nome) do nothing;

insert into raw.categorias (nome, tipo, grupo, centro_custo_id, rateio_sugerido)
select c.nome, c.tipo, c.grupo, cc.id, c.rateio
from (values
    -- Carro: despesas
    ('Combustível',              'despesa', 'Combustível',        'Carro',   'consumo'),
    ('Manutenção preventiva',    'despesa', 'Manutenção e pneus', 'Carro',   'por_km'),
    ('Pneus',                    'despesa', 'Manutenção e pneus', 'Carro',   'por_km'),
    ('Manutenção corretiva',     'despesa', 'Manutenção e pneus', 'Carro',   'na_data'),
    ('Seguro',                   'despesa', 'Seguro e documentos','Carro',   'periodo'),
    ('IPVA e licenciamento',     'despesa', 'Seguro e documentos','Carro',   'periodo'),
    ('Financiamento do carro',   'despesa', 'Financiamento',      'Carro',   'na_data'),
    ('Lavagem e limpeza',        'despesa', 'Outros do carro',    'Carro',   'periodo'),
    ('Estacionamento e pedágio', 'despesa', 'Outros do carro',    'Carro',   'na_data'),
    ('Multas',                   'despesa', 'Outros do carro',    'Carro',   'na_data'),
    ('Celular e internet (app)', 'despesa', 'Outros do carro',    'Carro',   'periodo'),
    -- Carro: receitas extras (as corridas vêm dos turnos)
    ('Outras receitas do carro', 'receita', 'Receitas',           'Carro',   'na_data'),
    -- Casa
    ('Aluguel ou prestação',     'despesa', 'Moradia',            'Casa',    'na_data'),
    ('Energia, água e gás',      'despesa', 'Moradia',            'Casa',    'na_data'),
    ('Internet e telefone',      'despesa', 'Moradia',            'Casa',    'na_data'),
    ('Mercado',                  'despesa', 'Alimentação',        'Casa',    'na_data'),
    ('Escola dos filhos',        'despesa', 'Educação',           'Casa',    'na_data'),
    -- Pessoal
    ('Saúde',                    'despesa', 'Saúde',              'Pessoal', 'na_data'),
    ('Educação',                 'despesa', 'Educação',           'Pessoal', 'na_data'),
    ('Lazer',                    'despesa', 'Lazer',              'Pessoal', 'na_data'),
    ('Salário',                  'receita', 'Receitas',           'Pessoal', 'na_data'),
    ('Outras receitas',          'receita', 'Receitas',           'Pessoal', 'na_data')
) as c(nome, tipo, grupo, centro, rateio)
join raw.centros_custo cc on cc.nome = c.centro
on conflict (nome, tipo) do nothing;

insert into raw.parametros (chave, valor, descricao) values
    ('percentual_fixo_app', 0.5, 'Parte dos custos fixos do carro atribuída aos apps (0 a 1)'),
    ('incluir_custos_economicos', 1, '1 = inclui depreciação e custo de oportunidade no custo por km'),
    ('ocupacao_padrao', 0.7, 'Fração dos km rodados com passageiro, usada até haver dados'),
    ('margem_minima_km', 0.15, 'R$/km acima do equilíbrio para aceitar uma corrida'),
    ('margem_boa_km', 0.25, 'R$/km acima do equilíbrio para considerar a corrida boa'),
    ('custo_combustivel_padrao_km', 0.42, 'R$/km de combustível até existir o primeiro tanque cheio'),
    ('meta_lucro_hora', 25, 'Lucro por hora que você quer alcançar'),
    ('janela_dias', 90, 'Dias usados para médias da recomendação')
on conflict (chave) do nothing;
