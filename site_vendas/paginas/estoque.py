# -*- coding: utf-8 -*-

# """
# Sistema de Gestão e Vendas - Frenética (A.A.A.T.J.B.)
# Desenvolvido por: Edílson Alves da Silva (Edy-py)
# Contato: edilsonalvesprofissional@gmail.com
# © 2026 - Todos os direitos reservados.
# """

import logging

import pandas as pd
import streamlit as st

from core import estoque_service as servico
from core import strings_config as s
from core.data_manager import clear_cache
from core.database import get_session
from core.estoque_service import ErroEstoque
from core.strings_config import ESTOQUE as es
from core.utils import format_currency, salvar_imagem
from paginas.componentes import MSG_ERRO_INESPERADO, avisar, mostrar_aviso

logger = logging.getLogger(__name__)

TIPOS_IMAGEM = ['png', 'jpg', 'jpeg']
OPERACAO_EXCLUIR = "Excluir Item"


def _executar(operacao, mensagem, foto=None):
    """Roda `operacao(session, foto_url)`, avisa o resultado e recarrega.

    `mensagem` recebe o retorno da operação e devolve o texto de sucesso.
    """
    try:
        foto_url = salvar_imagem(foto, "produtos") if foto else None
    except ValueError as erro:  # mensagem já pronta para o usuário
        st.error(str(erro))
        return
    except OSError:
        logger.exception("Falha ao salvar a imagem")
        st.error("Não foi possível salvar a imagem. Tente novamente ou cadastre sem foto.")
        return

    try:
        with get_session() as session:
            resultado = operacao(session, foto_url)
    except ErroEstoque as erro:
        st.error(str(erro))
    except Exception:
        logger.exception("Falha ao gravar no estoque")
        st.error(MSG_ERRO_INESPERADO)
    else:
        clear_cache()
        avisar("estoque", mensagem(resultado))
        st.rerun()


def _render_cadastro():
    with st.expander(es["CAD_PROD_EXPANDER"], expanded=False):
        with st.form("form_cadastro_prod", clear_on_submit=True):
            nome = st.text_input(es["LABEL_NOME"], placeholder=s.PLACEHOLDER_PRODUTO)
            c1, c2, c3 = st.columns(3)
            qtd = c1.number_input(es["LABEL_QTD"], min_value=0, step=1)
            p_custo = c2.number_input(es["LABEL_CUSTO"], min_value=0.0, format="%.2f")
            p_venda = c3.number_input(es["LABEL_VENDA"], min_value=0.0, format="%.2f")
            p_opcao = st.selectbox(es["LABEL_PERGUNTA_PERS"], es["OPCOES_SIM_NAO"])
            foto = st.file_uploader(es["LABEL_FOTO"], type=TIPOS_IMAGEM)

            if st.form_submit_button(es["BOTAO_SALVAR"], width="stretch"):
                _executar(
                    lambda session, foto_url: servico.criar_produto(
                        session, nome, int(qtd), p_custo, p_venda, p_opcao == "Sim", foto_url),
                    lambda salvo: es["MSG_SUCESSO"].format(nome=salvo), foto)


def _render_edicao(catalogo):
    st.subheader("Editar Produto ou Kit")
    id_editar = st.number_input(es["LABEL_ID_EDITAR"], min_value=0, step=1)
    if id_editar <= 0:
        return
    item = catalogo.produtos.get(id_editar)
    if item is None:
        st.warning("ID não encontrado")
        return

    st.info(es["INFO_EDITANDO"].format(nome=item.nome_produto))
    with st.form(key=f"form_edit_{id_editar}"):
        nome = st.text_input(es["LABEL_NOVO_NOME"], value=item.nome_produto or "")
        ce1, ce2, ce3 = st.columns(3)
        # Nos kits com composição conhecida, a quantidade vem das peças.
        automatica = bool(catalogo.componentes.get(item.id))
        qtd_atual = catalogo.disponivel(item.id)
        qtd = ce1.number_input(es["LABEL_NOVA_QTD"], min_value=0, step=1, value=qtd_atual, disabled=automatica)
        p_custo = ce2.number_input(es["LABEL_NOVO_CUSTO"], min_value=0.0, format="%.2f",
                                   value=max(0.0, float(item.preco_custo or 0)))
        p_venda = ce3.number_input(es["LABEL_NOVO_VENDA"], min_value=0.0, format="%.2f",
                                   value=max(0.0, float(item.preco_venda_un or 0)))
        foto = st.file_uploader(es["LABEL_TROCAR_FOTO"], type=TIPOS_IMAGEM)

        if st.form_submit_button(es["BOTAO_CONFIRMAR"], width="stretch"):
            # Só grava a quantidade se foi alterada, para não desfazer uma
            # venda registrada enquanto o formulário estava aberto.
            nova_qtd = int(qtd) if not automatica and qtd != qtd_atual else None
            _executar(
                lambda session, foto_url: servico.atualizar_produto(
                    session, int(id_editar), nome, p_custo, p_venda, nova_qtd, foto_url),
                lambda _: es["MSG_EDIT_SUCESSO"], foto)


def _render_kits(catalogo):
    st.subheader(es["CAD_KIT_EXPANDER"])
    st.caption("Para alterar um kit, salve de novo com o mesmo nome: produtos e preço serão substituídos.")
    # Kits não podem fazer parte de outros kits.
    opcoes = {p.id: p.nome_produto for p in catalogo.produtos.values()
              if p.nome_produto and not servico.eh_kit(p.nome_produto)}

    # A seleção fica fora do formulário para mostrar a quantidade de cada
    # peça; a rodada muda a chave e limpa os campos depois de salvar.
    rodada = st.session_state.get("kit_rodada", 0)
    selecionados = st.multiselect("Selecione os produtos que compõem este Kit", options=list(opcoes),
                                  format_func=opcoes.get, key=f"kit_produtos_{rodada}")
    with st.form(f"form_cad_kit_{rodada}"):
        nome = st.text_input(es["LABEL_NOME_KIT"], placeholder=es["PLACEHOLDER_KIT"])
        pecas = {
            pid: int(st.number_input(f"Unidades de {opcoes[pid]} por kit", min_value=1, value=1, step=1,
                                     key=f"kit_qtd_{rodada}_{pid}"))
            for pid in selecionados
        }
        valor = st.number_input(es["LABEL_VALOR_KIT"], min_value=0.0, format="%.2f")
        foto = st.file_uploader("Imagem do Kit", type=TIPOS_IMAGEM)

        if st.form_submit_button(es["BOTAO_SALVAR_KIT"], width="stretch"):
            def salvar(session, foto_url):
                resultado = servico.salvar_kit(session, nome, pecas, valor, foto_url)
                st.session_state.kit_rodada = rodada + 1
                return resultado

            _executar(salvar, lambda r: es["MSG_KIT_SUCESSO"].format(nome=r[0]) if r[1]
                      else f"✅ {r[0]} atualizado com sucesso!", foto)


def _render_exclusao(catalogo):
    st.subheader("🗑️ Remover Produto ou Kit")
    id_del = st.number_input("Digite o ID do item para excluir", min_value=0, step=1)
    if id_del <= 0:
        return
    item = catalogo.produtos.get(id_del)
    if item is None:
        st.warning("ID não encontrado.")
        return
    st.warning(f"Atenção: Você está prestes a excluir permanentemente: **{item.nome_produto}**")
    if st.button("Confirmar Exclusão", type="primary", width="stretch"):
        _executar(lambda session, _: servico.excluir_produto(session, int(id_del)),
                  lambda nome: f"{nome} removido com sucesso!")


def _render_tabela(catalogo):
    st.subheader(es["SUB_ESTOQUE_DISPONIVEL"])
    if not catalogo.produtos:
        st.info(s.MSG_ESTOQUE_VAZIO)
        return
    st.dataframe(pd.DataFrame([{
        es["COLUNAS"][0]: p.id,
        es["COLUNAS"][1]: p.nome_produto,
        es["COLUNAS"][2]: catalogo.disponivel(p.id),
        es["COLUNAS"][3]: format_currency(p.preco_venda_un),
        es["COLUNAS"][4]: "✅" if p.personalizavel else "❌"
    } for p in sorted(catalogo.produtos.values(), key=lambda p: p.id, reverse=True)]),
        width="stretch", hide_index=True)


def render_estoque(readonly=True):
    # A aba pode ser aberta em modo leitura por outros perfis; só o admin edita.
    readonly = readonly or st.session_state.get("role") != "admin"
    st.header(es["TITULO"])
    mostrar_aviso("estoque")

    with get_session() as session:
        catalogo = servico.carregar_catalogo(session)
        if not readonly:
            cadastrar, editar, kits = es["OPERACAO_OPCOES"]
            operacao = st.radio(es["OPERACAO_LABEL"], [cadastrar, editar, kits, OPERACAO_EXCLUIR], horizontal=True)
            st.divider()
            if operacao == cadastrar:
                _render_cadastro()
            elif operacao == editar:
                _render_edicao(catalogo)
            elif operacao == kits:
                _render_kits(catalogo)
            else:
                _render_exclusao(catalogo)

        st.divider()
        _render_tabela(catalogo)
