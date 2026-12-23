"""Dados FICTÍCIOS para demonstração, testes e o repositório público.

Uso: python -m livro_caixa exemplo   (usa DATABASE_URL)
"""
from __future__ import annotations

from datetime import date, time, timedelta

import numpy as np
from sqlalchemy.engine import Engine

from livro_caixa import db, relogio

VEICULO = "Carro principal"
JANELAS = {"Manhã": ([5, 6, 7], 1.05), "Tarde": ([13, 14], 0.9), "Noite": ([18, 19], 1.15)}


def carregar(engine: Engine, seed: int = 42, dias: int = 75, hoje: date | None = None) -> dict[str, int]:
    rng = np.random.default_rng(seed)
    hoje = hoje or relogio.hoje()
    inicio = hoje - timedelta(days=dias)

    db.inserir(engine, "veiculos", {
        "apelido": VEICULO, "modelo": "Hatch 1.0 flex (exemplo)", "ano": 2019, "combustivel": "Etanol",
        "valor_atual": 52000, "valor_residual": 38000, "anos_restantes": 4, "taxa_oportunidade_aa": 0.10})

    def custo(data, descricao, valor, categoria, **kw):
        db.lancar(engine, data=data, descricao=descricao, valor=valor, tipo="despesa", categoria=categoria,
                  veiculo=VEICULO, conta=kw.pop("conta", "Conta corrente"), origem="exemplo", **kw)

    ano = timedelta(days=364)
    custo(inicio - timedelta(days=40), "Seguro anual", 2400, "Seguro",
          competencia_inicio=inicio - timedelta(days=40), competencia_fim=inicio - timedelta(days=40) + ano)
    custo(inicio - timedelta(days=10), "IPVA + licenciamento", 1050, "IPVA e licenciamento",
          competencia_inicio=date(inicio.year, 1, 1), competencia_fim=date(inicio.year, 12, 31))
    oleo = int(db.consultar(engine, "select id from raw.manutencao_plano where item like 'Óleo%'")["id"].iloc[0])
    db.registrar_troca(engine, oleo, data=inicio, valor=260, odometro=52_300, vida_km=10_000, conta="Conta corrente",
                       veiculo=VEICULO)
    custo(inicio + timedelta(days=20), "Troca de lâmpada", 45, "Manutenção corretiva", conta="Dinheiro")
    for mes in range(3):
        d = date(inicio.year, inicio.month, 1) + timedelta(days=31 * mes)
        d = date(d.year, d.month, 5)
        fim_mes = (date(d.year + (d.month == 12), d.month % 12 + 1, 1) - timedelta(days=1))
        custo(d, "Plano de celular", 60, "Celular e internet (app)", competencia_inicio=date(d.year, d.month, 1),
              competencia_fim=fim_mes, conta="Cartão de crédito")
        custo(d, "Lavagem do mês", 80, "Lavagem e limpeza", competencia_inicio=date(d.year, d.month, 1),
              competencia_fim=fim_mes, conta="Cartão de crédito")
        custo(d, "Parcela do financiamento", 750, "Financiamento do carro",
              competencia_inicio=date(d.year, d.month, 1), competencia_fim=fim_mes, conta="Conta corrente")
        custo(d + timedelta(days=3), "Água e balas", 35, "Água e balas para passageiros", conta="Dinheiro")

    odometro, km_desde = 52_300.0, 0.0
    n_turnos = n_corridas = 0
    corridas, promos = [], []
    for d in range(dias):
        dia = inicio + timedelta(days=d)
        km_pessoal = float(rng.uniform(5, 25))
        odometro += km_pessoal
        km_desde += km_pessoal
        if rng.random() >= 0.25:
            janela = str(rng.choice(list(JANELAS)))
            horas, demanda = JANELAS[janela]
            h0 = int(rng.choice(horas))
            hora_ini = time(h0, int(rng.choice([0, 15, 30, 45])))
            app = str(rng.choice(["Uber", "99", "Uber + 99"], p=[0.6, 0.2, 0.2]))
            demanda *= 1.1 if dia.weekday() >= 4 else 1.0
            minuto = h0 * 60 + hora_ini.minute
            fim = minuto + float(rng.uniform(3.5, 5.5)) * 60
            km_pass = ganhos = 0.0
            n = 0
            while True:
                minuto += float(rng.uniform(4, 12))
                app_corrida = app if app != "Uber + 99" else str(rng.choice(["Uber", "99"], p=[0.6, 0.4]))
                cat = str(rng.choice(["Uber X", "Prioridade"], p=[0.72, 0.28])) if app_corrida == "Uber" else "99Pop"
                km = float(np.clip(rng.lognormal(1.55, 0.4), 1.8, 16))
                minutos = km * float(rng.uniform(1.3, 2.4))
                if minuto + minutos > fim:
                    break
                base = 6.42 if km < 3.5 else 2.0 + km * 1.15 + minutos * 0.18
                ganho = round(max(6.42, base * demanda * (1.18 if cat == "Prioridade" else 1) * float(rng.uniform(0.85, 1.15))), 2)
                hh, mm = divmod(int(minuto), 60)
                corridas.append({
                    "data": dia + timedelta(days=hh // 24), "hora": time(hh % 24, mm), "app": app_corrida, "categoria": cat, "ganho": ganho,
                    "km": round(km, 2), "minutos": round(minutos, 1),
                    "valor_passageiro": round(ganho / float(rng.uniform(0.72, 0.85)), 2), "origem": "exemplo",
                    "chave_unica": f"{app_corrida}|{dia + timedelta(days=hh // 24)}|{hh % 24:02d}:{mm:02d}|{ganho:.2f}"})
                minuto += minutos
                km_pass += km
                ganhos += ganho
                n += 1
            km_turno = round(km_pass / float(rng.uniform(0.62, 0.75)))
            promo = 20.0 if n >= 12 and rng.random() < 0.5 else 0.0
            fim_int = int(fim)
            db.inserir(engine, "turnos", {
                "veiculo_id": 1, "data": dia, "app": app, "hora_inicio": hora_ini,
                "hora_fim": time((fim_int // 60) % 24, fim_int % 60), "odometro_inicio": round(odometro),
                "odometro_fim": round(odometro) + km_turno, "ganhos_corridas": round(ganhos, 2), "promocoes": promo,
                "qtd_corridas": n, "observacoes": "dado fictício"})
            if promo:  # no turno misto, a promoção fictícia é da Uber
                app_promo = "Uber" if app == "Uber + 99" else app
                promos.append({"data": dia, "hora": hora_ini, "app": app_promo, "valor": promo,
                               "descricao": "Promoção fictícia",
                               "chave_unica": f"{app_promo}|promo|{dia}|{promo:.2f}"})
            odometro = round(odometro) + km_turno
            km_desde += km_turno
            n_turnos += 1
            n_corridas += n
        if km_desde > 330:
            preco = float(rng.choice([3.89, 3.95, 3.99, 4.09]))
            litros = round(km_desde / float(rng.uniform(9.0, 10.5)), 2)
            db.lancar_abastecimento(engine, veiculo=VEICULO, data=dia, hora=time(int(rng.integers(10, 20)), 0),
                                    km_rodados=round(km_desde, 1), litros=litros, preco_litro=preco,
                                    tanque_cheio=True, combustivel="Etanol", conta="Cartão de crédito")
            km_desde = 0.0

    db.mesclar_corridas(engine, corridas)
    db.inserir_promocoes(engine, promos)
    return {"turnos": n_turnos, "corridas": n_corridas}

