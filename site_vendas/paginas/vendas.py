# -*- coding: utf-8 -*-

# """
# Sistema de Gestão e Vendas - Frenética (A.A.A.T.J.B.)
# Desenvolvido por: Edílson Alves da Silva (Edy-py)
# Contato: edilsonalvesprofissional@gmail.com
# © 2026 - Todos os direitos reservados.
# """

import datetime
import logging

import pandas as pd
import streamlit as st

from core import estoque_service as servico
from core import strings_config as s
from core.data_manager import clear_cache
from core.database import Usuarios, Vendas, get_session
from core.estoque_service import ErroEstoque, ItemPedido
from core.strings_config import VENDAS as v
from core.utils import clean_text, format_currency, format_telefone, validar_cpf, validar_telefone
from paginas.associados import atualizar_expiracao_socios
from paginas.componentes import (
    MSG_ERRO_INESPERADO, avisar, mostrar_aviso, novo_uid, render_itens_carrinho, render_pedido_sucesso,
)

logger = logging.getLogger(__name__)

AVISO_FILA = (
    "📨 As mensagens para o cliente e para o vendedor entraram na fila (aba **Mensagens**). "
    "Se você enviar a confirmação por aqui, marque a mensagem como enviada lá, para não ir duas vezes."
)


def _pode_vender():
    return st.session_state.get("role") in ("admin", "vendedor")


def _pode_estornar():
    return st.session_state.get("role") == "admin"


def _itens_do_carrinho(carrinho):
    return [
        ItemPedido(produto_id=i["produto_id"], nome=i["produto"], quantidade=i["qtd"],
                   cliente=i["cliente"], telefone=i["telefone"], tamanho=i["tamanho"],
                   personalizacao=i["personalizacao"], usar_preco_kit=i["usar_preco_kit"])
        for i in carrinho
    ]


@st.fragment
def render_historico_vendas(can_edit_status):
    """Fragmento para que a busca no histórico não recarregue a página toda."""
    st.subheader(v["HISTORICO_SUB"])
    mostrar_aviso("historico")
    cf1, cf2 = st.columns(2)
    d_ini = cf1.date_input("Início", datetime.date.today() - datetime.timedelta(days=30), key="busc_ini")
    d_fim = cf2.date_input("Fim", datetime.date.today(), key="busc_fim")
    if d_ini > d_fim:
        st.warning("A data de início precisa ser anterior à data de fim.")
        return

    with get_session() as session:
        vendas_db = session.query(Vendas).filter(Vendas.data.between(
            datetime.datetime.combine(d_ini, datetime.time.min),
            datetime.datetime.combine(d_fim, datetime.time.max)
        )).order_by(Vendas.id.desc()).all()
        df_vendas = pd.DataFrame([{
            "ID": vd.id, "Data": vd.data.strftime("%d/%m/%Y"), "Cliente": vd.nome_cliente,
            "Telefone": format_telefone(vd.telefone), "Produto": vd.nome_prod,
            "Qtd": vd.qtd_vendida, "Total": format_currency(vd.preco_venda_total),
            "Pagamento": vd.metodo_pagamento, "Status": vd.status_pagamento
        } for vd in vendas_db])

    if df_vendas.empty:
        st.info("Nenhuma venda registrada nesse período.")
        return

    if can_edit_status:
        # O editor guarda as edições por posição da linha: se a lista muda ou
        # é salva, a chave muda junto para não aplicá-las na venda errada.
        rodada = st.session_state.get("editor_vendas_rodada", 0)
        editado = st.data_editor(
            df_vendas,
            column_config={"Status": st.column_config.SelectboxColumn(options=v["STATUS_PAG"], required=True)},
            disabled=[c for c in df_vendas.columns if c != "Status"],
            hide_index=True, width="stretch",
            key=f"editor_status_{rodada}_{hash(tuple(df_vendas['ID']))}",
        )
        if st.button("Salvar Alterações"):
            mudou = editado["Status"].fillna("") != df_vendas["Status"].fillna("")
            novos = {int(i): status for i, status in
                     zip(editado.loc[mudou, "ID"], editado.loc[mudou, "Status"])}
            if not novos:
                st.info("Nenhum status foi alterado.")
            else:
                try:
                    with get_session() as session:
                        servico.alterar_status_vendas(session, novos)
                except ErroEstoque as erro:
                    st.error(str(erro))
                except Exception:
                    logger.exception("Falha ao alterar o status das vendas")
                    st.error(MSG_ERRO_INESPERADO)
                else:
                    clear_cache()
                    st.session_state.editor_vendas_rodada = rodada + 1
                    avisar("historico", "Atualizado!")
                    st.rerun()
    else:
        st.dataframe(df_vendas, width="stretch", hide_index=True)

    st.download_button("📥 Exportar CSV", df_vendas.to_csv(index=False).encode('utf-8-sig'),
                       f"vendas_{d_ini}.csv", "text/csv")


@st.fragment
def render_carrinho_venda():
    """Fragmento isolado para gerir o carrinho sem travar o restante da página."""
    carrinho = st.session_state.get("carrinho")
    if not carrinho or not _pode_vender():
        return

    st.subheader("🛒 Carrinho Atual")
    area_itens = st.container()
    c1, c2 = st.columns(2)
    codigo = c1.text_input(v["LABEL_COD_DESCONTO"], key="venda_cupom")
    metodo = c2.selectbox(v["LABEL_PAGAMENTO"], v["OPCOES_PAGAMENTO"], key="venda_metodo_pag")

    cpf_socio = None
    with get_session() as session:
        if codigo.strip():
            cpf_ok, cpf = validar_cpf(codigo)
            atualizar_expiracao_socios(session)
            if servico.buscar_socio_ativo(session, cpf):
                cpf_socio = cpf
                st.success(v["MSG_DESCONTO_OK"] + " (kits não recebem desconto)")
            else:
                st.error("Sócio não encontrado ou inativo. A venda segue sem desconto."
                         if cpf_ok else s.MSG_ERRO_CPF)

        produtos = servico.carregar_catalogo(session).produtos
        linhas, total = [], 0
        for item in carrinho:
            produto = produtos.get(item["produto_id"])
            if produto is None:
                subtotal = "Indisponível"
            else:
                valor = servico.preco_unitario(produto, bool(cpf_socio), item["usar_preco_kit"]) * item["qtd"]
                total += valor
                subtotal = format_currency(float(valor))
            linhas.append((item["uid"], [item["produto"], item["cliente"], str(item["qtd"]),
                                         item["tamanho"], subtotal]))

    with area_itens:
        render_itens_carrinho("carrinho", ["Produto", "Cliente", "Qtd", "Tamanho", "Subtotal"],
                              linhas, [3, 2, 1, 1, 1.5])
    st.markdown(f"### Total: :green[{format_currency(float(total))}]")
    total_visto = st.session_state.get("carrinho_total_visto")
    st.session_state.carrinho_total_visto = float(total)

    col_btn1, col_btn2 = st.columns(2)
    if col_btn1.button(v["BOTAO_CONFIRMAR"], width="stretch", type="primary"):
        try:
            with get_session() as session:
                user_id = st.session_state.get("user_id")
                vendedor = session.get(Usuarios, user_id) if user_id else None
                venda = servico.registrar_venda(
                    session, _itens_do_carrinho(carrinho), metodo, origem="Balcão",
                    cpf_socio=cpf_socio, total_exibido=total_visto,
                    vendedor_nome=vendedor.nome if vendedor else None,
                    vendedor_telefone=vendedor.telefone if vendedor else None,
                )
        except ErroEstoque as erro:
            st.error(str(erro))
        except Exception:
            logger.exception("Falha ao registrar venda de balcão")
            st.error(MSG_ERRO_INESPERADO)
        else:
            clear_cache()
            st.session_state.ultimo_pedido_balcao = {
                "total": venda.total, "metodo": metodo,
                "cliente": ", ".join(p.cliente for p in venda.pedidos),
                "pedidos": [{"cliente": p.cliente, "telefone": p.telefone, "texto": p.texto}
                            for p in venda.pedidos],
            }
            st.session_state.carrinho = []
            st.rerun()

    if col_btn2.button(v["BOTAO_LIMPAR_CARRINHO"], width="stretch"):
        st.session_state.carrinho = []
        st.rerun()


def _render_nova_venda():
    with get_session() as session:
        catalogo = servico.carregar_catalogo(session)
        opcoes = {
            p.id: {"nome": p.nome_produto, "personalizavel": bool(p.personalizavel),
                   "disponivel": catalogo.disponivel(p.id)}
            for p in sorted(catalogo.produtos.values(), key=lambda p: p.nome_produto or "")
            if p.nome_produto
        }
    if not opcoes:
        st.info(s.MSG_ESTOQUE_VAZIO)
        return

    # Fora do formulário, para a personalização aparecer assim que o produto muda.
    produto_id = st.selectbox(v["LABEL_PROD"], options=list(opcoes),
                              format_func=lambda pid: opcoes[pid]["nome"], key="venda_produto")
    produto = opcoes[produto_id]
    st.caption(f"Disponível: {produto['disponivel']}")

    with st.form("form_venda_balcao", clear_on_submit=True):
        c1, c2 = st.columns(2)
        nome_c = c1.text_input(v["LABEL_CLIENTE"])
        tel_c = c2.text_input(s.LABEL_TEL_CLIENTE_VENDA, placeholder=s.PLACEHOLDER_TELEFONE)

        st.divider()
        cq, ct = st.columns(2)
        qtd = cq.number_input("Qtd", min_value=1, value=1)
        tamanho = ct.selectbox(v["LABEL_TAMANHO"], v["OPCOES_TAMANHO"])
        tipo_p = st.radio("Preço", v["OPCOES_PRECO"], horizontal=True)

        perso = ""
        if produto["personalizavel"]:
            perso = st.text_input("Personalização", placeholder=s.PLACEHOLDER_PERSONALIZACAO)

        if not st.form_submit_button(v["BOTAO_ADD"], width="stretch"):
            return

        tel_ok, telefone = validar_telefone(tel_c)
        cliente = clean_text(nome_c)
        if not cliente:
            st.error("Nome obrigatório")
            return
        if not tel_ok:
            st.error(s.MSG_ERRO_TELEFONE)
            return
        novo = {
            "uid": novo_uid(), "produto_id": produto_id, "produto": produto["nome"], "qtd": int(qtd),
            "tamanho": tamanho, "personalizacao": perso.strip(), "cliente": cliente,
            "telefone": telefone, "usar_preco_kit": tipo_p == "Kit",
        }
        try:
            with get_session() as session:
                servico.verificar_estoque(servico.carregar_catalogo(session),
                                          _itens_do_carrinho([*st.session_state.carrinho, novo]))
        except ErroEstoque as erro:
            st.error(str(erro))
            return
        st.session_state.carrinho.append(novo)
        st.rerun()


def _render_estorno():
    with st.expander(v["EXPANDER_ESTORNO"]):
        mostrar_aviso("estorno")
        with st.form("form_estorno", clear_on_submit=True):
            id_est = st.number_input("ID", min_value=1, step=1)
            if st.form_submit_button("Confirmar Estorno"):
                try:
                    with get_session() as session:
                        nome, devolvido = servico.cancelar_venda(session, int(id_est))
                except ErroEstoque as erro:
                    st.error(str(erro))
                except Exception:
                    logger.exception("Falha ao estornar a venda %s", id_est)
                    st.error(MSG_ERRO_INESPERADO)
                else:
                    clear_cache()
                    if devolvido:
                        avisar("estorno", f"Venda {id_est} ({nome}) cancelada e estoque devolvido.")
                    else:
                        avisar("estorno", f"Venda {id_est} cancelada, mas {nome} não existe mais com esse "
                                          "nome no estoque. Ajuste a quantidade manualmente.", "warning")
                    st.rerun()


def render_vendas(can_edit_status=False):
    st.header(v["TITULO"])

    if "ultimo_pedido_balcao" in st.session_state:
        render_pedido_sucesso("ultimo_pedido_balcao", "Venda para {cliente} registrada!",
                              "Nova Venda de Balcão", AVISO_FILA, mostrar_link_cliente=True)
        return

    st.session_state.setdefault("carrinho", [])
    if _pode_vender():
        with st.expander(v["EXPANDER_NOVA"], expanded=True):
            _render_nova_venda()
        render_carrinho_venda()

    st.divider()
    render_historico_vendas(can_edit_status)

    if _pode_estornar():
        _render_estorno()
