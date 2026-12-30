# -*- coding: utf-8 -*-
"""Aba de gestão de usuários, exclusiva do administrador."""
import logging
from datetime import datetime

import pandas as pd
import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from core import usuarios_service as servico
from core.database import get_session
from core.permissoes import PERFIS, PERFIS_COMPARTILHADOS
from core.utils import format_telefone

registro = logging.getLogger(__name__)


def _nome_perfil(role):
    perfil = PERFIS.get(role)
    return f"{perfil['icone']} {perfil['nome']}" if perfil else role


def _executar(operacao, *args, **kwargs):
    """Chama o serviço como o usuário logado. Retorna (deu_certo, resultado)."""
    try:
        with get_session() as sessao:
            return True, operacao(sessao, st.session_state.get("user_id"), *args, **kwargs)
    except servico.ErroUsuario as erro:
        st.error(str(erro))
    except SQLAlchemyError:
        registro.exception("Falha no banco ao gerenciar usuários")
        st.error("Não foi possível falar com o banco de dados. Tente novamente em instantes.")
    return False, None


def _concluir(mensagem):
    """Guarda o aviso, renova os formulários e recarrega a página."""
    st.session_state.usuarios_aviso = mensagem
    st.session_state.usuarios_versao = st.session_state.get("usuarios_versao", 0) + 1
    st.rerun()


def _render_lista(contas):
    agora = datetime.now()

    def situacao(conta):
        if not conta["ativo"]:
            return "⛔ Inativo"
        if conta["bloqueado_ate"] and conta["bloqueado_ate"] > agora:
            return f"🔒 Bloqueado até {conta['bloqueado_ate']:%H:%M}"
        return "🔑 Troca de senha pendente" if conta["deve_trocar_senha"] else "✅ Ativo"

    st.dataframe(
        pd.DataFrame([{
            "Nome": c["nome"],
            "Usuário": c["usuario"],
            "Perfil": _nome_perfil(c["role"]),
            "Situação": situacao(c),
            "WhatsApp": format_telefone(c["telefone"]),
            "Último acesso": f"{c['ultimo_login']:%d/%m/%Y %H:%M}" if c["ultimo_login"] else "Nunca",
        } for c in contas]),
        width="stretch",
        hide_index=True,
    )


def _render_criacao(versao):
    # O perfil fica fora do formulário para ajustar o padrão da caixa de troca.
    role = st.selectbox(
        "Perfil", list(PERFIS), index=list(PERFIS).index("vendedor"),
        format_func=_nome_perfil, key=f"novo_role_{versao}",
    )
    with st.form(f"form_novo_usuario_{versao}"):
        nome = st.text_input("Nome", key=f"novo_nome_{versao}")
        usuario = st.text_input(
            "Usuário", key=f"novo_usuario_{versao}",
            help="De 3 a 30 letras sem acento, números, ponto, hífen ou _.",
        )
        telefone = st.text_input(
            "WhatsApp (avisos de venda)", key=f"novo_telefone_{versao}",
            placeholder="Opcional: (XX) XXXXX-XXXX",
        )
        senha = st.text_input("Senha inicial", type="password", key=f"novo_senha_{versao}")
        confirmacao = st.text_input(
            "Confirme a senha", type="password", key=f"novo_confirma_{versao}"
        )
        exigir = st.checkbox(
            "Exigir troca no primeiro acesso", value=role not in PERFIS_COMPARTILHADOS,
            key=f"novo_exigir_{role}_{versao}",
        )
        enviar = st.form_submit_button("Criar usuário", type="primary")

    if not enviar:
        return
    if senha != confirmacao:
        st.error("A confirmação não é igual à senha.")
        return
    ok, _ = _executar(
        servico.criar_usuario, usuario, nome, role, senha,
        deve_trocar_senha=exigir, telefone=telefone,
    )
    if ok:
        _concluir(f"Usuário '{servico.normalizar_usuario(usuario)}' criado.")


def _render_edicao(conta, propria, versao):
    sufixo = f"{conta['id']}_{versao}"
    if propria:
        st.caption("Esta é a sua conta: o perfil e a situação só podem ser alterados "
                   "por outro administrador.")
    with st.form(f"form_editar_{sufixo}"):
        nome = st.text_input("Nome", value=conta["nome"], key=f"editar_nome_{sufixo}")
        telefone = st.text_input(
            "WhatsApp (avisos de venda)", value=conta["telefone"] or "",
            key=f"editar_telefone_{sufixo}", placeholder="Opcional: (XX) XXXXX-XXXX",
        )
        perfis = list(PERFIS)
        role = st.selectbox(
            "Perfil", perfis, format_func=_nome_perfil, disabled=propria,
            index=perfis.index(conta["role"]) if conta["role"] in perfis else None,
            key=f"editar_role_{sufixo}",
        )
        ativo = st.checkbox(
            "Conta ativa", value=conta["ativo"], disabled=propria, key=f"editar_ativo_{sufixo}"
        )
        enviar = st.form_submit_button("Salvar alterações", type="primary")

    if enviar:
        # Só o que mudou na tela: não desfaz o que outro administrador alterou.
        mudancas = {
            campo: valor
            for campo, valor, original in (
                ("nome", nome, conta["nome"]),
                ("telefone", telefone, conta["telefone"] or ""),
                ("role", role, conta["role"]),
                ("ativo", ativo, conta["ativo"]),
            )
            if valor != original
        }
        ok, _ = _executar(servico.atualizar, conta["id"], **mudancas)
        if ok:
            _concluir(f"Usuário '{conta['usuario']}' atualizado.")


def _render_redefinicao(conta, versao):
    sufixo = f"{conta['id']}_{versao}"
    with st.form(f"form_redefinir_{sufixo}"):
        st.caption("Desbloqueia a conta e encerra as sessões abertas dela.")
        senha = st.text_input("Nova senha", type="password", key=f"redefinir_senha_{sufixo}")
        confirmacao = st.text_input(
            "Confirme a nova senha", type="password", key=f"redefinir_confirma_{sufixo}"
        )
        exigir = st.checkbox(
            "Exigir troca no próximo acesso", value=conta["role"] not in PERFIS_COMPARTILHADOS,
            key=f"redefinir_exigir_{sufixo}",
        )
        enviar = st.form_submit_button("Redefinir senha", type="primary")

    if not enviar:
        return
    if senha != confirmacao:
        st.error("A confirmação não é igual à nova senha.")
        return
    ok, _ = _executar(servico.redefinir_senha, conta["id"], senha, deve_trocar_senha=exigir)
    if ok:
        _concluir(f"Senha de '{conta['usuario']}' redefinida.")


def _render_exclusao(conta, versao):
    sufixo = f"{conta['id']}_{versao}"
    with st.form(f"form_excluir_{sufixo}"):
        st.warning("A exclusão é definitiva. Para suspender o acesso, prefira desativar a conta.")
        digitado = st.text_input(
            f"Digite {conta['usuario']} para confirmar", key=f"excluir_confirma_{sufixo}"
        )
        enviar = st.form_submit_button("Excluir usuário")

    if not enviar:
        return
    if servico.normalizar_usuario(digitado) != conta["usuario"]:
        st.error("O nome digitado não confere. Nada foi excluído.")
        return
    ok, _ = _executar(servico.excluir, conta["id"])
    if ok:
        _concluir(f"Usuário '{conta['usuario']}' excluído.")


def render_usuarios():
    if st.session_state.get("role") != "admin":
        st.error("Acesso restrito aos administradores.")
        return

    st.header("Gestão de Usuários")
    aviso = st.session_state.pop("usuarios_aviso", None)
    if aviso:
        st.success(aviso)

    ok, contas = _executar(servico.listar)
    if not ok:
        return
    versao = st.session_state.get("usuarios_versao", 0)
    _render_lista(contas)

    with st.expander("➕ CADASTRAR NOVO USUÁRIO"):
        _render_criacao(versao)

    st.subheader("Gerenciar conta")
    por_id = {c["id"]: c for c in contas}
    escolhido = st.selectbox(
        "Usuário", list(por_id), key="usuarios_escolhido",
        format_func=lambda i: f"{por_id[i]['nome']} ({por_id[i]['usuario']})" if i in por_id else "",
    )
    if escolhido is None:
        return
    conta = por_id[escolhido]
    propria = conta["id"] == st.session_state.user_id
    _render_edicao(conta, propria, versao)
    if propria:
        st.info("Para mudar a sua senha, use **Trocar minha senha** na barra lateral.")
        return
    with st.expander("🔑 Redefinir senha"):
        _render_redefinicao(conta, versao)
    with st.expander("🗑️ Excluir usuário"):
        _render_exclusao(conta, versao)
