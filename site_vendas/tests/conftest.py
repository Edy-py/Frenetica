# -*- coding: utf-8 -*-
"""Configuração comum dos testes.

Tudo que está fora de função roda ANTES de qualquer import de `core`, porque
`core.database` abre a conexão já no import. Os testes usam um SQLite
temporário e nunca enxergam `secrets.toml` nem o banco de verdade.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

_PASTA_TEMP = Path(tempfile.mkdtemp(prefix="frenetica_testes_"))
_BANCO_TEMP = _PASTA_TEMP / "teste.db"

os.environ["DATABASE_URL"] = f"sqlite:///{_BANCO_TEMP.as_posix()}"
os.environ.pop("ADMIN_USUARIO", None)
os.environ.pop("ADMIN_SENHA", None)

from streamlit import config as st_config  # noqa: E402

# `ler_segredo` prefere os secrets às variáveis de ambiente: sem isto, um
# secrets.toml local faria os testes apagarem as tabelas do banco real.
st_config.set_option("secrets.files", [str(_PASTA_TEMP / "nao_existe.toml")])

import streamlit as st  # noqa: E402

from core import seguranca  # noqa: E402
from core.database import Base, engine, get_session, init_db  # noqa: E402

if engine.url.database != _BANCO_TEMP.as_posix():
    raise RuntimeError("Os testes não estão no banco temporário. Execução abortada.")

seguranca.CUSTO_BCRYPT = 4  # custo mínimo: só nos testes, para serem rápidos


@pytest.fixture(autouse=True)
def _ambiente_isolado(monkeypatch):
    """Nenhum teste herda credenciais de administrador do ambiente."""
    monkeypatch.delenv("ADMIN_USUARIO", raising=False)
    monkeypatch.delenv("ADMIN_SENHA", raising=False)


@pytest.fixture
def session():
    """Sessão com todas as tabelas vazias e o cache de dados limpo."""
    init_db()
    with engine.begin() as conexao:
        for tabela in reversed(Base.metadata.sorted_tables):
            conexao.execute(tabela.delete())
    st.cache_data.clear()
    sessao = get_session()
    yield sessao
    sessao.close()
    st.cache_data.clear()


def pytest_sessionfinish(session, exitstatus):
    engine.dispose()
    shutil.rmtree(_PASTA_TEMP, ignore_errors=True)
