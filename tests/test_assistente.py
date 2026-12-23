from datetime import date

import pytest

from livro_caixa import assistente as a

HOJE = date(2026, 12, 18)
CATEGORIAS = {"Combustível": ("despesa", "consumo"), "Seguro": ("despesa", "periodo"),
              "Pneus": ("despesa", "por_km"), "Alimentação no turno": ("despesa", "na_data"),
              "Gorjetas": ("receita", "na_data"), "Uber Shop": ("despesa", "na_data")}
CONTAS = ["Conta corrente", "Cartão de crédito"]


def perguntar(r, abertos=()):
    return a.proxima_pergunta(r, categorias=CATEGORIAS, contas=CONTAS, turnos_abertos=list(abertos), hoje=HOJE)


@pytest.mark.parametrize("texto, esperado", [
    ("150", 150.0), ("150,50", 150.5), ("1.200,50", 1200.5), ("52.420", 52420.0), ("3.95", 3.95)])
def test_numero_br(texto, esperado):
    assert a.numero_br(texto) == esperado


def test_abastecimento_completo_numa_frase():
    r = a.interpretar("abasteci 150 reais, 37,5 litros, rodei 350 km, tanque cheio", HOJE)
    assert (r.intencao, r.valor, r.litros, r.km_rodados, r.tanque_cheio) == ("abastecimento", 150, 37.5, 350, True)
    assert r.preco_litro == pytest.approx(4.0)
    assert perguntar(r).campo == "conta"  # só falta a forma de pagamento


def test_abastecimento_pelo_preco_do_litro():
    r = a.interpretar("posto: 40 litros a 3,95 o litro", HOJE)
    assert r.valor == pytest.approx(158.0) and r.preco_litro == 3.95


def test_gasto_com_categoria_reconhecida_e_ontem():
    r = a.interpretar("paguei 250 na troca de óleo ontem", HOJE)
    assert (r.intencao, r.categoria, r.valor, r.data) == ("despesa", "Manutenção preventiva", 250, date(2026, 12, 17))


def test_seguro_pergunta_o_periodo_e_divide_em_12_meses():
    r = a.interpretar("seguro 2400", HOJE)
    p = perguntar(r)
    assert p.campo == "competencia" and ("12 meses a partir de hoje", "12m") in p.opcoes
    a.aplicar_resposta(r, "competencia", "12m", HOJE)
    assert (r.rateio, r.competencia_inicio, r.competencia_fim) == ("periodo", HOJE, date(2027, 12, 17))
    assert perguntar(r).campo == "conta"


def test_pneus_pergunta_vida_util_e_se_e_provisao():
    r = a.interpretar("pneus 1600", HOJE)
    assert perguntar(r).campo == "vida_util_km"
    a.aplicar_resposta(r, "vida_util_km", "40.000", HOJE)
    assert r.vida_util_km == 40000 and perguntar(r).campo == "status"


def test_sem_categoria_pergunta_tipo_e_depois_categoria():
    r = a.interpretar("120", HOJE)
    assert perguntar(r).campo == "intencao"
    a.aplicar_resposta(r, "intencao", "despesa", HOJE)
    p = perguntar(r)
    assert p.campo == "categoria" and ("Combustível", "Combustível") not in p.opcoes


def test_ganho_reconhece_receita():
    r = a.interpretar("recebi 15 de gorjeta", HOJE)
    assert (r.intencao, r.categoria, r.valor) == ("receita", "Gorjetas", 15)


def test_iniciar_turno_com_odometro():
    r = a.interpretar("iniciar turno uber 52.310", HOJE)
    assert (r.intencao, r.app, r.odometro) == ("iniciar_turno", "Uber", 52310)
    assert perguntar(r) is None


def test_encerrar_turno_numa_frase():
    r = a.interpretar("encerrar turno 52420 ganhei 180,50 promo 20 e 14 corridas", HOJE)
    assert (r.ganhos, r.promocoes, r.qtd_corridas, r.odometro) == (180.5, 20, 14, 52420)
    assert perguntar(r, [(7, "18/12 · Uber")]) is None and r.turno_id == 7


def test_encerrar_sem_turno_aberto_oferece_iniciar():
    r = a.interpretar("encerrar turno", HOJE)
    assert perguntar(r, []).campo == "intencao"


def test_resposta_de_texto_invalida_avisa():
    r = a.Rascunho(intencao="despesa", categoria="Alimentação no turno")
    assert a.aplicar_resposta(r, "valor", "cem reais", HOJE) is not None
    assert a.aplicar_resposta(r, "valor", "100", HOJE) is None and r.valor == 100


def test_excluir_entende_tipo_e_numero():
    from livro_caixa.assistente import interpretar

    r = interpretar("excluir último abastecimento")
    assert (r.intencao, r.alvo, r.alvo_tipo) == ("excluir", None, "Abastecimentos")
    assert interpretar("apagar #L12").alvo == "L12"
    assert interpretar("apaga t7").alvo == "T7"
    assert interpretar("excluir o seguro").categoria == "Seguro"


def test_excluir_pergunta_qual_e_confirma():
    from livro_caixa.assistente import aplicar_resposta, interpretar, proxima_pergunta, resumo

    ctx = {"categorias": {}, "contas": [], "turnos_abertos": []}
    r = interpretar("excluir abastecimento")
    p = proxima_pergunta(r, candidatos=[("L5", "⛽ 18/12 · Combustível · R$ 150,00 · #L5")], **ctx)
    assert p.campo == "alvo" and p.opcoes[0][1] == "L5"
    aplicar_resposta(r, "alvo", "L5")
    assert proxima_pergunta(r, candidatos=[("L5", "⛽ 18/12 · Combustível · R$ 150,00 · #L5")], **ctx) is None
    assert "de vez" in resumo(r)


def test_excluir_numero_inexistente_avisa():
    from livro_caixa.assistente import interpretar, proxima_pergunta

    r = interpretar("excluir #L999")
    p = proxima_pergunta(r, candidatos=[("L5", "rótulo")], categorias={}, contas=[], turnos_abertos=[])
    assert p.campo == "alvo" and "L999" in p.texto


def test_categoria_criada_por_voce_e_reconhecida():
    r = a.interpretar("uber shop 32,90", HOJE)
    assert perguntar(r).campo == "conta"
    assert (r.intencao, r.categoria, r.valor) == ("despesa", "Uber Shop", 32.9)


def test_categoria_escondida_nao_e_usada():
    r = a.interpretar("paguei 80 de pneu", HOJE)
    cats = {k: v for k, v in CATEGORIAS.items() if k != "Pneus"}
    p = a.proxima_pergunta(r, categorias=cats, contas=CONTAS, turnos_abertos=[], hoje=HOJE)
    assert p.campo == "categoria" and r.categoria is None


def test_lanche_vira_alimentacao_no_turno():
    r = a.interpretar("lanche 18", HOJE)
    assert (r.intencao, r.categoria, r.valor) == ("despesa", "Alimentação no turno", 18)


def test_encerrar_com_uber_e_99_soma_o_total_e_guarda_a_parte_da_99():
    r = a.interpretar("encerrar turno 52420 uber 150 99 80 promo 20 18 corridas", HOJE)
    assert (r.app, r.ganhos, r.promocoes, r.qtd_corridas, r.odometro) == ("Uber + 99", 230, 20, 18, 52420)
    assert a.parte_99(r) == {"ganhos_99": 80, "promocoes_99": None, "corridas_99": None}
    assert "99 R$ 80,00" in a.resumo(r, HOJE)


def test_total_e_parte_da_uber_dao_a_99_pela_diferenca():
    r = a.interpretar("encerrar turno ganhei 230 uber 150 18 corridas", HOJE)
    assert (r.ganhos, r.qtd_corridas) == (230, 18)  # '18 corridas' sem 'em/com' é o total
    assert a.parte_99(r)["ganhos_99"] == 80


def test_corridas_e_promocao_por_app():
    r = a.interpretar("encerrar turno uber 150 em 10 corridas 99 80 com 6 corridas promo uber 15", HOJE)
    assert (r.ganhos, r.qtd_corridas, r.promocoes) == (230, 16, 15)
    assert a.parte_99(r) == {"ganhos_99": 80, "promocoes_99": 0, "corridas_99": 6}


def test_so_um_app_sem_total_pergunta_o_total():
    r = a.interpretar("encerrar turno uber 150", HOJE)
    p = perguntar(r, [(7, "18/12 · Uber + 99")])
    assert p.campo == "odometro"
    a.aplicar_resposta(r, "odometro", None)
    assert "Uber + 99" in perguntar(r, [(7, "18/12 · Uber + 99")]).texto


def test_99_reais_nao_vira_app():
    r = a.interpretar("encerrar turno ganhei 99 reais 5 corridas", HOJE)
    assert (r.ganhos, r.qtd_corridas, r.por_app) == (99, 5, {})
