"""Projeções de ganho e planejador de metas a partir dos dias já trabalhados.

Modelo (simples de explicar, honesto com a incerteza):

* Cada dia trabalhado vira uma taxa: lucro operacional por hora (ganho − combustível − desgaste) ÷ horas.
  Dias sem odômetro usam a proporção média de custo dos dias que têm; se nenhum tem, uma proporção
  estimada pelas corridas (custo por km ÷ (R$ por km × ocupação)).
* Lucro de n dias com h horas por dia = n · h · média das taxas − custos fixos do período.
* A faixa de incerteza soma duas coisas: a variação de um dia para o outro (n · s²) e a dúvida sobre a
  própria média, que é grande com poucos dias (n² · s² / k). Usa a t de Student, que alarga a faixa
  quando há poucos dias de histórico.
* Chance de bater uma meta = probabilidade (normal) de o lucro ficar acima dela.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd

DIAS_SEMANA = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]

# quantil 90% da t de Student (bicaudal 80%) por graus de liberdade
_T90 = {1: 3.078, 2: 1.886, 3: 1.638, 4: 1.533, 5: 1.476, 6: 1.440, 7: 1.415, 8: 1.397, 9: 1.383, 10: 1.372,
        12: 1.356, 15: 1.341, 20: 1.325, 25: 1.316, 30: 1.310}


def t90(gl: int) -> float:
    if gl <= 0:
        return _T90[1]
    for limite in sorted(_T90):
        if gl <= limite:
            return _T90[limite]
    return 1.282


def normal_cdf(z: float) -> float:
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


@dataclass
class Historico:
    dias: int                 # dias trabalhados na amostra
    dias_com_km: int
    horas_dia: float          # média de horas por dia trabalhado
    ganho_hora: float
    custo_var_hora: float     # combustível + desgaste por hora
    lucro_hora: float         # média das taxas diárias de lucro operacional por hora
    desvio_lucro_hora: float  # desvio-padrão entre dias
    custo_origem: str         # medido (turnos com odômetro), estimado (pelas corridas) ou ausente
    dias_semana: list[str]    # dias da semana em que costuma rodar
    dias_por_semana: float    # ritmo: dias trabalhados por semana no período do histórico

    @property
    def confianca(self) -> str:
        if self.dias >= 20:
            return "boa"
        if self.dias >= 8:
            return "média"
        return "baixa"


def proporcao_pelas_corridas(custo_km: float | None, r_por_km: float | None, ocupacao: float | None) -> float | None:
    """Parte do ganho que vai para combustível e desgaste, quando não há odômetro nos turnos."""
    if not custo_km or not r_por_km or not ocupacao:
        return None
    return min(float(custo_km) / (float(r_por_km) * float(ocupacao)), 0.95)


def taxas_diarias(dias: pd.DataFrame, proporcao_padrao: float | None = None) -> pd.DataFrame:
    """Uma linha por dia trabalhado com ganho/h e lucro operacional/h (estimado quando falta km)."""
    d = dias[dias["horas"].astype(float) > 0].copy()
    for col in ("horas", "ganho_total", "lucro_operacional", "custo_combustivel", "custo_desgaste"):
        d[col] = pd.to_numeric(d[col], errors="coerce").astype(float)
    d["ganho_hora"] = d["ganho_total"] / d["horas"]
    com_km = d["tem_km"].astype(bool) & d["lucro_operacional"].notna()
    proporcao = (1 - d.loc[com_km, "lucro_operacional"].sum() / d.loc[com_km, "ganho_total"].sum()
                 if com_km.any() and d.loc[com_km, "ganho_total"].sum() > 0 else (proporcao_padrao or 0.0))
    d["lucro_hora"] = np.where(com_km, d["lucro_operacional"] / d["horas"], d["ganho_hora"] * (1 - proporcao))
    d["estimado"] = ~com_km
    d.attrs["proporcao"] = proporcao
    return d


def historico(dias: pd.DataFrame, proporcao_padrao: float | None = None) -> Historico | None:
    d = taxas_diarias(dias, proporcao_padrao)
    if d.empty:
        return None
    com_km = d[~d["estimado"]]
    horas = d["horas"].sum()
    ganho_hora = float(d["ganho_total"].sum() / horas)
    if not com_km.empty:
        custo_var = (com_km["custo_combustivel"].sum() + com_km["custo_desgaste"].sum()) / com_km["horas"].sum()
        origem = "medido"
    else:
        custo_var = ganho_hora * d.attrs["proporcao"]
        origem = "estimado" if proporcao_padrao else "ausente"
    freq = d["dia_semana"].value_counts()
    costuma = [s for s in DIAS_SEMANA if s in freq.index]
    if len(costuma) < 4:  # pouco histórico: assume segunda a sábado
        costuma = DIAS_SEMANA[:6]
    return Historico(
        dias=len(d), dias_com_km=len(com_km), horas_dia=float(horas / len(d)),
        ganho_hora=ganho_hora, custo_var_hora=float(custo_var),
        lucro_hora=float(d["lucro_hora"].mean()),
        desvio_lucro_hora=float(d["lucro_hora"].std(ddof=1)) if len(d) > 1 else float(d["lucro_hora"].mean() * 0.3),
        custo_origem=origem, dias_semana=costuma, dias_por_semana=_ritmo(d),
    )


def _ritmo(d: pd.DataFrame) -> float:
    """Dias trabalhados por semana. Com menos de duas semanas de histórico, assume 6."""
    datas = pd.to_datetime(d["data"])
    span = (datas.max() - datas.min()).days + 1
    if span < 14:
        return 6.0
    return min(len(d) / max(round(span / 7), 1), 7.0)


def dias_de_trabalho(inicio: date, fim: date, dias_semana: list[str]) -> list[date]:
    """Datas entre inicio e fim (inclusive) que caem nos dias da semana escolhidos."""
    escolhidos = {DIAS_SEMANA.index(s) for s in dias_semana}
    n = (fim - inicio).days + 1
    return [inicio + timedelta(days=i) for i in range(max(n, 0)) if (inicio + timedelta(days=i)).weekday() in escolhidos]


@dataclass
class Previsao:
    dias: int
    horas: float
    ganho: float
    custo_variavel: float
    fixos: float
    lucro: float          # cenário provável
    lucro_baixo: float    # conservador (10% de chance de ficar abaixo)
    lucro_alto: float     # otimista (10% de chance de ficar acima)
    desvio: float

    def chance_de_passar(self, meta: float) -> float:
        if self.desvio <= 0:
            return 1.0 if self.lucro >= meta else 0.0
        return normal_cdf((self.lucro - meta) / self.desvio)


def prever(h: Historico, n_dias: int, horas_dia: float, fixos: float) -> Previsao:
    """Lucro de n_dias trabalhando horas_dia por dia, descontando os custos fixos informados."""
    horas = n_dias * horas_dia
    lucro_op = horas * h.lucro_hora
    desvio = horas_dia * h.desvio_lucro_hora * math.sqrt(n_dias + n_dias ** 2 / h.dias)
    margem = t90(h.dias - 1) * desvio
    lucro = lucro_op - fixos
    return Previsao(dias=n_dias, horas=horas, ganho=horas * h.ganho_hora, custo_variavel=horas * h.custo_var_hora,
                    fixos=fixos, lucro=lucro, lucro_baixo=lucro - margem, lucro_alto=lucro + margem, desvio=desvio)


def curva(h: Historico, datas: list[date], horas_dia: float, fixos_dia: float, inicio: date) -> pd.DataFrame:
    """Lucro acumulado previsto dia a dia (para o gráfico), com faixa conservador–otimista."""
    linhas = []
    trabalhados = 0
    fim = datas[-1] if datas else inicio
    conjunto = set(datas)
    for i in range((fim - inicio).days + 1):
        dia = inicio + timedelta(days=i)
        trabalhados += dia in conjunto
        p = prever(h, trabalhados, horas_dia, fixos_dia * (i + 1)) if trabalhados else None
        linhas.append({"data": dia, "provavel": p.lucro if p else -fixos_dia * (i + 1),
                       "baixo": p.lucro_baixo if p else -fixos_dia * (i + 1),
                       "alto": p.lucro_alto if p else -fixos_dia * (i + 1)})
    return pd.DataFrame(linhas)


def horas_para_meta(h: Historico, meta: float, fixos_mes: float, opcoes_dias: list[int],
                    chance: float = 0.5, max_horas: float = 16.0) -> pd.DataFrame:
    """Para cada nº de dias no mês: horas por dia para a meta de lucro líquido.

    chance=0.5 -> na média; chance=0.8 -> com folga (80% de chance de bater, dada a variação dos dias).
    """
    linhas = []
    for n in opcoes_dias:
        if h.lucro_hora <= 0:
            linhas.append({"dias": n, "horas_dia": None, "horas_mes": None, "ganho_bruto": None, "chance": 0.0})
            continue
        horas_dia = (meta + fixos_mes) / (n * h.lucro_hora)
        if chance > 0.5:  # sobe as horas até a chance pedida
            while horas_dia <= max_horas and prever(h, n, horas_dia, fixos_mes).chance_de_passar(meta) < chance:
                horas_dia += 0.05
        p = prever(h, n, horas_dia, fixos_mes)
        linhas.append({"dias": n, "horas_dia": horas_dia, "horas_mes": horas_dia * n, "ganho_bruto": p.ganho,
                       "chance": p.chance_de_passar(meta)})
    df = pd.DataFrame(linhas)
    df["viavel"] = df["horas_dia"].notna() & (df["horas_dia"] <= 12)
    return df


def regressao_horas(dias: pd.DataFrame) -> dict | None:
    """Ganho do dia ~ horas rodadas (mínimos quadrados). Mostra se mais horas rendem proporcionalmente."""
    d = dias[dias["horas"].astype(float) > 0]
    if len(d) < 5:
        return None
    x = d["horas"].astype(float).to_numpy()
    y = d["ganho_total"].astype(float).to_numpy()
    a, b = np.polyfit(x, y, 1)
    previsto = a * x + b
    ss_res = float(((y - previsto) ** 2).sum())
    ss_tot = float(((y - y.mean()) ** 2).sum())
    return {"por_hora": float(a), "fixo": float(b), "r2": 1 - ss_res / ss_tot if ss_tot else 0.0, "n": len(d)}
