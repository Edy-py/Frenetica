# -*- coding: utf-8 -*-

# """
# Sistema de Gestão e Vendas - Frenética (A.A.A.T.J.B.)
# Desenvolvido por: Edílson Alves da Silva (Edy-py)
# Contato: edilsonalvesprofissional@gmail.com
# © 2026 - Todos os direitos reservados.
# """

import html
import logging
from pathlib import Path

import streamlit as st
from sqlalchemy.exc import IntegrityError

from core import estoque_service as servico
from core import strings_config as s
from core.config import IMAGENS_DIR
from core.data_manager import clear_cache
from core.database import Associados, get_session
from core.estoque_service import ErroEstoque, ItemPedido, SocioInativo
from core.strings_config import LOJA as l
from core.strings_config import VENDAS as v
from core.utils import clean_text, format_currency, get_base64_image, validar_cpf, validar_telefone
from paginas.associados import atualizar_expiracao_socios
from paginas.componentes import (
    MSG_ERRO_INESPERADO, avisar, mostrar_aviso, novo_uid, render_itens_carrinho, render_pedido_sucesso,
)

logger = logging.getLogger(__name__)

AVISO_FILA = "📨 A confirmação do pedido entrou na fila de mensagens e será enviada para o seu WhatsApp."


def _itens_do_carrinho(carrinho, **dados_pedido):
    """Uma unidade por linha, como a vitrine adiciona."""
    personalizacao = dados_pedido.pop("personalizacao", None)
    return [
        ItemPedido(produto_id=i["produto_id"], nome=i["nome"], quantidade=1,
                   personalizacao=personalizacao if i["personalizavel"] else None, **dados_pedido)
        for i in carrinho
    ]


def _adicionar_ao_carrinho(produto_id, nome, personalizavel):
    """Callback da vitrine: recebe só valores simples, nunca objetos do banco."""
    novo = {"uid": novo_uid(), "produto_id": produto_id, "nome": nome, "personalizavel": personalizavel}
    carrinho = st.session_state.setdefault("carrinho_cliente", [])
    try:
        with get_session() as session:
            servico.verificar_estoque(servico.carregar_catalogo(session),
                                      _itens_do_carrinho([*carrinho, novo]))
    except ErroEstoque as erro:
        st.toast(f"⚠️ {erro}")
        return
    carrinho.append(novo)
    st.toast(f"🛒 {nome} adicionado!")


def _render_estilo_vitrine():
    st.markdown(f"""
        <style>
            .card-produto {{
                background: white;
                border-radius: 22px;
                padding: 25px;
                box-shadow: 0 4px 15px rgba(0,0,0,0.05);
                transition: all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275);
                border: 1px solid rgba(0,0,0,0.05);
                display: flex;
                flex-direction: column;
                align-items: center;
                height: 450px;
                text-align: center;
                overflow: hidden;
                margin-bottom: 20px;
                position: relative;
            }}
            .card-produto:hover {{
                transform: translateY(-10px);
                box-shadow: 0 25px 50px rgba(0,0,0,0.12);
                border-color: {s.COR_AMARELO_MARCA};
                height: auto; 
                min-height: 450px;
                z-index: 10;
            }}
            .img-produto {{
                width: 100%;
                height: 200px;
                object-fit: contain;
                border-radius: 15px;
                margin-bottom: 15px;
                background: #f8fafc;
            }}
            .titulo-produto {{
                font-size: 1.3rem !important;
                color: #1e293b !important;
                font-weight: 800 !important;
                margin: 10px 0 !important;
                height: 50px;
                display: flex;
                align-items: center;
                justify-content: center;
            }}
            .preco-produto {{
                color: {s.COR_AZUL_MARCA};
                font-size: 1.6rem;
                font-weight: 800;
                margin: 5px 0;
            }}
            .desc-produto {{
                font-size: 0.95rem;
                color: #64748b;
                display: -webkit-box;
                -webkit-line-clamp: 2;
                -webkit-box-orient: vertical;
                overflow: hidden;
                transition: all 0.3s ease;
            }}
            .card-produto:hover .desc-produto {{
                -webkit-line-clamp: unset;
                display: block;
            }}
        </style>
    """, unsafe_allow_html=True)


def _render_card(produto, preco):
    b64 = None
    if produto.foto_url:
        # Só o nome do arquivo vale: nada fora da pasta de produtos é lido.
        b64 = get_base64_image(str(IMAGENS_DIR / "produtos" / Path(produto.foto_url).name))
    img_html = (
        f'<img src="data:image/png;base64,{b64}" class="img-produto">' if b64 else
        '<div class="img-produto" style="display:flex;align-items:center;justify-content:center;'
        'background:#f1f5f9;color:#94a3b8;">🖼️ Sem Foto</div>'
    )
    st.markdown(f"""
        <div class="card-produto">
            {img_html}
            <div class="titulo-produto">{html.escape(produto.nome_produto)}</div>
            <div class="preco-produto">{format_currency(float(preco))}</div>
            <p class="desc-produto">Produto oficial da {s.ATLETICA_NOME}. Estilo e qualidade garantidos para o associado frenético!</p>
        </div>
    """, unsafe_allow_html=True)


def _render_vitrine(catalogo, desconto_ativo):
    disponiveis = [p for p in catalogo.produtos.values()
                   if p.nome_produto and p.preco_venda_un is not None and catalogo.disponivel(p.id) > 0]
    if not disponiveis:
        st.info("Nenhum produto disponível no momento.")
        return
    cols = st.columns(3)
    for idx, p in enumerate(disponiveis):
        with cols[idx % 3]:
            _render_card(p, servico.preco_unitario(p, desconto_ativo))
            st.button("🛒 Adicionar", key=f"btn_{p.id}", width="stretch", on_click=_adicionar_ao_carrinho,
                      args=(p.id, p.nome_produto, bool(p.personalizavel)))


def _finalizar(carrinho, socio, nome, telefone, metodo, tamanho, personalizacao, total_visto):
    """Valida os dados e registra o pedido. Mostra o erro se algo impedir."""
    if not nome or not telefone:
        st.error("Por favor, preencha o seu nome e telefone.")
        return
    if not socio:
        tel_ok, telefone = validar_telefone(telefone)
        if not tel_ok:
            st.error(s.MSG_ERRO_TELEFONE)
            return
    itens = _itens_do_carrinho(carrinho, cliente=clean_text(nome), telefone=telefone,
                               tamanho=tamanho, personalizacao=personalizacao)
    try:
        with get_session() as session:
            atualizar_expiracao_socios(session)
            venda = servico.registrar_venda(session, itens, metodo, origem="Loja",
                                            cpf_socio=socio["cpf"] if socio else None,
                                            total_exibido=total_visto)
    except SocioInativo as erro:
        st.session_state.socio_logado = None
        avisar("loja", f"{erro} Confira o novo total antes de finalizar.", "warning")
        st.rerun()
    except ErroEstoque as erro:
        st.error(str(erro))
    except Exception:
        logger.exception("Falha ao registrar pedido da loja")
        st.error(MSG_ERRO_INESPERADO)
    else:
        clear_cache()
        st.session_state.ultimo_pedido = {"total": venda.total, "metodo": metodo,
                                          "cliente": venda.pedidos[0].cliente}
        st.session_state.carrinho_cliente = []
        st.rerun()


@st.fragment
def render_loja_dinamica():
    socio = st.session_state.get("socio_logado")
    _render_estilo_vitrine()
    mostrar_aviso("loja")

    carrinho = st.session_state.carrinho_cliente
    with get_session() as session:
        catalogo = servico.carregar_catalogo(session)
        _render_vitrine(catalogo, bool(socio))
        linhas, total = [], 0
        for item in carrinho:
            produto = catalogo.produtos.get(item["produto_id"])
            if produto is None:
                preco = "Indisponível"
            else:
                valor = servico.preco_unitario(produto, bool(socio))
                total += valor
                preco = format_currency(float(valor))
            linhas.append((item["uid"], [item["nome"], preco]))

    if not carrinho:
        return

    st.divider()
    st.subheader("🛒 Seu Carrinho")
    render_itens_carrinho("carrinho_cliente", ["Produto", "Preço"], linhas, [4, 2])
    st.markdown(f"### Total: :green[{format_currency(float(total))}]")
    total_visto = st.session_state.get("loja_total_visto")
    st.session_state.loja_total_visto = float(total)

    with st.form("form_finalizar_compra"):
        st.markdown("### 💳 Detalhes do Pedido")
        c1, c2 = st.columns(2)
        metodo = c1.selectbox(v["LABEL_PAGAMENTO"], v["OPCOES_PAGAMENTO"], key="compra_metodo_pag")
        tamanho = c2.selectbox(v["LABEL_TAMANHO"], v["OPCOES_TAMANHO"], key="compra_tamanho")

        if socio:
            nome, telefone = socio["nome"], socio["telefone"]
        else:
            nome = st.text_input(v["LABEL_NOME_CLIENTE"], placeholder="Nome para o pedido")
            telefone = st.text_input(v["LABEL_TEL_CLIENTE"], placeholder=s.PLACEHOLDER_TELEFONE)

        personalizacao = None
        if any(item["personalizavel"] for item in carrinho):
            personalizacao = st.text_input("Personalização", placeholder="Nome - Número")

        btn_col1, btn_col2 = st.columns(2)
        finalizar = btn_col1.form_submit_button("✅ Finalizar e Pagar", width="stretch", type="primary")
        limpar = btn_col2.form_submit_button("🗑️ Limpar Carrinho", width="stretch")

        if finalizar:
            _finalizar(carrinho, socio, nome, telefone, metodo, tamanho, personalizacao, total_visto)
        if limpar:
            st.session_state.carrinho_cliente = []
            st.rerun()


def _render_area_socio():
    st.header(l["HEADER_SOCIO"])
    socio_info = st.session_state.get("socio_logado")
    if socio_info:
        st.success(f"Logado: **{socio_info['nome']}**")
        if st.button("Sair / Trocar CPF"):
            st.session_state.socio_logado = None
            st.rerun()
        return
    with st.form("login_socio"):
        cod_promo = st.text_input(l["LABEL_BUSCA_SOCIO"])
        if st.form_submit_button("Validar CPF"):
            _, cpf = validar_cpf(cod_promo)
            with get_session() as session:
                socio = servico.buscar_socio_ativo(session, cpf)
                if socio:
                    st.session_state.socio_logado = {
                        "nome": socio.nome, "cpf": socio.codigo_unico, "telefone": socio.telefone}
            if socio:
                st.rerun()
            st.error("Sócio não encontrado ou inativo.")


def _render_adesao():
    with st.expander(l["BOTAO_ADESAO"]), st.form("form_adesao", clear_on_submit=True):
        nome = st.text_input("Nome Completo")
        telefone = st.text_input("Telefone")
        cpf = st.text_input("Seu CPF")
        if not st.form_submit_button("Solicitar Adesão"):
            return
        tel_ok, telefone = validar_telefone(telefone)
        cpf_ok, cpf = validar_cpf(cpf)
        nome = clean_text(nome)
        if not nome:
            st.error(s.MSG_ERRO_CAMPOS)
        elif not tel_ok:
            st.error(s.MSG_ERRO_TELEFONE)
        elif not cpf_ok:
            st.error(s.MSG_ERRO_CPF)
        else:
            try:
                with get_session() as session:
                    session.add(Associados(nome=nome, codigo_unico=cpf, telefone=telefone, status="Inativo"))
                    session.commit()
            except IntegrityError:
                st.error("CPF já cadastrado.")
            except Exception:
                logger.exception("Falha ao solicitar adesão")
                st.error(MSG_ERRO_INESPERADO)
            else:
                clear_cache()
                st.success("Solicitação enviada!")


def render_compras():
    # Desativa sócios vencidos antes de aplicar qualquer desconto.
    with get_session() as session:
        atualizar_expiracao_socios(session)

    st.session_state.setdefault("carrinho_cliente", [])
    st.markdown(f'<h2 style="text-align: center; color:{s.COR_AZUL_MARCA};">{l["TITULO"]}</h2>',
                unsafe_allow_html=True)

    with st.sidebar:
        _render_area_socio()
        st.divider()
        _render_adesao()

    if "ultimo_pedido" in st.session_state:
        render_pedido_sucesso("ultimo_pedido", "Pedido de {cliente} registrado com sucesso!",
                              "Nova Compra / Voltar à Vitrine", AVISO_FILA)
    else:
        render_loja_dinamica()
