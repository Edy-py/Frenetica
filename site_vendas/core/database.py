# -*- coding: utf-8 -*-

# """
# Sistema de Gestão e Vendas - Frenética (A.A.A.T.J.B.)
# Desenvolvido por: Edílson Alves da Silva (Edy-py)
# Contato: edilsonalvesprofissional@gmail.com
# © 2026 - Todos os direitos reservados.
# """

import streamlit as st
from sqlalchemy import create_engine, Column, Integer, String, Float, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker
from datetime import datetime

from core.config import BASE_DIR, ler_segredo

Base = declarative_base()

# --- MODELOS DAS TABELAS ---

class Estoque(Base):
    __tablename__ = 'estoque'
    id = Column(Integer, primary_key=True)
    nome_produto = Column(String, unique=True)
    quantidade = Column(Integer)
    preco_custo = Column(Float)
    preco_venda_un = Column(Float)
    preco_kit = Column(Float, nullable=True)
    personalizavel = Column(Boolean, default=False)
    foto_url = Column(String, nullable=True) # Nome do arquivo na pasta imagens/produtos

class Vendas(Base):
    __tablename__ = 'vendas'
    id = Column(Integer, primary_key=True)
    nome_prod = Column(String)
    qtd_vendida = Column(Integer)
    preco_venda_total = Column(Float)
    lucro = Column(Float)
    data = Column(DateTime, default=datetime.now)
    nome_cliente = Column(String)
    telefone = Column(String)
    tamanho = Column(String, nullable=True)
    personalizacao = Column(String, nullable=True)
    status_pagamento = Column(String, default="Pagamento Pendente")
    metodo_pagamento = Column(String)
    is_associado = Column(Boolean, default=False)

class Associados(Base):
    __tablename__ = 'associados'
    id = Column(Integer, primary_key=True)
    nome = Column(String)
    codigo_unico = Column(String, unique=True)
    status = Column(String, default="Ativo")
    telefone = Column(String)
    data_ativacao = Column(DateTime, nullable=True)

class Parceiros(Base):
    __tablename__ = 'parceiros'
    id = Column(Integer, primary_key=True)
    nome = Column(String, unique=True)
    vantagem = Column(String)
    logo_url = Column(String, nullable=True) 

class Usuarios(Base):
    """Contas de acesso ao sistema. Guarda apenas o hash bcrypt da senha."""
    __tablename__ = 'usuarios'
    id = Column(Integer, primary_key=True)
    usuario = Column(String, unique=True, nullable=False)  # sempre em minúsculas
    nome = Column(String, nullable=False)
    senha_hash = Column(String, nullable=False)
    telefone = Column(String, nullable=True)  # WhatsApp para avisos de venda
    role = Column(String, nullable=False)  # chave de core.permissoes.PERFIS
    ativo = Column(Boolean, default=True, nullable=False)
    deve_trocar_senha = Column(Boolean, default=True, nullable=False)
    tentativas_falhas = Column(Integer, default=0, nullable=False)
    bloqueado_ate = Column(DateTime, nullable=True)
    criado_em = Column(DateTime, default=datetime.now)
    ultimo_login = Column(DateTime, nullable=True)

class KitComponentes(Base):
    """Produtos que formam cada kit (o kit também é uma linha de `estoque`)."""
    __tablename__ = 'kit_componentes'
    id = Column(Integer, primary_key=True)
    kit_id = Column(Integer, ForeignKey('estoque.id', ondelete='CASCADE'), nullable=False, index=True)
    produto_id = Column(Integer, ForeignKey('estoque.id', ondelete='CASCADE'), nullable=False, index=True)
    quantidade = Column(Integer, default=1, nullable=False)

class Mensagens(Base):
    """Fila de mensagens de WhatsApp geradas pelos pedidos."""
    __tablename__ = 'mensagens'
    id = Column(Integer, primary_key=True)
    venda_ids = Column(String, nullable=False, default=",")  # formato ",12,13,"
    destino = Column(String, nullable=False)  # "cliente" ou "vendedor"
    nome = Column(String)
    telefone = Column(String, nullable=False)
    texto = Column(String, nullable=False)
    # pendente -> enviando -> enviada | erro; ou cancelada (estorno)
    status = Column(String, default="pendente", nullable=False, index=True)
    criado_em = Column(DateTime, default=datetime.now)
    enviado_em = Column(DateTime, nullable=True)

# --- CONEXÃO ---

@st.cache_resource
def get_engine():
    """Usa a URL dos secrets; sem nenhuma URL configurada, cai no SQLite local.

    Se a URL existe mas está errada, o erro aparece: trocar para um SQLite
    vazio em silêncio faria vendas reais serem gravadas no banco errado.
    """
    db_url = ler_segredo("database", "url", env="DATABASE_URL")
    if not db_url:
        db_url = f"sqlite:///{(BASE_DIR / 'frenetica_local.db').as_posix()}"
    if db_url.startswith("sqlite"):
        return create_engine(db_url)
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql://", 1)
    return create_engine(db_url, pool_pre_ping=True, pool_size=5, max_overflow=10, pool_recycle=1800)

engine = get_engine()
Session = sessionmaker(bind=engine)

@st.cache_resource
def init_db():
    """Cria as tabelas que faltam, uma vez por processo. Não altera as existentes."""
    Base.metadata.create_all(engine)

def get_session():
    return Session()
