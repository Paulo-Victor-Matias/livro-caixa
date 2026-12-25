-- Corridas da 99 pelo arquivo "Baixar dados" (app 99 Motorista → Configurações → Privacidade).
-- O arquivo traz horário, km, duração e o valor pago pelo passageiro, mas não o ganho do motorista.
-- Por isso o ganho da corrida pode ficar vazio: o dbt estima repartindo a parte da 99 do turno
-- (total − Uber, ou o que você informou) entre as corridas da 99, na proporção do valor pago.
alter table raw.corridas alter column ganho drop not null;

comment on column raw.corridas.ganho is
    'Ganho do motorista na corrida. Vazio nas corridas da 99 importadas do arquivo Baixar dados (estimado no dbt)';
