# -*- coding: utf-8 -*-
"""Peças de interface usadas por mais de uma página."""
import html
import uuid

import streamlit as st

from core import strings_config as s
from core.mensagens_service import link_whatsapp
from core.utils import format_currency

MSG_ERRO_INESPERADO = "Não foi possível concluir a operação. Tente novamente em instantes."


def avisar(chave, texto, tipo="success"):
    """Guarda um aviso para aparecer depois do próximo st.rerun()."""
    st.session_state[f"aviso_{chave}"] = (tipo, texto)


def mostrar_aviso(chave):
    aviso = st.session_state.pop(f"aviso_{chave}", None)
    if aviso:
        tipo, texto = aviso
        getattr(st, tipo)(texto)


def novo_uid():
    """Identifica a linha do carrinho, mesmo que outras sejam removidas."""
    return uuid.uuid4().hex


def _remover_do_carrinho(chave_carrinho, uid):
    st.session_state[chave_carrinho] = [
        i for i in st.session_state.get(chave_carrinho, []) if i["uid"] != uid
    ]


def render_itens_carrinho(chave_carrinho, colunas, linhas, larguras):
    """Lista o carrinho com um botão de remover por item.

    linhas: tuplas (uid, [textos na ordem das colunas]).
    """
    larguras = [*larguras, 1.2]
    for coluna, titulo in zip(st.columns(larguras), colunas):
        coluna.markdown(f"**{titulo}**")
    for uid, textos in linhas:
        celulas = st.columns(larguras, vertical_alignment="center")
        for celula, texto in zip(celulas, textos):
            celula.text(texto)
        celulas[-1].button(
            s.LOJA["BOTAO_REMOVER"], key=f"rem_{chave_carrinho}_{uid}", width="stretch",
            on_click=_remover_do_carrinho, args=(chave_carrinho, uid),
        )


def render_pedido_sucesso(chave, titulo, texto_botao, aviso_mensagem, mostrar_link_cliente=False):
    """Confirmação do pedido com as instruções de pagamento.

    st.session_state[chave] = {"total", "metodo", "cliente", "pedidos"}, em que
    pedidos lista {"cliente", "telefone", "texto"} (só usado no balcão).
    """
    pedido = st.session_state[chave]
    if not pedido.get("comemorado"):
        st.balloons()
        pedido["comemorado"] = True

    st.markdown(f"""
        <style>
            .pix-box {{
                background-color: #f0f2f6;
                padding: 20px;
                border-radius: 15px;
                border: 2px solid {s.COR_AMARELO_MARCA};
                text-align: center;
                margin: 15px 0;
            }}
            .pix-key {{
                font-family: 'Courier New', Courier, monospace;
                font-size: 1.5rem;
                font-weight: bold;
                color: {s.COR_AZUL_MARCA};
                background: white;
                padding: 10px;
                border-radius: 5px;
                display: block;
                margin-top: 10px;
                border: 1px dashed #ccc;
            }}
        </style>
    """, unsafe_allow_html=True)

    total = format_currency(pedido["total"])
    with st.container(border=True):
        st.success(f"### 🎉 {titulo.format(cliente=pedido['cliente'])}")
        st.write(f"**Valor total:** {total}")

        if pedido["metodo"] == "Pix":
            st.markdown(f"""
                <div class="pix-box">
                    <strong>⚡ CHAVE PIX PARA PAGAMENTO</strong>
                    <span class="pix-key">{html.escape(s.FINANCEIRO_PIX)}</span>
                </div>
            """, unsafe_allow_html=True)
            st.link_button("📲 Enviar Comprovante para o Financeiro", s.LINK_WHATSAPP_FIN,
                           key=f"{chave}_pix", width="stretch", type="primary")
        elif "Cartão" in pedido["metodo"]:
            st.warning(s.MSG_PAGAMENTO_CARTAO.format(valor=total))
            st.link_button("💳 Solicitar Link de Pagamento (WhatsApp)", s.LINK_WHATSAPP_FIN,
                           key=f"{chave}_cartao", width="stretch", type="primary")

        st.info(aviso_mensagem)
        if mostrar_link_cliente:
            for i, p in enumerate(pedido["pedidos"]):
                if p["texto"]:
                    st.link_button(f"💬 Enviar confirmação para {p['cliente']} agora",
                                   link_whatsapp(p["telefone"], p["texto"]),
                                   key=f"{chave}_cliente_{i}", width="stretch")

        if st.button(texto_botao, key=f"{chave}_novo", width="stretch"):
            del st.session_state[chave]
            st.rerun()
