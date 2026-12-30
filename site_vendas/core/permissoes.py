# -*- coding: utf-8 -*-
"""Fonte única dos perfis de acesso e das abas que cada um enxerga."""
from core.strings_config import NOMES_ABAS as n

PERFIS = {
    "admin": {"nome": "Administrador", "icone": "⚡"},
    "financeiro": {"nome": "Financeiro", "icone": "💰"},
    "vendedor": {"nome": "Vendedor", "icone": "👕"},
    "parceiro": {"nome": "Parceiro", "icone": "🤝"},
    "cliente": {"nome": "Cliente", "icone": "🎟️"},
}

# Contas normalmente compartilhadas por várias pessoas: não faz sentido
# obrigar a troca de senha no primeiro acesso.
PERFIS_COMPARTILHADOS = {"cliente", "parceiro"}

# Chaves de NOMES_ABAS visíveis para cada perfil, na ordem de exibição.
ABAS_POR_PERFIL = {
    "admin": ["dashboard", "estoque", "vendas", "associados", "compras", "mensagens", "usuarios"],
    "financeiro": ["dashboard", "vendas", "associados", "mensagens"],
    "vendedor": ["estoque", "vendas", "mensagens"],
    "parceiro": ["parceiros"],
    "cliente": ["loja", "parceiros"],
}


def abas_do_perfil(role):
    """Lista de (chave, título). Perfil desconhecido não enxerga nada."""
    return [(chave, n[chave]) for chave in ABAS_POR_PERFIL.get(role, [])]
