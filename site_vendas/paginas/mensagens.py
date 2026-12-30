# -*- coding: utf-8 -*-
"""Fila de mensagens de WhatsApp geradas pelos pedidos."""
import streamlit as st

from core.database import Mensagens, get_session
from core.mensagens_service import link_whatsapp, marcar
from core.utils import format_telefone

PERFIS_MENSAGENS = {"admin", "financeiro", "vendedor"}
LIMITE = 50


@st.fragment
def render_mensagens():
    if st.session_state.get("role") not in PERFIS_MENSAGENS:
        st.error("Acesso restrito.")
        return

    st.header("💬 Mensagens dos Pedidos")
    st.caption("Abra o WhatsApp com o texto pronto, envie e depois marque como enviada.")

    session = get_session()
    try:
        filtro = st.radio("Mostrar", ["A enviar", "Enviadas"], horizontal=True, key="msg_filtro")
        a_enviar = filtro == "A enviar"
        # "enviando" aparece aqui para não sumir se o script cair no meio do envio.
        status = ["pendente", "enviando", "erro"] if a_enviar else ["enviada"]
        consulta = session.query(Mensagens).filter(Mensagens.status.in_(status))
        total = consulta.count()
        if not total:
            st.info("Nenhuma mensagem por aqui.")
            return
        ordem = Mensagens.id.asc() if a_enviar else Mensagens.id.desc()
        if total > LIMITE:
            st.caption(f"Mostrando {LIMITE} de {total}.")

        for msg in consulta.order_by(ordem).limit(LIMITE).all():
            icone = "👤" if msg.destino == "cliente" else "🛒"
            with st.expander(f"{icone} {msg.nome} | {format_telefone(msg.telefone[2:])} | {msg.criado_em:%d/%m %H:%M}"):
                if msg.status == "erro":
                    st.warning("O envio automático falhou. Envie pelo botão abaixo.")
                elif msg.status == "enviando":
                    st.warning("Envio automático em andamento ou interrompido. Confira no WhatsApp antes de reenviar.")
                st.text(msg.texto)
                c1, c2 = st.columns(2)
                c1.link_button("📲 Abrir no WhatsApp", link_whatsapp(msg.telefone, msg.texto), width="stretch")
                if a_enviar and c2.button("✅ Marcar como enviada", key=f"msg_ok_{msg.id}", width="stretch"):
                    marcar(session, msg.id, "enviada")
                    st.rerun(scope="fragment")
    finally:
        session.close()
