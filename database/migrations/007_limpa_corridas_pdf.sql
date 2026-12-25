-- Limpeza de corridas importadas pelo PDF semanal da Uber.
-- 1) O PDF lista também "Transferido para a conta bancária" (o saque da semana). Versões antigas do
--    importador gravaram essas linhas como se fossem corridas (ex.: R$ 548,72 em 21/12).
-- 2) A mesma corrida pode chegar pelo PDF e pelo CSV/página da Uber com horários diferentes
--    (o PDF usa a hora do evento; a página, a da atividade), então a chave não pegava a repetição.
--    Fica a do CSV (tem km, minutos e valor pago); sai a do PDF quando há uma do mesmo app, dia e
--    ganho até 90 minutos de distância, cada uma casada com no máximo uma.
-- Nada é perdido: as linhas removidas vão para raw.corridas_descartadas, com o motivo.

create table if not exists raw.corridas_descartadas (
    like raw.corridas,
    motivo         text        not null,
    descartada_em  timestamptz not null default now()
);

create temporary table _descartar on commit drop as
select c.id, 'transferencia bancaria lida como corrida'::text as motivo
from raw.corridas c
where c.origem = 'pdf_semanal' and position('transfer' in lower(c.categoria)) > 0;

insert into _descartar (id, motivo)
select pdf_id, 'repetida: mesma corrida veio pelo PDF e pelo CSV (#' || csv_id || ')'
from (
    select p.id as pdf_id, c.id as csv_id,
           row_number() over (partition by p.id order by abs(extract(epoch from (p.hora - c.hora)))) as rp,
           row_number() over (partition by c.id order by abs(extract(epoch from (p.hora - c.hora)))) as rc
    from raw.corridas p
    join raw.corridas c
      on c.app = p.app and c.data = p.data and c.ganho = p.ganho
     and c.origem <> 'pdf_semanal' and p.origem = 'pdf_semanal'
     and abs(extract(epoch from (p.hora - c.hora))) <= 90 * 60
    where p.id not in (select id from _descartar)
) pares
where rp = 1 and rc = 1;

insert into raw.corridas_descartadas
select c.*, d.motivo, now()
from raw.corridas c
join _descartar d using (id);

delete from raw.corridas where id in (select id from _descartar);
