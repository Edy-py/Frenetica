# -*- coding: utf-8 -*-

# """
# Sistema de Gestão e Vendas - Frenética (A.A.A.T.J.B.)
# Desenvolvido por: Edílson Alves da Silva (Edy-py)
# Contato: edilsonalvesprofissional@gmail.com
# © 2026 - Todos os direitos reservados.
# """

import datetime
import html
import logging
import mimetypes
import re
from pathlib import Path

import pandas as pd
import streamlit as st
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import strings_config as s
from core.config import IMAGENS_DIR
from core.data_manager import clear_cache
from core.database import get_session, Associados, Parceiros
from core.utils import clean_text, get_base64_image, format_telefone, validar_cpf, validar_telefone, salvar_imagem

logger = logging.getLogger(__name__)

so = s.SOCIOS

DIAS_VALIDADE_SOCIO = 30
TIPOS_LOGO = ["png", "jpg", "jpeg"]
PERFIS_PERMITIDOS = ("admin", "financeiro", "parceiro", "cliente")
MSG_PARCEIRO_EXISTE = "❌ Já existe um parceiro com esse nome."
CHAVE_AVISO = "associados_aviso"

# --- REGRAS E CONSULTAS ---

def atualizar_expiracao_socios(session):
    """Desativa os sócios cuja ativação completou 30 dias.

    Sócios ativos sem data de ativação (cadastros antigos) não expiram.
    """
    prazo_limite = datetime.datetime.now() - datetime.timedelta(days=DIAS_VALIDADE_SOCIO)
    try:
        socios_expirados = session.query(Associados).filter(
            Associados.status == "Ativo",
            Associados.data_ativacao <= prazo_limite
        ).all()
        if not socios_expirados:
            return
        for socio in socios_expirados:
            socio.status = "Inativo"
            socio.data_ativacao = None
        session.commit()
    except SQLAlchemyError:
        # A página continua abrindo; a próxima visita tenta de novo.
        session.rollback()
        logger.exception("Falha ao atualizar a expiração dos sócios")
    else:
        clear_cache()

def buscar_socios(session, cpf="", nome=""):
    """Sócios que batem com o CPF (tem prioridade) ou com parte do nome."""
    if cpf.strip():
        _, cpf_limpo = validar_cpf(cpf)
        return session.query(Associados).filter_by(codigo_unico=cpf_limpo).all() if cpf_limpo else []
    nome = nome.strip()
    if not nome:
        return []
    # Os nomes são gravados sem acento; cadastros antigos podem não ter sido.
    return session.query(Associados).filter(or_(
        Associados.nome.icontains(nome, autoescape=True),
        Associados.nome.icontains(clean_text(nome), autoescape=True),
    )).order_by(Associados.nome, Associados.id).all()

# --- APOIO À INTERFACE ---

def _autorizado(*perfis):
    """Confere o perfil no momento da ação, e não só ao desenhar o botão."""
    if st.session_state.get("role") in perfis:
        return True
    st.error("Acesso restrito.")
    return False

def _texto_puro(texto):
    """Neutraliza Markdown em textos do banco exibidos por st.info, st.success etc."""
    return re.sub(r"([\\`*_{}\[\]()<>#!|~$:])", r"\\\1", str(texto or ""))

def _salvar(session, msg_sucesso, msg_duplicado, msg_erro):
    """Confirma a transação. Em caso de sucesso, recarrega a página com o aviso."""
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        st.error(msg_duplicado)
        return
    except SQLAlchemyError:
        session.rollback()
        logger.exception("Falha ao gravar na aba de associados")
        st.error(msg_erro)
        return
    clear_cache()
    st.session_state[CHAVE_AVISO] = msg_sucesso  # st.rerun apagaria um st.success
    st.rerun()

def html_card_parceiro(nome, vantagem, logo_url=None):
    """HTML do card de benefício, com os textos do banco escapados."""
    b64 = None
    if logo_url:
        arquivo = Path(logo_url.replace("\\", "/")).name
        b64 = get_base64_image(str(IMAGENS_DIR / "parceiros" / arquivo))
    if b64:
        mime = mimetypes.guess_type(arquivo)[0] or "image/png"
        img_tag = f'<img src="data:{html.escape(mime)};base64,{b64}" class="card-img">'
    else:
        img_tag = '<div class="card-icon" style="height:100px;width:100px;background:#eee;border-radius:50%;margin-bottom:15px;"></div>'
    # Uma linha em branco encerraria o bloco HTML no Markdown, daí o <br>.
    nome_html = "<br>".join(html.escape(nome or "").splitlines())
    vantagem_html = "<br>".join(html.escape(vantagem or "").splitlines())
    return (f'<div class="card-parceiro">{img_tag}<h3 class="card-title">{nome_html}</h3>'
            f'<p class="card-text">{vantagem_html}</p></div>')

# --- SEÇÕES DA PÁGINA ---

@st.fragment
def render_verificacao_cpf():
    """Consulta do parceiro: mostra apenas o nome e a situação do sócio."""
    st.subheader("Verificar CPF")
    cod_verificar = st.text_input("Digite o CPF", key="input_verificar_parceiro")
    if not st.button("Verificar Status", width="stretch", type="primary"):
        return
    if not _autorizado("admin", "parceiro"):
        return

    cpf_valido, cpf_limpo = validar_cpf(cod_verificar)
    # O fragmento roda sozinho depois que a sessão da página já foi fechada.
    with get_session() as session:
        socio = session.query(Associados).filter_by(codigo_unico=cpf_limpo).first() if cpf_limpo else None
        if socio and socio.status == "Ativo":
            st.success(f"✅ **{_texto_puro(socio.nome)}** é Associado ATIVO!")
        elif socio:
            st.warning(f"⚠️ **{_texto_puro(socio.nome)}** está INATIVO.")
        elif not cpf_valido:
            st.error(s.MSG_ERRO_CPF)
        else:
            st.error(s.MSG_ERRO_SOCIO_NAO_ENCONTRADO)

def _render_cadastro_socio(session):
    with st.expander(so["EXPANDER_CADASTRO"], expanded=False):
        with st.form("form_cad_socio", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            nome_s = c1.text_input(so["LABEL_NOME"])
            tel_s = c2.text_input(so["LABEL_TEL"], placeholder=s.PLACEHOLDER_TELEFONE)
            cpf_input = c3.text_input(so["LABEL_CPF"], placeholder=s.PLACEHOLDER_CPF)
            enviado = st.form_submit_button(so["BOTAO_SALVAR"], width="stretch", type="primary")

        if not enviado or not _autorizado("admin"):
            return
        nome_limpo = clean_text(nome_s)
        sucesso_cpf, cpf_limpo = validar_cpf(cpf_input)
        sucesso_tel, tel_limpo = validar_telefone(tel_s)
        if not nome_limpo:
            st.error(s.MSG_ERRO_CAMPOS)
        elif not sucesso_cpf:
            st.error(s.MSG_ERRO_CPF)
        elif not sucesso_tel:
            st.error(s.MSG_ERRO_TELEFONE)
        else:
            session.add(Associados(
                nome=nome_limpo, telefone=tel_limpo,
                codigo_unico=cpf_limpo, status="Ativo",
                data_ativacao=datetime.datetime.now()
            ))
            _salvar(session, so["MSG_SUCESSO"], so["MSG_EXISTE"], "Erro ao salvar o sócio.")

def _gravar_parceiro(session, parceiro, nome, vantagem, logo, msg_sucesso, msg_erro):
    """Valida e grava um parceiro novo ou existente."""
    nome, vantagem = nome.upper().strip(), vantagem.strip()
    if not nome or not vantagem:
        st.error(s.MSG_ERRO_CAMPOS)
        return
    try:
        nome_logo = salvar_imagem(logo, "parceiros")
    except ValueError as erro:
        st.error(str(erro))
        return
    except OSError:
        logger.exception("Falha ao gravar a logo do parceiro")
        st.error("Não foi possível salvar a imagem.")
        return
    parceiro.nome = nome
    parceiro.vantagem = vantagem
    if nome_logo:
        parceiro.logo_url = nome_logo
    session.add(parceiro)
    _salvar(session, msg_sucesso, MSG_PARCEIRO_EXISTE, msg_erro)

def _render_gestao_parceiros(session):
    with st.expander("➕ Cadastrar Novos Parceiros", expanded=False):
        with st.form("form_cad_parceiro", clear_on_submit=True):
            nome_p = st.text_input("Nome da empresa")
            vantagem_p = st.text_area("Vantagens oferecidas")
            logo_arq = st.file_uploader("Logo da empresa", type=TIPOS_LOGO)
            enviado = st.form_submit_button("Publicar Parceria", type="primary", width="stretch")
        if enviado and _autorizado("admin"):
            _gravar_parceiro(session, Parceiros(), nome_p, vantagem_p, logo_arq,
                             s.MSG_SUCESSO_PARCERIA, "Erro ao salvar parceiro.")

    st.divider()
    st.subheader("⚙️ Gerenciar Parceiros Existentes")
    parceiros = session.query(Parceiros).order_by(Parceiros.id).all()
    if not parceiros:
        st.info("Nenhum parceiro cadastrado para gerenciar.")

    for p in parceiros:
        with st.expander(f"🏢 {_texto_puro(p.nome)}"):
            with st.form(key=f"form_edit_parceiro_{p.id}"):
                edit_nome = st.text_input("Nome da Empresa", value=p.nome)
                edit_vantagem = st.text_area("Vantagens", value=p.vantagem)
                edit_logo = st.file_uploader("Trocar Logo (opcional)", type=TIPOS_LOGO)
                col_b1, col_b2 = st.columns(2)
                salvar = col_b1.form_submit_button("💾 Salvar Alterações", width="stretch")
                excluir = col_b2.form_submit_button("🗑️ Excluir Parceiro", width="stretch")

            if salvar and _autorizado("admin"):
                _gravar_parceiro(session, p, edit_nome or "", edit_vantagem or "", edit_logo,
                                 "Alterações salvas!", "Erro ao atualizar parceiro.")
            elif excluir and _autorizado("admin"):
                session.delete(p)
                _salvar(session, "Parceiro removido!", "Erro ao remover parceiro.", "Erro ao remover parceiro.")

def _render_status_socio(session):
    with st.expander(so["EXPANDER_STATUS"], expanded=False):
        col1, col2 = st.columns(2)
        c_busca = col1.text_input(so["BUSCA_CPF"], key="busca_status_cpf")
        n_busca = col2.text_input(so["BUSCA_NOME"], key="busca_status_nome")
        if not c_busca.strip() and not n_busca.strip():
            return

        encontrados = {socio.id: socio for socio in buscar_socios(session, c_busca, n_busca)}
        if not encontrados:
            st.warning(so["MSG_NAO_ENCONTRADO"])
            return
        if len(encontrados) == 1:
            socio = next(iter(encontrados.values()))
        else:
            escolhido = st.selectbox(
                f"{len(encontrados)} sócios encontrados. Escolha qual alterar:",
                list(encontrados), index=None, placeholder="Selecione o sócio",
                format_func=lambda id_: f"{encontrados[id_].nome} — CPF {encontrados[id_].codigo_unico}",
                key="escolha_status_socio",
            )
            if escolhido is None:
                return
            socio = encontrados[escolhido]

        st.info(f"Sócio: **{_texto_puro(socio.nome)}** ({socio.status})")
        # Chave por sócio e status: a escolha feita para um não vaza para outro.
        novo_status = st.selectbox("Alterar Status:", ["Ativo", "Inativo"],
                                   index=(0 if socio.status == "Ativo" else 1),
                                   key=f"novo_status_{socio.id}_{socio.status}")
        if st.button("Confirmar Alteração", width="stretch", type="primary") and _autorizado("admin", "financeiro"):
            socio.status = novo_status
            socio.data_ativacao = datetime.datetime.now() if novo_status == "Ativo" else None
            _salvar(session, "Status Atualizado!", "Erro ao atualizar o status.", "Erro ao atualizar o status.")

def _render_lista_socios(session):
    st.subheader(so["LISTA_TITULO"])
    todos = session.query(Associados).order_by(Associados.nome, Associados.id).all()
    if not todos:
        st.info("Nenhum associado cadastrado.")
        return
    df_as = pd.DataFrame([{
        "Nome": socio.nome, "CPF": socio.codigo_unico,
        "Status": socio.status, "Telefone": format_telefone(socio.telefone)
    } for socio in todos])
    st.dataframe(df_as, width="stretch", hide_index=True)

def _render_beneficios(session):
    st.subheader(f"Benefícios {s.ATLETICA_NOME}")
    parceiros = session.query(Parceiros).order_by(Parceiros.id).all()
    if not parceiros:
        st.info("Em breve novas parcerias!")
        return
    cols = st.columns(3)
    for idx, p in enumerate(parceiros):
        with cols[idx % 3]:
            st.markdown(html_card_parceiro(p.nome, p.vantagem, p.logo_url), unsafe_allow_html=True)

def render_associados():
    if not _autorizado(*PERFIS_PERMITIDOS):
        return
    role = st.session_state.role

    st.header(f"Parceiros da {s.ATLETICA_NOME}")
    aviso = st.session_state.pop(CHAVE_AVISO, None)
    if aviso:
        st.success(aviso)

    with get_session() as session:
        atualizar_expiracao_socios(session)

        if role in ("admin", "parceiro"):
            render_verificacao_cpf()

        if role == "admin":
            tab1, tab2 = st.tabs([so["TAB_GERENCIAR_SOCIOS"], so["TAB_GERENCIAR_PARCEIROS"]])
            with tab1:
                _render_cadastro_socio(session)
            with tab2:
                _render_gestao_parceiros(session)

        if role in ("admin", "financeiro"):
            st.divider()
            _render_status_socio(session)
            _render_lista_socios(session)

        st.divider()
        _render_beneficios(session)
