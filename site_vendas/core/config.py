# -*- coding: utf-8 -*-
"""Caminhos do projeto e leitura de segredos.

Segredos NUNCA ficam no código: vêm de `.streamlit/secrets.toml` (local),
do painel "Secrets" do Streamlit Cloud ou de variáveis de ambiente.
"""
import os
from pathlib import Path

import streamlit as st

BASE_DIR = Path(__file__).resolve().parent.parent
IMAGENS_DIR = BASE_DIR / "imagens"


def ler_segredo(secao, chave, env=None, padrao=None):
    """Lê `[secao] chave` dos secrets; se não houver, tenta a variável `env`."""
    try:
        if secao in st.secrets and chave in st.secrets[secao]:
            return st.secrets[secao][chave]
    except FileNotFoundError:
        pass  # Nenhum secrets.toml: normal em desenvolvimento e nos testes.
    if env and os.environ.get(env):
        return os.environ[env]
    return padrao
