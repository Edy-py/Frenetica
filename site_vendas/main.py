# -*- coding: utf-8 -*-

# """
# Sistema de Gestão e Vendas - Frenética (A.A.A.T.J.B.)
# Desenvolvido por: Edílson Alves da Silva (Edy-py)
# Contato: edilsonalvesprofissional@gmail.com
# © 2026 - Todos os direitos reservados.
# """

import streamlit as st

from core import strings_config as s
from core.auth import login, logout
from core.database import init_db
from core.estilos import aplicar_estilos
from core.permissoes import abas_do_perfil
from core.utils import get_base64_image
from paginas.associados import render_associados
from paginas.compras import render_compras
from paginas.dashboard import render_dashboard
from paginas.estoque import render_estoque
from paginas.mensagens import render_mensagens
from paginas.usuarios import render_usuarios
from paginas.vendas import render_vendas


def render_banner():
    logo = get_base64_image(s.BANNER_ARQUIVO)
    imagem = (
        f'<img src="data:image/png;base64,{logo}" width="140" '
        'style="filter: drop-shadow(0 8px 12px rgba(0,0,0,0.3));">'
        if logo else ""
    )
    st.markdown(
        f'<div class="banner-wrapper">{imagem}<h1>{s.TEXTO_BANNER}</h1></div>',
        unsafe_allow_html=True,
    )


def render_aba(chave, role):
    """Abre a página de uma aba. As chaves vêm de `core.permissoes`."""
    if chave == "dashboard":
        render_dashboard()
    elif chave == "estoque":
        render_estoque(readonly=(role != "admin"))
    elif chave == "vendas":
        render_vendas(can_edit_status=(role in ("admin", "financeiro")))
    elif chave in ("associados", "parceiros"):
        render_associados()
    elif chave in ("loja", "compras"):
        render_compras()
    elif chave == "mensagens":
        render_mensagens()
    elif chave == "usuarios":
        render_usuarios()


st.set_page_config(page_title=s.TITULO_PAGINA, page_icon=s.ICON_PAGINA, layout="wide")
init_db()
aplicar_estilos()

if login():
    with st.sidebar:
        st.markdown("### ⚡ Frenética System")
        st.divider()
    logout()
    render_banner()

    role = st.session_state.role
    abas = abas_do_perfil(role)
    for aba, (chave, _) in zip(st.tabs([titulo for _, titulo in abas]), abas):
        with aba:
            st.markdown("<div style='margin-top: 25px;'></div>", unsafe_allow_html=True)
            render_aba(chave, role)
