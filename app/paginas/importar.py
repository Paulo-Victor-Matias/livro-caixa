"""Importação de arquivos que você baixa dos apps. Nenhuma senha passa por aqui."""
from __future__ import annotations

import pandas as pd
import streamlit as st
from comum import brl, consultar, engine, veiculos

from livro_caixa import db, importadores


def pagina():
    st.title("📥 Importar relatórios")
    e = engine()
    st.markdown("Você baixa o arquivo no site ou app da plataforma e sobe aqui. "
                "**Nenhuma senha ou login passa por este sistema.**")

    st.subheader("Relatório semanal da Uber (PDF)")
    st.caption("drivers.uber.com → Ganhos → Relatórios semanais → Baixar o PDF")
    pdf = st.file_uploader("PDF semanal", type=["pdf"], key="pdf")
    if pdf:
        try:
            corridas, promos = importadores.ler_relatorio_semanal_uber(importadores.extrair_texto_pdf(pdf))
        except ValueError as erro:
            st.error(str(erro))
        else:
            st.write(f"{len(corridas)} corridas (R$ {sum(c['ganho'] for c in corridas):,.2f}) e "
                     f"{len(promos)} promoções (R$ {sum(p['valor'] for p in promos):,.2f}) encontradas.")
            if corridas:
                st.dataframe(pd.DataFrame(corridas)[["data", "hora", "categoria", "ganho"]], hide_index=True,
                             width="stretch")
            if st.button("Importar PDF", type="primary"):
                novas, _ = db.mesclar_corridas(e, corridas)
                n_promos = db.inserir_promocoes(e, promos)
                st.success(f"{novas} corridas e {n_promos} promoções novas. Repetidas foram ignoradas.")

    st.subheader("Corridas com km e minutos (CSV)")
    st.caption("Completa as corridas do PDF com distância, duração e valor pago pelo passageiro.")
    modelo = pd.DataFrame([{"data": "17/12/2026", "hora": "10:06", "app": "Uber", "categoria": "Uber X",
                            "ganho": "10,96", "km": "9,31", "minutos": "13,1", "valor_passageiro": "15,93"}])
    st.download_button("Baixar modelo CSV", modelo.to_csv(sep=";", index=False).encode("utf-8"),
                       "modelo_corridas.csv", "text/csv")
    csv = st.file_uploader("CSV de corridas", type=["csv"], key="csv_corridas")
    if csv and st.button("Importar corridas"):
        try:
            novas, existentes = db.mesclar_corridas(e, importadores.ler_corridas_csv(csv))
            st.success(f"{novas} corridas novas; {existentes} já existiam e foram completadas.")
        except ValueError as erro:
            st.error(str(erro))

    st.subheader("Corridas da 99 (arquivo Baixar dados)")
    st.caption("App 99 Motorista → Configurações → Privacidade → Baixar dados. O Excel chega por e-mail com "
               "senha (código por SMS). Abra no Excel, apague as abas driver_base, card_info e device_info e "
               "salve uma cópia sem senha (Salvar como → Ferramentas → Opções gerais). Só a aba order_info é lida.")
    arq99 = st.file_uploader("Excel ou CSV da 99", type=["xlsx", "csv"], key="arquivo_99")
    if arq99:
        try:
            corridas99 = importadores.ler_corridas_99(arq99, arq99.name)
        except ValueError as erro:
            st.error(str(erro))
        else:
            if not corridas99:
                st.info("Nenhuma corrida concluída no arquivo.")
            else:
                prev = pd.DataFrame(corridas99)
                st.write(f"{len(prev)} corridas concluídas, {brl(prev['valor_passageiro'].sum())} pagos pelos "
                         "passageiros.")
                st.dataframe(prev[["data", "hora", "km", "minutos", "valor_passageiro"]].rename(
                    columns={"valor_passageiro": "pago pelo passageiro"}), hide_index=True, width="stretch")
                st.caption("Horários já convertidos para Brasília (o arquivo vem no fuso da China, 11 h à "
                           "frente). O ganho de cada corrida não vem no arquivo: o app reparte o ganho da 99 do "
                           "turno entre as corridas, pela tarifa. Canceladas ficam de fora.")
                if st.button("Importar corridas da 99", type="primary", key="importar_99"):
                    novas, existentes = db.mesclar_corridas(e, corridas99)
                    st.success(f"{novas} corridas novas da 99; {existentes} já existiam.")

    st.subheader("Planilha de abastecimentos (CSV)")
    v = veiculos()
    csv_ab = st.file_uploader("CSV de abastecimentos", type=["csv"], key="csv_ab")
    if csv_ab:
        if v.empty:
            st.warning("Cadastre o veículo antes.")
            return
        try:
            regs = importadores.ler_abastecimentos_csv(csv_ab)
        except ValueError as erro:
            st.error(str(erro))
            return
        st.write(f"{len(regs)} abastecimentos encontrados.")
        contas = consultar("select nome from raw.contas order by id")["nome"].tolist()
        conta = st.selectbox("Pagos com", contas)
        if st.button("Importar abastecimentos"):
            novos, repetidos = db.importar_abastecimentos(e, v["apelido"].iloc[0], regs, conta=conta)
            st.success(f"{novos} abastecimentos importados (e lançados no livro-caixa); {repetidos} já existiam.")
