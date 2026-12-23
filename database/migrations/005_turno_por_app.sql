-- Turno "Uber + 99": quanto do total foi da 99 (opcional).
-- Quem roda com os dois apps abertos digita só o total ao encerrar. A separação por app sai de dois jeitos:
--   1) você informa a parte da 99 (estes campos), e a Uber é o total menos a 99; ou
--   2) você importa o relatório da Uber, o app soma as corridas da Uber no horário do turno,
--      e a 99 é o total menos a Uber.
-- Os campos ficam vazios nos turnos de um app só.

alter table raw.turnos
    add column if not exists ganhos_99    numeric(10, 2) check (ganhos_99 >= 0),
    add column if not exists promocoes_99 numeric(10, 2) check (promocoes_99 >= 0),
    add column if not exists corridas_99  int check (corridas_99 >= 0);

comment on column raw.turnos.ganhos_99 is
    'Turno Uber + 99: parte dos ganhos das corridas que veio da 99 (vazio = calcular pelo relatório da Uber)';
comment on column raw.turnos.promocoes_99 is 'Turno Uber + 99: parte das promoções que veio da 99';
comment on column raw.turnos.corridas_99 is 'Turno Uber + 99: quantas das corridas foram da 99';
