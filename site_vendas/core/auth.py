# -*- coding: utf-8 -*-

# """
# Sistema de Gestão e Vendas - Frenética (A.A.A.T.J.B.)
# Desenvolvido por: Edílson Alves da Silva (Edy-py)
# Contato: edilsonalvesprofissional@gmail.com
# © 2026 - Todos os direitos reservados.
# """
"""Login, sessão e troca da própria senha. As regras ficam em usuarios_service."""

import hashlib
from html import escape

import streamlit as st

from core import strings_config as s
from core import usuarios_service as servico
from core.database import Usuarios, get_session
from core.estilos import aplicar_estilos_login
from core.permissoes import PERFIS, PERFIS_COMPARTILHADOS
from core.utils import get_base64_image


# --- SESSÃO ---

def _impressao_da_senha(conta):
    """Muda quando a senha muda; permite derrubar sessões após uma redefinição."""
    return hashlib.sha256(conta.senha_hash.encode("ascii")).hexdigest()


def _limpar_sessao():
    for chave in list(st.session_state.keys()):
        del st.session_state[chave]


def _gravar_sessao(conta):
    st.session_state.auth = True
    st.session_state.user_id = conta.id
    st.session_state.usuario = conta.usuario
    st.session_state.nome = conta.nome
    st.session_state.role = conta.role
    st.session_state.impressao_senha = _impressao_da_senha(conta)


def _conta_da_sessao():
    """Recarrega a conta do banco a cada execução.

    Conta excluída, desativada ou com a senha redefinida encerra a sessão;
    mudança de nome ou de perfil passa a valer na hora.
    """
    if not st.session_state.get("auth"):
        return None
    with get_session() as sessao:
        conta = sessao.get(Usuarios, st.session_state.get("user_id"))
    if (conta is None or not conta.ativo
            or _impressao_da_senha(conta) != st.session_state.get("impressao_senha")):
        _limpar_sessao()
        st.session_state.aviso_login = "Sua sessão foi encerrada. Entre novamente."
        return None
    _gravar_sessao(conta)
    return conta


# --- TELAS ---

def login():
    """Mostra a tela de acesso necessária. Retorna True se o portal pode abrir."""
    aplicar_estilos_login()
    conta = _conta_da_sessao()

    if conta is not None and not conta.deve_trocar_senha:
        return True

    if conta is None:
        st.session_state.auth = False
        st.session_state.role = None

    _, coluna, _ = st.columns([1, 1.5, 1])
    with coluna:
        if conta is None:
            _tela_login()
        else:
            _tela_troca_obrigatoria()
    return False


def _tela_login():
    logo = get_base64_image(s.LOGO_ARQUIVO)
    imagem = f'<img src="data:image/png;base64,{logo}" width="120">' if logo else ""
    st.markdown(
        f'<div class="login-header">{imagem}<h2>{s.TEXTO_BANNER}</h2></div>',
        unsafe_allow_html=True,
    )
    st.caption("Sistema de Gestão de Vendas e Associados")

    with get_session() as sessao:
        pendencia = servico.garantir_admin_inicial(sessao)
    if pendencia:
        _instrucoes_primeiro_acesso(pendencia)

    aviso = st.session_state.pop("aviso_login", None)
    if aviso:
        st.info(aviso)

    with st.form("login_form", clear_on_submit=False):
        usuario = st.text_input("Usuário", key="login_usuario")
        senha = st.text_input("Senha", type="password", key="login_senha")
        enviar = st.form_submit_button("Entrar no Sistema", width="stretch", type="primary")

    if enviar:
        try:
            with get_session() as sessao:
                conta = servico.autenticar(sessao, usuario, senha)
                _gravar_sessao(conta)
        except servico.ErroUsuario as erro:
            st.error(str(erro))
        else:
            st.rerun()


def _instrucoes_primeiro_acesso(pendencia):
    st.warning(f"**Configuração pendente.** {pendencia}")
    st.markdown(
        "O responsável pelo sistema deve preencher, em `.streamlit/secrets.toml` "
        "ou no painel **Secrets** do Streamlit Cloud, o texto gerado por `trocar-senhas.ps1`:"
    )
    st.code('[admin_inicial]\nusuario = "..."\nsenha_hash = "..."', language="toml")
    st.caption(
        "Também vale `senha` no lugar de `senha_hash`; nesse caso, a troca é exigida "
        "no primeiro acesso."
    )


def _tela_troca_obrigatoria():
    st.subheader("🔑 Defina uma nova senha")
    st.info("Por segurança, troque a senha provisória antes de continuar.")
    _formulario_troca("obrigatoria")
    st.button("🚪 Sair", width="stretch", on_click=_limpar_sessao, key="sair_troca")


def _formulario_troca(origem):
    """Formulário de troca da própria senha; `origem` diferencia as chaves."""
    with st.form(f"form_troca_{origem}", clear_on_submit=True):
        atual = st.text_input("Senha atual", type="password", key=f"troca_atual_{origem}")
        nova = st.text_input("Nova senha", type="password", key=f"troca_nova_{origem}")
        confirmacao = st.text_input(
            "Confirme a nova senha", type="password", key=f"troca_confirma_{origem}"
        )
        enviar = st.form_submit_button("Salvar nova senha", width="stretch", type="primary")

    if not enviar:
        return
    if nova != confirmacao:
        st.error("A confirmação não é igual à nova senha.")
        return
    try:
        with get_session() as sessao:
            conta = servico.trocar_propria_senha(
                sessao, st.session_state.user_id, atual, nova
            )
            _gravar_sessao(conta)
    except servico.ErroUsuario as erro:
        st.error(str(erro))
    else:
        st.session_state.aviso_senha = True
        st.rerun()


def logout():
    """Barra lateral: quem está logado, troca de senha e saída."""
    perfil = PERFIS[st.session_state.role]
    if st.session_state.pop("aviso_senha", False):
        st.toast("Senha alterada com sucesso.", icon="✅")

    st.sidebar.markdown(
        f'<div class="role-badge">{perfil["icone"]} &nbsp; {escape(st.session_state.nome)}'
        f' — {perfil["nome"]}</div>',
        unsafe_allow_html=True,
    )
    if st.session_state.role not in PERFIS_COMPARTILHADOS:
        with st.sidebar.expander("🔑 Trocar minha senha"):
            _formulario_troca("propria")
    st.sidebar.button("🚪 Encerrar Sessão", width="stretch", on_click=_limpar_sessao)
