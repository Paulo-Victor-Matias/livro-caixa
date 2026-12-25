"""Importadores: arquivos que VOCÊ baixa dos apps, sem login automatizado.

- CSV de abastecimentos (formato da planilha de controle, separador ';' e decimal ',')
- PDF do relatório semanal da Uber (drivers.uber.com > Relatórios semanais > Baixar o PDF)
- CSV de corridas no modelo do projeto (para dados por corrida com km e minutos)
- Arquivo "Baixar dados" da 99 (aba order_info do Excel, ou um CSV dela)
"""
from __future__ import annotations

import io
import re
import unicodedata
from datetime import date, time
from zoneinfo import ZoneInfo

import pandas as pd

MESES = {
    "jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6,
    "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12,
}


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)).lower()


def _numero_br(valor) -> float | None:
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    s = str(valor).strip().replace("R$", "").replace(" ", "")
    if not s:
        return None
    s = s.replace(".", "").replace(",", ".")
    return float(s)


# --------------------------------------------------------- abastecimentos ---
def ler_abastecimentos_csv(arquivo) -> list[dict]:
    """Lê a planilha de abastecimentos (cada registro vira lançamento + abastecimento).

    Colunas esperadas (nomes flexíveis): Data; Hora; Km rodados; Litros; Preço (R$/L);
    Valor pago (R$); Tanque cheio (S/N).
    """
    df = pd.read_csv(arquivo, sep=None, engine="python", dtype=str)
    df.columns = [_sem_acento(c).strip() for c in df.columns]

    def col(*pistas):
        for c in df.columns:
            if all(p in c for p in pistas):
                return c
        raise ValueError(f"Coluna não encontrada: {pistas}. Colunas: {list(df.columns)}")

    c_data, c_km, c_litros = col("data"), col("km"), col("litro")
    c_preco, c_valor, c_cheio = col("preco"), col("valor"), col("tanque")
    c_hora = next((c for c in df.columns if c.startswith("hora")), None)

    registros = []
    for _, r in df.iterrows():
        if pd.isna(r[c_data]) or not str(r[c_data]).strip():
            continue
        hora = None
        if c_hora and isinstance(r[c_hora], str) and r[c_hora].strip():
            hh, mm = r[c_hora].strip().split(":")[:2]
            hora = time(int(hh), int(mm))
        registros.append(
            {
                "data": pd.to_datetime(r[c_data], dayfirst=True).date(),
                "hora": hora,
                "km_rodados": _numero_br(r[c_km]),
                "litros": _numero_br(r[c_litros]),
                "preco_litro": _numero_br(r[c_preco]),
                "valor_pago": _numero_br(r[c_valor]),
                "tanque_cheio": str(r[c_cheio]).strip().upper().startswith("S"),
            }
        )
        reg = registros[-1]
        reg["chave_origem"] = f"csv_abast|{reg['data']}|{reg['hora']}|{reg['km_rodados']}|{reg['litros']}"
    return registros


# --------------------------------------------------- PDF semanal da Uber ----
def extrair_texto_pdf(arquivo) -> str:
    import pdfplumber

    dados = arquivo.read() if hasattr(arquivo, "read") else open(arquivo, "rb").read()
    with pdfplumber.open(io.BytesIO(dados)) as pdf:
        return "\n".join(p.extract_text() or "" for p in pdf.pages)


_RE_PERIODO = re.compile(r"(\d{1,2}) de (\w{3})\.? de (\d{4})")
_RE_INICIO_BLOCO = re.compile(r"^(seg|ter|qua|qui|sex|s[aá]b|dom)\.,? \d{1,2} de \w{3}\.?", re.IGNORECASE)
_RE_DATA_HORA = re.compile(r"(\d{1,2}) de (\w{3})\.? (\d{1,2}):(\d{2})")
_RE_VALOR = re.compile(r"-?R\$ ?(-?[\d\.]+,\d{2})")
_RE_HORA = re.compile(r"\b\d{1,2}:\d{2}\b")
_RE_RUIDO = re.compile(
    r"(\d+ (of|de) \d+$)|^relat[oó]rio semanal|^processado evento|^transa[cç][oõ]es|^detalhamento"
    r"|\d{1,2} de \w{3}\.? de \d{4}",
    re.IGNORECASE,
)


def ler_relatorio_semanal_uber(texto: str) -> tuple[list[dict], list[dict]]:
    """Extrai corridas e promoções do texto do PDF semanal da Uber.

    Cada transação começa numa linha com a data de processamento ("qui., 17 de dez.") e
    traz o evento, a data/hora do evento e o valor ganho. Retorna (corridas, promocoes).
    O PDF não traz km nem minutos de cada corrida.
    """
    texto = texto.replace("\x00", ":")
    m = _RE_PERIODO.search(texto)
    if not m:
        raise ValueError("Não encontrei o período do relatório (ex.: '14 de dez. de 2026').")
    ano_inicio, mes_inicio = int(m.group(3)), MESES[m.group(2).lower()]

    inicio = texto.find("Transa")
    linhas = [ln.strip() for ln in texto[max(inicio, 0):].splitlines() if ln.strip()]
    blocos: list[list[str]] = []
    for linha in linhas:
        if _RE_INICIO_BLOCO.match(linha):
            blocos.append([linha])
        elif blocos and not _RE_RUIDO.search(linha):
            blocos[-1].append(linha)

    corridas, promocoes = [], []
    for bloco in blocos:
        junto = " ".join(bloco)
        datas_horas = list(_RE_DATA_HORA.finditer(junto))
        valor = _RE_VALOR.search(junto)
        if not datas_horas or not valor:
            continue
        ev = datas_horas[-1]  # a última data com hora é a do evento
        dia, mes = int(ev.group(1)), MESES[ev.group(2).lower()]
        ano = ano_inicio + (1 if mes < mes_inicio else 0)
        quando = date(ano, mes, dia)
        hora = time(int(ev.group(3)), int(ev.group(4)))
        v = _numero_br(valor.group(1))

        nome = _RE_INICIO_BLOCO.sub("", junto, count=1)
        nome = nome.replace(ev.group(0), " ")
        nome = _RE_VALOR.sub(" ", nome)
        nome = _RE_HORA.sub(" ", nome)
        nome = re.sub(r"\s+", " ", nome).strip(" -")

        if "transfer" in _sem_acento(nome):
            continue  # "Transferido para a conta bancária": é o saque da semana, não corrida
        if "promo" in _sem_acento(nome) or "comissao" in _sem_acento(nome):
            promocoes.append(
                {
                    "data": quando, "hora": hora, "app": "Uber", "valor": v, "descricao": nome[:200],
                    "chave_unica": f"Uber|promo|{quando}|{hora:%H:%M}|{v:.2f}",
                }
            )
        else:
            corridas.append(
                {
                    "data": quando, "hora": hora, "app": "Uber", "categoria": nome or "Uber X",
                    "ganho": v, "km": None, "minutos": None, "valor_passageiro": None,
                    "origem": "pdf_semanal",
                    "chave_unica": f"Uber|{quando}|{hora:%H:%M}|{v:.2f}",
                }
            )
    return corridas, promocoes


# ------------------------------------------------- CSV de corridas -----------
COLUNAS_CORRIDAS = ["data", "hora", "app", "categoria", "ganho", "km", "minutos", "valor_passageiro"]


def ler_corridas_csv(arquivo) -> list[dict]:
    """CSV no modelo do projeto (data;hora;app;categoria;ganho;km;minutos;valor_passageiro).

    Se a corrida já veio do PDF (mesmo app, data, hora e ganho), a chave é a mesma e
    o registro não é duplicado.
    """
    df = pd.read_csv(arquivo, sep=None, engine="python", dtype=str)
    df.columns = [_sem_acento(c).strip() for c in df.columns]
    faltando = [c for c in ["data", "hora", "app", "categoria", "ganho"] if c not in df.columns]
    if faltando:
        raise ValueError(f"Faltam colunas: {faltando}")
    registros = []
    for _, r in df.iterrows():
        hh, mm = str(r["hora"]).strip().split(":")[:2]
        quando = pd.to_datetime(r["data"], dayfirst="/" in str(r["data"])).date()
        hora = time(int(hh), int(mm))
        ganho = _numero_br(r["ganho"])
        registros.append(
            {
                "data": quando, "hora": hora, "app": str(r["app"]).strip(),
                "categoria": str(r["categoria"]).strip(), "ganho": ganho,
                "km": _numero_br(r.get("km")), "minutos": _numero_br(r.get("minutos")),
                "valor_passageiro": _numero_br(r.get("valor_passageiro")), "origem": "csv",
                "chave_unica": f"{str(r['app']).strip()}|{quando}|{hora:%H:%M}|{ganho:.2f}",
            }
        )
    return registros


# ------------------------------------------ 99: arquivo "Baixar dados" -------
# O Excel da 99 (DiDi) vem com os horários no fuso da China: 18:06 no arquivo é 07:06 em Brasília.
FUSO_ARQUIVO_99 = ZoneInfo("Asia/Shanghai")
FUSO_BRASIL = ZoneInfo("America/Sao_Paulo")
ABA_99 = "order_info"  # só esta aba é lida: as outras têm documento, telefone, cartão e aparelho


def _coluna(nome) -> str:
    return " ".join(_sem_acento(str(nome)).replace("_", " ").split())


def _horario_99(valor):
    """Data e hora do arquivo da 99 (fuso da China) convertidas para Brasília."""
    if valor is None or (isinstance(valor, float) and pd.isna(valor)) or str(valor).strip() == "":
        return None
    texto = str(valor).strip()
    quando = pd.to_datetime(valor, dayfirst="/" in texto)
    return quando.to_pydatetime().replace(tzinfo=FUSO_ARQUIVO_99).astimezone(FUSO_BRASIL)


def ler_corridas_99(arquivo, nome: str | None = None) -> list[dict]:
    """Corridas concluídas do arquivo "Baixar dados" da 99.

    Lê só a aba order_info (Excel sem senha) ou um CSV com as mesmas colunas. O arquivo não traz o
    ganho do motorista: 'Total fee' é o valor pago pelo passageiro. O ganho fica vazio e é estimado no
    dbt pela parte da 99 do turno. A chave usa o horário do chamado e o valor (o Order ID perde dígitos
    quando o Excel salva em CSV), então importar o mesmo arquivo de novo não duplica.
    """
    nome = (nome or getattr(arquivo, "name", "") or "").lower()
    if nome.endswith((".xlsx", ".xlsm")):
        try:
            planilha = pd.ExcelFile(arquivo)
        except Exception as erro:  # arquivo com senha ou corrompido
            raise ValueError("Não consegui abrir o Excel. Se ele ainda tem senha, abra no Excel com o código do "
                             "SMS e salve uma cópia sem senha.") from erro
        aba = next((a for a in planilha.sheet_names if _coluna(a) == "order info"), None)
        if aba is None:
            raise ValueError(f"Não achei a aba {ABA_99} no arquivo. Abas encontradas: {planilha.sheet_names}")
        df = pd.read_excel(planilha, sheet_name=aba, dtype=object)
    else:
        df = pd.read_csv(arquivo, sep=None, engine="python", dtype=str)
    df.columns = [_coluna(c) for c in df.columns]
    faltando = [c for c in ("order status", "order call time for pax", "driver answer time", "total fee")
                if c not in df.columns]
    if faltando:
        raise ValueError(f"Este não parece o arquivo da 99 (aba {ABA_99}). Faltam colunas: {faltando}")

    registros = []
    for _, r in df.iterrows():
        if _coluna(r["order status"]) != "finished":
            continue  # cancelada ('unfinished'): sem ganho
        inicio = _horario_99(r["driver answer time"]) or _horario_99(r["order call time for pax"])
        chamado = _horario_99(r["order call time for pax"]) or inicio
        valor = _numero_br(r["total fee"])
        if inicio is None:
            continue
        duracao = _numero_br(r.get("order duration"))
        registros.append({
            "data": inicio.date(), "hora": time(inicio.hour, inicio.minute), "app": "99", "categoria": "99",
            "ganho": None, "km": _numero_br(r.get("charged distance")),
            "minutos": round(duracao / 60, 1) if duracao else None, "valor_passageiro": valor,
            "origem": "99_baixar_dados",
            "chave_unica": f"99|{chamado:%Y-%m-%d %H:%M:%S}|{(valor or 0):.2f}",
        })
    return registros
