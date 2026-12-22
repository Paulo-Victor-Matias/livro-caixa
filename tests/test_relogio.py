from datetime import timedelta

from livro_caixa import db, relogio


def test_relogio_usa_horario_de_brasilia():
    assert relogio.agora().utcoffset() == timedelta(hours=-3)
    assert relogio.hora_atual().tzinfo is None and relogio.hora_atual().second == 0


def test_banco_conversa_no_fuso_de_brasilia(banco_vazio):
    engine, _ = banco_vazio
    r = db.consultar(engine, "select current_setting('TimeZone') as fuso, current_date as hoje, "
                             "current_setting('jit') as jit").iloc[0]
    assert r.fuso == "America/Sao_Paulo" and r.hoje == relogio.hoje()
    assert r.jit == "off"  # views grandes: o JIT só atrasa
