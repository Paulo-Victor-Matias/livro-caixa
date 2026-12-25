import io
from datetime import date, time

import pytest

from livro_caixa import importadores as imp

# Trecho no mesmo layout que o pdfplumber extrai do PDF semanal da Uber (valores fictícios).
# O PDF usa um caractere nulo no lugar dos dois-pontos das horas.
TEXTO_PDF = """Relatório semanal
29 de dez. de 2025 4h - 2 de jan. de 2026 16h
Fulano de Tal 3 of 6
Transações
Processado Evento Seus ganhos Saldo
sex., 2 de jan. Uber X R$ 11,00 R$ 11,00
10\x0038 2 de jan. 10\x0006 R$ 61,00
qui., 1 de jan. Comissão de promoção e desenvolvimento da R$ 30,00 R$ 30,00
10\x0024 plataforma concedida pela Uber BV - R$ 30,00 R$ 50,00
extra por concluir 30 viagens de usuários
1 de jan. 10\x0024
Fulano de Tal 4 of 6
Relatório semanal
29 de dez. de 2025 4h - 2 de jan. de 2026 16h
Processado Evento Seus ganhos Saldo
ter., 30 de dez. Prioridade R$ 8,84 R$ 8,84
9\x0005 30 de dez. 8\x0049 R$ 20,00
"""

# Outro layout possível (uma informação por linha)
TEXTO_PDF_LINHAS = """Relatório semanal
29 de dez. de 2025 4h - 2 de jan. de 2026 16h
Transações
sex., 2 de jan.
10:38
Uber X
2 de jan. 10:06
R$ 11,00 R$ 11,00
R$ 61,00
Processado Evento Seus ganhos Saldo
"""


def test_le_corridas_e_promocoes_do_pdf_semanal():
    corridas, promos = imp.ler_relatorio_semanal_uber(TEXTO_PDF)
    assert len(corridas) == 2 and len(promos) == 1
    c = {x["categoria"]: x for x in corridas}
    assert c["Uber X"]["data"] == date(2026, 1, 2)  # virada de ano
    assert c["Uber X"]["hora"] == time(10, 6) and c["Uber X"]["ganho"] == 11.0
    assert c["Prioridade"]["data"] == date(2025, 12, 30)
    assert promos[0]["valor"] == 30.0 and "promoção" in promos[0]["descricao"]


def test_le_layout_uma_informacao_por_linha():
    corridas, _ = imp.ler_relatorio_semanal_uber(TEXTO_PDF_LINHAS)
    assert len(corridas) == 1
    assert corridas[0]["categoria"] == "Uber X" and corridas[0]["hora"] == time(10, 6)


def test_chave_unica_evita_duplicar_mesma_corrida():
    a, _ = imp.ler_relatorio_semanal_uber(TEXTO_PDF)
    b, _ = imp.ler_relatorio_semanal_uber(TEXTO_PDF)
    assert [x["chave_unica"] for x in a] == [x["chave_unica"] for x in b]


def test_pdf_sem_periodo_da_erro_claro():
    with pytest.raises(ValueError, match="período"):
        imp.ler_relatorio_semanal_uber("arquivo qualquer")


def test_abastecimentos_no_formato_da_planilha():
    csv = io.StringIO(
        "Data;Hora;Km rodados;Litros;Preço álcool (R$/L);Valor pago (R$);Consumo (km/L);Custo (R$/km);Tanque cheio\n"
        "30/11/2026;10:42;394,5;11,13;4,49;50,0;;;N\n"
        "03/12/2026;12:42;131,9;42,28;3,95;166,99;9,86;0,41;S\n"
        ";;;;;;;;\n"
    )
    regs = imp.ler_abastecimentos_csv(csv)
    assert len(regs) == 2
    assert regs[0]["tanque_cheio"] is False and regs[1]["tanque_cheio"] is True
    assert regs[1]["data"] == date(2026, 12, 3) and regs[1]["km_rodados"] == 131.9
    assert regs[1]["valor_pago"] == 166.99


def test_csv_de_corridas_gera_mesma_chave_do_pdf():
    csv = io.StringIO("data;hora;app;categoria;ganho;km;minutos;valor_passageiro\n02/01/2026;10:06;Uber;Uber X;11,00;9,31;13,1;15,93\n")
    regs = imp.ler_corridas_csv(csv)
    corridas, _ = imp.ler_relatorio_semanal_uber(TEXTO_PDF)
    pdf_uberx = next(c for c in corridas if c["categoria"] == "Uber X")
    assert regs[0]["chave_unica"] == pdf_uberx["chave_unica"]
    assert regs[0]["km"] == 9.31


def test_abastecimento_csv_tem_chave_para_nao_duplicar():
    csv = io.StringIO("Data;Hora;Km rodados;Litros;Preço álcool (R$/L);Valor pago (R$);Tanque cheio\n"
                      "03/12/2026;12:42;131,9;42,28;3,95;166,99;S\n")
    assert imp.ler_abastecimentos_csv(csv)[0]["chave_origem"] == "csv_abast|2026-12-03|12:42:00|131.9|42.28"


# ----- arquivo "Baixar dados" da 99 (mesmo formato do Excel real; IDs e pessoas fictícios) -----
COLUNAS_99 = ["Order ID", "Order status", "Order call time for PAX", "Driver answer time", "Departure Time",
              "Cancel Time", "Order complete time", "Arrive time for Driver", "Order duration", "Charged  Distance",
              "Payment Type", "Total fee"]
LINHAS_99 = [
    [22108700000001, "finished", "2026-12-15 20:16:27", "2026-12-15 20:17:31", "2026-12-15 20:16:27", None,
     "2026-12-15 20:38:34", "2026-12-15 20:23:08", 871, 5.79, None, 11.5],
    [22108700000002, "unfinished", "2026-12-15 19:16:42", "2026-12-15 19:18:32", "2026-12-15 19:16:41",
     "2026-12-15 19:20:20", "2026-12-15 19:20:20", None, 0, 0, "Free of charge", None],
    [22108800000003, "finished", "2026-12-19 03:59:05", "2026-12-19 04:02:30", "2026-12-19 03:59:04", None,
     "2026-12-19 04:31:14", "2026-12-19 04:08:39", 1349, 10.45, None, 19.1],
]


def excel_99(caminho):
    import pandas as pd

    df = pd.DataFrame(LINHAS_99, columns=COLUNAS_99)
    for c in COLUNAS_99[2:8]:
        df[c] = pd.to_datetime(df[c])
    with pd.ExcelWriter(caminho) as w:
        pd.DataFrame({"Driver ID": [1], "Driver Name": ["Pessoa Fictícia"]}).to_excel(w, sheet_name="driver_base",
                                                                                     index=False)
        df.to_excel(w, sheet_name="order_info", index=False)
    return caminho


def test_99_le_so_concluidas_e_converte_o_fuso_da_china(tmp_path):
    corridas = imp.ler_corridas_99(str(excel_99(tmp_path / "99.xlsx")), "99.xlsx")
    assert len(corridas) == 2  # a cancelada fica de fora
    c = corridas[0]
    assert (c["data"], c["hora"], c["app"]) == (date(2026, 12, 15), time(9, 17), "99")  # 20:17 na China
    assert (c["km"], c["minutos"], c["valor_passageiro"], c["ganho"]) == (5.79, 14.5, 11.5, None)
    assert corridas[1]["data"] == date(2026, 12, 18)  # 03:59 do dia 19 na China = 16:59 do dia 18 aqui


def test_99_csv_salvo_pelo_excel_gera_a_mesma_chave(tmp_path):
    import pandas as pd

    df = pd.DataFrame(LINHAS_99, columns=COLUNAS_99)
    df["Order ID"] = "2,21087E+13"  # o Excel corta o número ao salvar em CSV
    df.to_csv(tmp_path / "99.csv", sep=";", decimal=",", index=False)
    do_csv = imp.ler_corridas_99(str(tmp_path / "99.csv"), "99.csv")
    do_excel = imp.ler_corridas_99(str(excel_99(tmp_path / "99.xlsx")), "99.xlsx")
    assert [c["chave_unica"] for c in do_csv] == [c["chave_unica"] for c in do_excel]


def test_99_arquivo_errado_da_mensagem_clara(tmp_path):
    (tmp_path / "x.csv").write_text("data;valor\n2026-12-01;10\n")
    with pytest.raises(ValueError, match="arquivo da 99"):
        imp.ler_corridas_99(str(tmp_path / "x.csv"), "x.csv")
    with pytest.raises(ValueError, match="sem senha"):
        imp.ler_corridas_99(io.BytesIO(b"nao e excel"), "protegido.xlsx")


def test_pdf_ignora_transferencia_para_conta_bancaria():
    texto = TEXTO_PDF + ("seg., 21 de dez. Transferido para a conta bancária -R$ 548,72 R$ 0,00\n"
                         "4\x0016 21 de dez. 4\x0016\n")
    corridas, promos = imp.ler_relatorio_semanal_uber(texto)
    assert all("ransfer" not in c["categoria"] for c in corridas)
    assert len(corridas) == 2 and len(promos) == 1
