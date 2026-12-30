# -*- coding: utf-8 -*-

# """
# Sistema de Gestão e Vendas - Frenética (A.A.A.T.J.B.)
# Desenvolvido por: Edílson Alves da Silva (Edy-py)
# Contato: edilsonalvesprofissional@gmail.com
# © 2026 - Todos os direitos reservados.
# """

import streamlit as st
import pandas as pd
import plotly.express as px
from core.database import get_session, Associados
from core.data_manager import get_vendas_df
from core.utils import format_currency, format_telefone
from core import strings_config as s
from paginas.associados import atualizar_expiracao_socios

PERFIS_PERMITIDOS = ("admin", "financeiro")

# Parte do valor já recebida em cada status. Status desconhecido conta como nada recebido.
FRACAO_RECEBIDA = {"Pagamento Pendente": 0.0, "Pago 50%": 0.5, "Pago": 1.0}

def calcular_recebido(df_vendas):
    """Soma o que já entrou em caixa, conforme o status de pagamento."""
    fracao = df_vendas["status_pagamento"].map(FRACAO_RECEBIDA).astype(float).fillna(0.0)
    return float((df_vendas["preco_venda_total"] * fracao).sum())

def faturamento_por_dia(df_vendas):
    """Faturamento somado por dia, em ordem cronológica."""
    df = df_vendas.dropna(subset=["data"])
    dias = df["data"].dt.normalize().rename("Dia")
    return df.groupby(dias)["preco_venda_total"].sum().reset_index(name="Valor")

def ranking_produtos(df_vendas, limite=5):
    """Produtos com mais unidades vendidas, do maior para o menor."""
    produtos = df_vendas["nome_prod"].fillna("Sem nome").rename("Produto")
    ranking = df_vendas.groupby(produtos)["qtd_vendida"].sum().reset_index(name="Quantidade")
    return ranking.sort_values(["Quantidade", "Produto"], ascending=[False, True]).head(limite)

def proteger_csv(valor):
    """Impede que o Excel execute como fórmula um texto vindo do banco."""
    if isinstance(valor, str) and valor.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + valor
    return valor

def gerar_csv(df):
    """CSV em UTF-8 com BOM (acentos corretos no Excel) e sem fórmulas."""
    return df.map(proteger_csv).to_csv(index=False).encode("utf-8-sig")

def _render_graficos(df_vendas):
    col_g1, col_g2 = st.columns(2)

    with col_g1:
        st.markdown("### 🗓️ Evolução de Vendas")
        fig_lin = px.line(faturamento_por_dia(df_vendas), x="Dia", y="Valor", markers=True,
                          labels={"Valor": "Faturamento (R$)"},
                          color_discrete_sequence=[s.COR_AZUL_MARCA])
        fig_lin.update_xaxes(tickformat="%d/%m/%Y", hoverformat="%d/%m/%Y")
        st.plotly_chart(fig_lin, width="stretch")

    with col_g2:
        st.markdown("### 🏆 Produtos Mais Vendidos")
        fig_bar = px.bar(ranking_produtos(df_vendas), x="Quantidade", y="Produto", orientation="h",
                         color_discrete_sequence=[s.COR_AMARELO_MARCA])
        fig_bar.update_yaxes(categoryorder="total ascending")  # maior barra em cima
        st.plotly_chart(fig_bar, width="stretch")

def _render_socios_inativos(socios):
    st.markdown("<h3 style='color: #dc2626;'>⚠️ Gestão de Sócios Expirados / Inativos</h3>", unsafe_allow_html=True)
    st.caption("Atletas com o plano de sócio vencido (30 dias) ou aguardando ativação.")

    if not socios:
        st.success("🎉 Excelente! Não há sócios expirados ou pendentes de ativação no momento.")
        return

    df_inativos = pd.DataFrame([{
        "Atleta": socio.nome,
        "CPF / Código": socio.codigo_unico,
        "Telefone de Contato": format_telefone(socio.telefone) or "Não cadastrado",
        "Situação": "🔴 INATIVO"
    } for socio in socios])
    st.dataframe(df_inativos, width="stretch", hide_index=True)

    st.download_button(
        label="📥 Baixar Lista de Inativos para Cobrança",
        data=gerar_csv(df_inativos),
        file_name=f"socios_inativos_{pd.Timestamp.now().strftime('%d_%m_%Y')}.csv",
        mime="text/csv"
    )

def render_dashboard():
    if st.session_state.get("role") not in PERFIS_PERMITIDOS:
        st.error("Acesso restrito.")
        return

    st.markdown(f"<h2 style='color: {s.COR_AZUL_MARCA};'>📊 Painel de Controle Financeiro e Atletas</h2>", unsafe_allow_html=True)

    with get_session() as session:
        # Sem isto, quem venceu hoje só sairia dos ativos após abrir outra aba.
        atualizar_expiracao_socios(session)
        socios = session.query(Associados).order_by(Associados.nome).all()
        socios_ativos = sum(1 for socio in socios if socio.status == "Ativo")
        socios_inativos = [socio for socio in socios if socio.status == "Inativo"]

        df_vendas = get_vendas_df()
        total_faturado = float(df_vendas["preco_venda_total"].sum())
        total_recebido = calcular_recebido(df_vendas)

        c1, c2, c3 = st.columns(3)
        c1.metric("💰 Faturamento Bruto", format_currency(total_faturado))
        c2.metric("✅ Valor Recebido", format_currency(total_recebido),
                  help="Vendas pagas mais metade das vendas com status \"Pago 50%\".")
        c3.metric("⏳ Valor a Receber", format_currency(total_faturado - total_recebido))

        c4, c5, c6 = st.columns(3)
        c4.metric("📈 Lucro Líquido", format_currency(float(df_vendas["lucro"].sum())),
                  help="Considera todas as vendas, inclusive as ainda não pagas.")
        c5.metric("📦 Pedidos Totais", len(df_vendas))
        c6.metric("🦁 Sócios Ativos", f"{socios_ativos} atletas")

        st.divider()
        if df_vendas.empty:
            st.info(s.DASH["MSG_SEM_VENDAS"])
        else:
            _render_graficos(df_vendas)

        st.divider()
        _render_socios_inativos(socios_inativos)
