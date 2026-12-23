"""Assistente de lançamento por conversa (sem IA paga: regras de palavras-chave).

Fluxo: `interpretar` lê a frase e monta um rascunho; `proxima_pergunta` diz o que ainda falta,
com opções prontas; `aplicar_resposta` preenche o campo; `gravar` salva no livro-caixa.
Tudo aqui é função pura, exceto `gravar`.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from livro_caixa import relogio
from livro_caixa.exclusao import ler_referencia

APPS = ["Uber", "99", "Uber + 99"]

# palavra-chave (sem acento) -> (categoria, tipo). A ordem importa: a primeira que casar vence.
PALAVRAS_CATEGORIA: list[tuple[str, str, str]] = [
    (r"\boleo\b|filtro|revisao|troca de oleo", "Manutenção preventiva", "despesa"),
    (r"\bpneu", "Pneus", "despesa"),
    (r"freio|pastilha|suspensao|amortecedor", "Manutenção preventiva", "despesa"),
    (r"mecanic|oficina|conserto|lampada|bateria|guincho", "Manutenção corretiva", "despesa"),
    (r"\bseguro\b", "Seguro", "despesa"),
    (r"ipva|licenciamento|detran|vistoria", "IPVA e licenciamento", "despesa"),
    (r"parcela do carro|financiamento|prestacao do carro", "Financiamento do carro", "despesa"),
    (r"lavagem|lava.?jato|lavei|higieniza", "Lavagem e limpeza", "despesa"),
    (r"estacionamento|pedagio|zona azul|rotativo", "Estacionamento e pedágio", "despesa"),
    (r"\bmulta", "Multas", "despesa"),
    (r"suporte de celular|carregador|capa de banco|tapete|cheirinho|aromatizante|acessorio", "Acessórios do carro",
     "despesa"),
    (r"celular|\bchip\b|plano de dados|internet do carro|recarga", "Celular e internet (app)", "despesa"),
    (r"\bagua\b|\bbalas?\b|bala pros? passageiros?|mimos?", "Água e balas para passageiros", "despesa"),
    (r"almoco|almocei|janta|jantei|lanche|lanchei|marmita|cafe|refeicao", "Alimentação no turno", "despesa"),
    (r"gorjeta", "Gorjetas", "receita"),
    (r"bonus|incentivo|desafio|meta da uber|meta da 99", "Bônus e incentivos", "receita"),
]

RE_ABASTECIMENTO = re.compile(r"abasteci|abastecimento|\bposto\b|combustivel|gasolina|etanol|\balcool\b|\blitros?\b")
RE_INICIAR = re.compile(r"(inici|comec|abrir|abri)\w*\s+(o\s+)?(turno|a rodar|rodar)|^\s*(iniciar|comecar)\s*$|sai pra rodar")
RE_ENCERRAR = re.compile(r"(encerr|termin|finaliz|fech|acabei)\w*\s+(o\s+)?(turno|de rodar)|^\s*encerrar\s*$")
RE_EXCLUIR = re.compile(r"\b(exclu|apag|delet|remov|desfaz)\w*")
RE_RECEITA = re.compile(r"\b(ganhei|recebi|receita|entrou|pix recebido|vendi)\b")
RE_NUMERO = r"(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)"


def sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)).lower()


def casar_categoria(texto: str, categorias: dict[str, tuple[str, str]], tipo: str | None = None) -> str | None:
    """Acha no texto o nome de uma categoria (inclusive as que você criou): 'paguei 30 de Uber Shop' -> 'Uber Shop'.

    Fica com o nome mais longo que aparecer, para 'Lavagem e limpeza' vencer 'Lavagem'.
    """
    t = f" {sem_acento(texto)} "
    achadas = [nome for nome, (tipo_cat, _) in categorias.items()
               if (tipo is None or tipo_cat == tipo) and len(nome) >= 3
               and re.search(rf"(?<!\w){re.escape(sem_acento(nome))}(?!\w)", t)]
    return max(achadas, key=len) if achadas else None


def numero_br(texto: str) -> float:
    """'1.200,50' -> 1200.5 · '150,5' -> 150.5 · '52.420' -> 52420 · '3.95' -> 3.95"""
    t = texto.strip()
    if "," in t:
        return float(t.replace(".", "").replace(",", "."))
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
        return float(t.replace(".", ""))
    return float(t)


@dataclass
class Rascunho:
    intencao: str | None = None        # despesa, receita, abastecimento, iniciar_turno, encerrar_turno, excluir
    texto: str = ""
    valor: float | None = None
    data: date | None = None
    categoria: str | None = None
    rateio: str | None = None
    competencia_inicio: date | None = None
    competencia_fim: date | None = None
    vida_util_km: float | None = None
    status: str | None = None
    conta: str | None = None
    litros: float | None = None
    preco_litro: float | None = None
    km_rodados: float | None = None
    tanque_cheio: bool | None = None
    app: str | None = None
    odometro: float | None = None
    odometro_pulado: bool = False
    turno_id: int | None = None
    ganhos: float | None = None
    promocoes: float | None = None
    qtd_corridas: int | None = None
    qtd_pulada: bool = False
    # turno "Uber + 99": o que a frase trouxe de cada app ('uber 150 99 80', 'promo 99 10', 'uber 9 corridas')
    por_app: dict[str, dict[str, float]] = field(default_factory=dict)
    alvo: str | None = None            # referência a excluir: L12, T5, C33, P2
    alvo_rotulo: str | None = None
    alvo_tipo: str = "Lançamentos e turnos"  # filtro da busca de candidatos (ver exclusao.TIPOS)
    alvo_invalido: str | None = None


@dataclass
class Pergunta:
    campo: str
    texto: str
    opcoes: list[tuple[str, Any]] = field(default_factory=list)
    aceita_texto: bool = True


# --------------------------------------------------------------- leitura ----
def _data_na_frase(t: str, hoje: date) -> date | None:
    if "anteontem" in t:
        return hoje - timedelta(days=2)
    if "ontem" in t:
        return hoje - timedelta(days=1)
    if "hoje" in t:
        return hoje
    m = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", t)
    if m:
        ano = int(m.group(3)) if m.group(3) else hoje.year
        ano = ano + 2000 if ano < 100 else ano
        try:
            return date(ano, int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
    return None


def _apos(t: str, gatilho: str) -> float | None:
    m = re.search(rf"(?:{gatilho})\D{{0,15}}?{RE_NUMERO}", t)
    return numero_br(m.group(1)) if m else None


def interpretar(texto: str, hoje: date | None = None) -> Rascunho:
    """Extrai da frase tudo o que der. O que faltar, o assistente pergunta depois."""
    hoje = hoje or relogio.hoje()
    t = sem_acento(texto)
    r = Rascunho(texto=texto.strip(), data=_data_na_frase(t, hoje))
    sem_datas = re.sub(r"\b\d{1,2}/\d{1,2}(/\d{2,4})?\b", " ", t)

    if "uber" in t:
        r.app = "Uber"
    if re.search(r"\b99\b(?!\s*(reais|,|\.\d))", t) and not re.search(r"\b99\s*(reais|r\$)", t):
        r.app = "Uber + 99" if r.app == "Uber" else "99"

    if RE_EXCLUIR.search(t):
        return _interpretar_exclusao(r, texto, t)

    if RE_ENCERRAR.search(t):
        r.intencao = "encerrar_turno"
        r.por_app, resto = _valores_por_app(sem_datas)
        r.ganhos = _apos(resto, r"ganhei|ganho|ganhos|fiz|total")
        r.promocoes = _apos(resto, r"promo\w*|bonus|incentivo")
        m = re.search(rf"{RE_NUMERO}\s*corridas?", resto)
        r.qtd_corridas = int(numero_br(m.group(1))) if m else None
        r.odometro = _apos(resto, r"odometro|odo|km") or _numero_grande(resto)
        _completar_por_app(r)
        return r
    if RE_INICIAR.search(t):
        r.intencao = "iniciar_turno"
        r.odometro = _apos(sem_datas, r"odometro|odo|km") or _numero_grande(sem_datas)
        return r

    if RE_ABASTECIMENTO.search(t):
        r.intencao = "abastecimento"
        m = re.search(rf"{RE_NUMERO}\s*(?:l\b|litros?)", sem_datas)
        r.litros = numero_br(m.group(1)) if m else None
        m = re.search(rf"{RE_NUMERO}\s*km\b", sem_datas)
        r.km_rodados = numero_br(m.group(1)) if m else None
        m = re.search(rf"(?:a|por|preco)\s*(?:r\$\s*)?{RE_NUMERO}\s*(?:o litro|/l|por litro|cada)", sem_datas)
        r.preco_litro = numero_br(m.group(1)) if m else None
        r.valor = _valor(sem_datas, excluir=[r.litros, r.km_rodados, r.preco_litro])
        if re.search(r"cheio|complet", t):
            r.tanque_cheio = True
        elif re.search(r"parcial|meio tanque|nao enchi", t):
            r.tanque_cheio = False
        if r.valor is None and r.litros and r.preco_litro:
            r.valor = round(r.litros * r.preco_litro, 2)
        if r.preco_litro is None and r.valor and r.litros:
            r.preco_litro = round(r.valor / r.litros, 3)
        return r

    for padrao, categoria, tipo in PALAVRAS_CATEGORIA:
        if re.search(padrao, t):
            r.categoria, r.intencao = categoria, tipo
            break
    if r.intencao is None:
        if RE_RECEITA.search(t):
            r.intencao = "receita"
        elif re.search(r"\b(paguei|gastei|comprei|custou|despesa|gasto)\b", t):
            r.intencao = "despesa"
    r.valor = _valor(sem_datas)
    return r


def _num(nome: str) -> str:
    return f"(?P<{nome}>{RE_NUMERO[1:]}"  # RE_NUMERO com nome no grupo


_APP = r"\b(?P<app>uber|99)\b"
_SEM_UNIDADE = r"(?!\s*(?:corridas?|km\b|l\b|litros?|reais\s+de\s+promo))"
_PADROES_POR_APP = [  # (campo, regex). A ordem importa: promoção e corridas saem antes do ganho.
    ("promocoes", rf"(?:promo\w*|bonus|incentivos?)\s*(?:da\s+|na\s+|do\s+)?{_APP}\s*(?:r\$\s*)?{_num('v')}"),
    ("corridas", rf"{_APP}\s*(?:fez\s+|com\s+)?{_num('v')}\s*corridas?"),
    ("corridas", rf"{_num('v')}\s*corridas?\s*(?:na|da|no)\s+{_APP}"),
    ("ganhos", rf"{_APP}\s*(?:r\$\s*)?{_num('v')}{_SEM_UNIDADE}"
               rf"(?:\s*(?:em|com)\s*{_num('n')}\s*corridas?)?"),
]


def _valores_por_app(t: str) -> tuple[dict[str, dict[str, float]], str]:
    """Acha 'uber 150', '99 80 em 6 corridas', 'promo 99 10'. Devolve os valores e a frase sem esses trechos."""
    por_app: dict[str, dict[str, float]] = {}
    resto = t
    for campo, padrao in _PADROES_POR_APP:
        for m in re.finditer(padrao, resto):
            valores = por_app.setdefault("Uber" if m["app"] == "uber" else "99", {})
            valores.setdefault(campo, numero_br(m["v"]))
            if "n" in m.groupdict() and m["n"]:
                valores.setdefault("corridas", numero_br(m["n"]))
        resto = re.sub(padrao, " ", resto)
    return por_app, resto


def _completar_por_app(r: Rascunho) -> None:
    """Com os dois apps na frase, o total é a soma do que faltou dizer. Com um só, o total vem de 'ganhei'."""
    if not r.por_app:
        return
    if len(r.por_app) == 2:
        r.app = "Uber + 99"
    for campo, alvo in (("ganhos", "ganhos"), ("promocoes", "promocoes"), ("corridas", "qtd_corridas")):
        partes = [v[campo] for v in r.por_app.values() if campo in v]
        # promoção dita só de um app: o outro não teve
        if getattr(r, alvo) is None and (len(partes) == 2 or campo == "promocoes" and partes):
            soma = sum(partes)
            setattr(r, alvo, int(soma) if alvo == "qtd_corridas" else round(soma, 2))


def parte_99(r: Rascunho) -> dict[str, float | int | None]:
    """Quanto do total do turno foi da 99, pelo que a frase disse (99 direto ou total − Uber)."""
    saida: dict[str, float | int | None] = {"ganhos_99": None, "promocoes_99": None, "corridas_99": None}
    totais = {"ganhos": r.ganhos, "promocoes": r.promocoes, "corridas": r.qtd_corridas}
    for campo, total in totais.items():
        v99 = r.por_app.get("99", {}).get(campo)
        vuber = r.por_app.get("Uber", {}).get(campo)
        if v99 is None and vuber is not None and total is not None:
            v99 = max(total - vuber, 0)
        if v99 is not None:
            saida[f"{campo}_99"] = int(v99) if campo == "corridas" else round(float(v99), 2)
    return saida


def _interpretar_exclusao(r: Rascunho, texto: str, t: str) -> Rascunho:
    r.intencao = "excluir"
    r.data = None  # 'ontem' aqui é filtro de conversa, não data de lançamento
    if re.search(r"#\s*\d+|#?\b[ltcp]\s*\d+\b|\b(id|numero|n)\s*\d+", t):
        r.alvo = ler_referencia(re.sub(r"\b(id|numero|n)\s*", "#", t))
    if RE_ABASTECIMENTO.search(t):
        r.alvo_tipo = "Abastecimentos"
    elif re.search(r"\bturno", t):
        r.alvo_tipo = "Turnos"
    elif re.search(r"\bcorrida", t):
        r.alvo_tipo = "Corridas importadas"
    elif re.search(r"\bpromo", t):
        r.alvo_tipo = "Promoções importadas"
    else:
        for padrao, categoria, _ in PALAVRAS_CATEGORIA:
            if re.search(padrao, t):
                r.categoria = categoria
                break
    return r


def _numero_grande(t: str) -> float | None:
    for m in re.finditer(RE_NUMERO, t):
        v = numero_br(m.group(1))
        if v >= 1000:
            return v
    return None


def _valor(t: str, excluir: list[float | None] | None = None) -> float | None:
    excluir = [e for e in (excluir or []) if e is not None]
    m = re.search(rf"r\$\s*{RE_NUMERO}|{RE_NUMERO}\s*(?:reais|conto|pila)", t)
    if m:
        return numero_br(m.group(1) or m.group(2))
    for m in re.finditer(RE_NUMERO, t):
        v = numero_br(m.group(1))
        if v not in excluir and v > 0:
            return v
    return None


# ------------------------------------------------------------ perguntas -----
def proxima_pergunta(r: Rascunho, *, categorias: dict[str, tuple[str, str]], contas: list[str],
                     turnos_abertos: list[tuple[int, str]], candidatos: list[tuple[str, str]] | None = None,
                     hoje: date | None = None) -> Pergunta | None:
    """O que ainda falta para salvar, com opções prontas. None = pronto para confirmar.

    categorias: nome -> (tipo, rateio_sugerido)
    candidatos: (referência, rótulo) dos registros que podem ser excluídos (só para intencao='excluir')
    """
    hoje = hoje or relogio.hoje()
    if r.intencao is None and r.categoria is None and r.texto:
        achada = casar_categoria(r.texto, categorias)  # ex.: 'uber shop 30' com a categoria 'Uber Shop'
        if achada:
            r.categoria, r.intencao = achada, categorias[achada][0]
    if r.intencao is None:
        return Pergunta("intencao", "O que você quer lançar?", [
            ("⛽ Abastecimento", "abastecimento"), ("💸 Gasto", "despesa"), ("💰 Ganho", "receita"),
            ("🕒 Iniciar turno", "iniciar_turno"), ("🏁 Encerrar turno", "encerrar_turno"),
            ("🗑️ Excluir um lançamento", "excluir")], aceita_texto=False)

    if r.intencao == "excluir":
        candidatos = candidatos or []
        if r.alvo and r.alvo_rotulo is None:
            achado = dict(candidatos).get(r.alvo)
            if achado:
                r.alvo_rotulo = achado
            else:
                r.alvo_invalido, r.alvo = r.alvo, None
        if r.alvo is None:
            if not candidatos:
                return Pergunta("intencao", "Não achei registros com isso. Quer lançar outra coisa?", [
                    ("⛽ Abastecimento", "abastecimento"), ("💸 Gasto", "despesa"), ("💰 Ganho", "receita")],
                    aceita_texto=False)
            texto = (f"Não encontrei o #{r.alvo_invalido}. " if r.alvo_invalido else "") + \
                "Qual destes você quer excluir? (ou digite o número, ex.: L12)"
            return Pergunta("alvo", texto, [(rot, ref) for ref, rot in candidatos])
        return None

    if r.intencao == "iniciar_turno":
        if r.app is None:
            return Pergunta("app", "Em qual app?", [(a, a) for a in APPS], aceita_texto=False)
        if r.odometro is None and not r.odometro_pulado:
            return Pergunta("odometro", "Quanto marca o odômetro agora? (digite o número)", [("Pular", None)])
        return None

    if r.intencao == "encerrar_turno":
        if r.turno_id is None:
            if not turnos_abertos:
                return Pergunta("intencao", "Não há turno aberto. Quer iniciar um ou lançar outra coisa?", [
                    ("🕒 Iniciar turno", "iniciar_turno"), ("💸 Gasto", "despesa"), ("⛽ Abastecimento", "abastecimento")],
                    aceita_texto=False)
            if len(turnos_abertos) > 1:
                return Pergunta("turno_id", "Qual turno você está encerrando?",
                                [(rotulo, id_) for id_, rotulo in turnos_abertos], aceita_texto=False)
            r.turno_id = turnos_abertos[0][0]  # só um aberto: é esse
        if r.odometro is None and not r.odometro_pulado:
            return Pergunta("odometro", "Quanto marca o odômetro agora? (digite o número)", [("Pular", None)])
        if r.ganhos is None:
            if r.por_app:
                return Pergunta("ganhos", "Quanto deu o total das corridas, Uber + 99? (R$)")
            return Pergunta("ganhos", "Quanto você ganhou nas corridas? (R$)")
        if r.promocoes is None:
            return Pergunta("promocoes", "Teve promoção ou bônus? (R$)", [("Não teve", 0.0)])
        if r.qtd_corridas is None and not r.qtd_pulada:
            return Pergunta("qtd_corridas", "Quantas corridas?", [("Pular", None)])
        return None

    if r.intencao == "abastecimento":
        if r.valor is None:
            return Pergunta("valor", "Quanto você pagou? (R$)")
        if r.litros is None:
            return Pergunta("litros", "Quantos litros?")
        if r.km_rodados is None:
            return Pergunta("km_rodados", "Quantos km rodou desde o último abastecimento? (marcador parcial)")
        if r.tanque_cheio is None:
            return Pergunta("tanque_cheio", "Encheu o tanque?", [("Sim, tanque cheio", True), ("Não, parcial", False)],
                            aceita_texto=False)
        if r.conta is None:
            return Pergunta("conta", "Pagou com o quê?", [(c, c) for c in contas], aceita_texto=False)
        return None

    # despesa ou receita
    if r.categoria is not None and r.categoria not in categorias:
        r.categoria = None  # palavra-chave apontou para uma categoria que você escondeu
    if r.categoria is None and r.texto:
        r.categoria = casar_categoria(r.texto, categorias, r.intencao)
        if r.categoria and r.intencao is None:
            r.intencao = categorias[r.categoria][0]
    if r.categoria is None:
        opcoes = [(nome, nome) for nome, (tipo, _) in categorias.items()
                  if tipo == r.intencao and nome != "Combustível"]
        return Pergunta("categoria", "Em qual categoria?", opcoes, aceita_texto=False)
    if r.valor is None:
        return Pergunta("valor", "Qual o valor? (R$)")
    rateio = r.rateio or categorias.get(r.categoria, ("", "na_data"))[1]
    if rateio == "periodo" and r.competencia_inicio is None:
        return Pergunta("competencia", "Esse valor cobre qual período?", [
            ("Só este mês", "mes"), ("12 meses a partir de hoje", "12m"),
            (f"O ano de {hoje.year} (jan a dez)", "ano"), ("Tudo de uma vez (na data)", "na_data")],
            aceita_texto=False)
    if rateio == "por_km" and r.vida_util_km is None:
        return Pergunta("vida_util_km", "Dura quantos km?", [
            ("5.000 km", 5000.0), ("10.000 km", 10000.0), ("20.000 km", 20000.0), ("40.000 km", 40000.0)])
    if rateio == "por_km" and r.status is None:
        return Pergunta("status", "Você já pagou ou é uma reserva para o futuro?", [
            ("Já paguei", "realizado"), ("É provisão (reserva)", "previsto")], aceita_texto=False)
    if r.conta is None:
        return Pergunta("conta", "De qual conta?" if r.intencao == "despesa" else "Entrou em qual conta?",
                        [(c, c) for c in contas], aceita_texto=False)
    return None


def aplicar_resposta(r: Rascunho, campo: str, valor: Any, hoje: date | None = None) -> str | None:
    """Preenche o campo com a resposta (botão ou texto). Retorna mensagem de erro, se houver."""
    hoje = hoje or relogio.hoje()
    if campo == "alvo":  # botão traz a referência pronta; texto pode vir como '12', '#L12', 't5'
        ref = ler_referencia(str(valor))
        if not ref:
            return "Digite o número do registro, por exemplo L12 ou T5."
        r.alvo, r.alvo_rotulo, r.alvo_invalido = ref, None, None
        return None
    if isinstance(valor, str) and campo in ("odometro", "ganhos", "promocoes", "qtd_corridas", "valor", "litros",
                                            "km_rodados", "vida_util_km"):
        m = re.search(RE_NUMERO, valor)
        if not m:
            return "Não entendi o número. Pode digitar só os algarismos, por exemplo 152,30."
        valor = numero_br(m.group(1))
    if campo == "odometro" and valor is None:
        r.odometro_pulado = True
    elif campo == "qtd_corridas" and valor is None:
        r.qtd_pulada = True
    elif campo == "qtd_corridas":
        r.qtd_corridas = int(valor)
    elif campo == "competencia":
        _aplicar_competencia(r, valor, hoje)
    else:
        setattr(r, campo, valor)
    if r.intencao == "abastecimento" and r.valor and r.litros and r.preco_litro is None:
        r.preco_litro = round(r.valor / r.litros, 3)
    return None


def _aplicar_competencia(r: Rascunho, opcao: str, hoje: date) -> None:
    d = r.data or hoje
    if opcao == "na_data":
        r.rateio = "na_data"
        r.competencia_inicio = d
        return
    r.rateio = "periodo"
    if opcao == "mes":
        inicio = date(d.year, d.month, 1)
        fim = date(d.year + d.month // 12, d.month % 12 + 1, 1) - timedelta(days=1)
    elif opcao == "12m":
        inicio, fim = d, d + timedelta(days=364)
    else:
        inicio, fim = date(d.year, 1, 1), date(d.year, 12, 31)
    r.competencia_inicio, r.competencia_fim = inicio, fim


def brl(v: float | None) -> str:
    return "–" if v is None else f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def resumo(r: Rascunho, hoje: date | None = None) -> str:
    """Texto de confirmação do que vai ser salvo."""
    hoje = hoje or relogio.hoje()
    d = (r.data or hoje).strftime("%d/%m/%Y")
    if r.intencao == "excluir":
        return f"Excluir **{r.alvo_rotulo}** de vez? Não dá para desfazer."
    if r.intencao == "iniciar_turno":
        odo = f", odômetro {r.odometro:,.0f}".replace(",", ".") if r.odometro else ""
        return f"Iniciar turno na **{r.app}** agora ({relogio.agora():%H:%M}){odo}."
    if r.intencao == "encerrar_turno":
        partes = [f"ganhos **{brl(r.ganhos)}**", f"promoções {brl(r.promocoes)}"]
        p99 = parte_99(r)
        if p99["ganhos_99"] is not None and r.ganhos:
            partes[0] += f" (Uber {brl(r.ganhos - p99['ganhos_99'])}, 99 {brl(p99['ganhos_99'])})"
        if r.qtd_corridas is not None:
            partes.append(f"{r.qtd_corridas} corridas")
        if r.odometro:
            partes.append(f"odômetro {r.odometro:,.0f}".replace(",", "."))
        return f"Encerrar turno agora ({relogio.agora():%H:%M}): " + ", ".join(partes) + "."
    if r.intencao == "abastecimento":
        cheio = "tanque cheio" if r.tanque_cheio else "parcial"
        litros = f"{r.litros:.2f}".replace(".", ",")
        km = f"{r.km_rodados:.1f}".replace(".", ",")
        return (f"Abastecimento em {d}: **{brl(r.valor)}**, {litros} L a {brl(r.preco_litro)}/L, "
                f"{km} km desde o último, {cheio}, pago com {r.conta}.")
    tipo = "Gasto" if r.intencao == "despesa" else "Ganho"
    texto = f"{tipo} em {d}: **{brl(r.valor)}** em *{r.categoria}*, conta {r.conta}"
    if r.rateio == "periodo":
        texto += f", dividido de {r.competencia_inicio:%d/%m/%Y} a {r.competencia_fim:%d/%m/%Y}"
    if r.vida_util_km:
        texto += f", dividido por {r.vida_util_km:,.0f} km".replace(",", ".")
    if r.status == "previsto":
        texto += " (provisão, ainda não pago)"
    return texto + "."


# ---------------------------------------------------------------- gravar ----
def gravar(engine, r: Rascunho, *, veiculo: str | None, hoje: date | None = None) -> str:
    """Salva o rascunho no livro-caixa. Retorna a mensagem de confirmação."""
    from livro_caixa import db

    hoje = hoje or relogio.hoje()
    agora = relogio.hora_atual()
    d = r.data or hoje
    if r.intencao == "excluir":
        from livro_caixa import exclusao

        n = exclusao.excluir(engine, [r.alvo])
        return f"Excluído: {r.alvo_rotulo}. 🗑️" if n else f"O #{r.alvo} já não existia."
    if r.intencao == "iniciar_turno":
        veiculo_id = int(db.consultar(engine, "select id from raw.veiculos where apelido = :a", a=veiculo)["id"].iloc[0])
        id_ = db.inserir(engine, "turnos", {"veiculo_id": veiculo_id, "data": hoje, "app": r.app,
                                            "hora_inicio": agora, "odometro_inicio": r.odometro})
        return f"Turno iniciado (#T{id_}). Bom trabalho! 🚗"
    if r.intencao == "encerrar_turno":
        valores = {"hora_fim": agora, "odometro_fim": r.odometro, "ganhos_corridas": r.ganhos,
                   "promocoes": r.promocoes or 0, "qtd_corridas": r.qtd_corridas}
        p99 = parte_99(r)
        app_turno = db.consultar(engine, "select app from raw.turnos where id = :i", i=int(r.turno_id))["app"].iloc[0]
        misto = app_turno == "Uber + 99" or (
            p99["ganhos_99"] is not None and r.ganhos and 0 < p99["ganhos_99"] < r.ganhos)
        if misto and any(v is not None for v in p99.values()):
            valores.update(p99, app="Uber + 99")
        db.atualizar(engine, "turnos", int(r.turno_id), valores)
        return f"Turno encerrado (#T{r.turno_id}). ✅"
    if r.intencao == "abastecimento":
        abast = db.lancar_abastecimento(engine, veiculo=veiculo, data=d, hora=agora, km_rodados=r.km_rodados,
                                        litros=r.litros, preco_litro=r.preco_litro, valor_pago=r.valor,
                                        tanque_cheio=bool(r.tanque_cheio), conta=r.conta)
        lanc = db.consultar(engine, "select lancamento_id from raw.abastecimentos where id = :i", i=abast)
        return f"Abastecimento salvo (#L{int(lanc['lancamento_id'].iloc[0])}). ⛽"
    centro = db.consultar(engine, """select cc.nome from raw.categorias c
                                     join raw.centros_custo cc on cc.id = c.centro_custo_id
                                     where c.nome = :n and c.tipo = :t""", n=r.categoria, t=r.intencao)
    do_carro = not centro.empty and centro["nome"].iloc[0] == "Carro"
    id_ = db.lancar(engine, data=d, descricao=r.texto or r.categoria, valor=r.valor, tipo=r.intencao,
              categoria=r.categoria, conta=r.conta, status=r.status or "realizado", rateio=r.rateio,
              competencia_inicio=r.competencia_inicio if r.rateio == "periodo" else None,
              competencia_fim=r.competencia_fim if r.rateio == "periodo" else None,
              vida_util_km=r.vida_util_km, veiculo=veiculo if do_carro else None, origem="chat")
    return f"Lançamento salvo (#L{id_}). ✅"


ROTULOS_INTENCAO = {"abastecimento": "Abastecimento", "despesa": "Gasto", "receita": "Ganho",
                    "iniciar_turno": "Iniciar turno", "encerrar_turno": "Encerrar turno", "excluir": "Excluir"}


def entendi(r: Rascunho) -> str | None:
    """O que foi reconhecido na frase, para o usuário conferir de cara."""
    partes = []
    if r.intencao:
        partes.append(ROTULOS_INTENCAO[r.intencao])
    if r.intencao == "excluir":
        if r.alvo:
            partes.append(f"#{r.alvo}")
        elif r.alvo_tipo != "Lançamentos e turnos":
            partes.append(r.alvo_tipo.lower())
    if r.categoria:
        partes.append(r.categoria)
    if r.valor is not None:
        partes.append(brl(r.valor))
    if r.litros is not None:
        partes.append(f"{r.litros:.2f} L".replace(".", ","))
    if r.km_rodados is not None:
        partes.append(f"{r.km_rodados:.0f} km rodados")
    if r.tanque_cheio is not None:
        partes.append("tanque cheio" if r.tanque_cheio else "parcial")
    if r.app:
        partes.append(r.app)
    if r.odometro is not None:
        partes.append(f"odômetro {r.odometro:,.0f}".replace(",", "."))
    if r.ganhos is not None:
        partes.append(f"ganhos {brl(r.ganhos)}")
    if r.promocoes:
        partes.append(f"promoções {brl(r.promocoes)}")
    if r.qtd_corridas is not None:
        partes.append(f"{r.qtd_corridas} corridas")
    if r.data:
        partes.append(r.data.strftime("%d/%m"))
    return "Entendi: " + " · ".join(partes) if partes else None
