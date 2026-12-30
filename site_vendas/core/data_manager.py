# -*- coding: utf-8 -*-

# """
# Sistema de Gestão e Vendas - Frenética (A.A.A.T.J.B.)
# Desenvolvido por: Edílson Alves da Silva (Edy-py)
# Contato: edilsonalvesprofissional@gmail.com
# © 2026 - Todos os direitos reservados.
# """

import streamlit as st
import pandas as pd
from core.database import get_session, Vendas

COLUNAS_VENDAS = [
    "id", "nome_prod", "qtd_vendida", "lucro", "status_pagamento", "data",
    "nome_cliente", "telefone", "metodo_pagamento", "preco_venda_total",
]

@st.cache_data(ttl=600)
def get_vendas_df():
    """Todas as vendas em um DataFrame. Sem vendas, vem vazio mas com as colunas."""
    with get_session() as session:
        linhas = [
            {coluna: getattr(venda, coluna) for coluna in COLUNAS_VENDAS}
            for venda in session.query(Vendas).all()
        ]

    df = pd.DataFrame(linhas, columns=COLUNAS_VENDAS)
    for coluna in ("qtd_vendida", "lucro", "preco_venda_total"):
        df[coluna] = pd.to_numeric(df[coluna], errors="coerce").fillna(0)
    df["data"] = pd.to_datetime(df["data"], errors="coerce")
    return df

def clear_cache():
    """Limpa o cache de dados do portal."""
    st.cache_data.clear()
