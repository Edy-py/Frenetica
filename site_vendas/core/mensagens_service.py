# -*- coding: utf-8 -*-
"""Mensagens de WhatsApp dos pedidos: textos, fila e links.

O site só grava a fila (tabela `mensagens`). O envio é feito pela aba
"Mensagens" (link wa.me) ou por `automacao_mensagens/enviar_fila.py`.
Nenhuma função daqui faz commit, exceto quando indicado: assim o pedido e
suas mensagens são gravados juntos ou não são gravados.
"""
import re
from datetime import datetime
from urllib.parse import quote

from core import strings_config as s
from core.database import Mensagens
from core.utils import format_currency


def telefone_internacional(telefone):
    """Só dígitos com DDI 55. Retorna "" se não parecer um número brasileiro."""
    digitos = re.sub(r"\D", "", str(telefone or ""))
    if len(digitos) in (10, 11):
        return "55" + digitos
    if len(digitos) in (12, 13) and digitos.startswith("55"):
        return digitos
    return ""


def link_whatsapp(telefone, texto):
    return f"https://wa.me/{telefone_internacional(telefone)}?text={quote(texto)}"


def _linhas_itens(itens):
    linhas = []
    for item in itens:
        linha = f"• {item['qtd']}x {item['nome']}"
        if item.get("tamanho") and item["tamanho"] != "N/A":
            linha += f" | Tam.: {item['tamanho']}"
        if item.get("personalizacao"):
            linha += f" | Personalização: {item['personalizacao']}"
        linhas.append(f"{linha} | {format_currency(item['subtotal'])}")
    return "\n".join(linhas)


def texto_cliente(cliente, itens, total, metodo):
    if metodo == "Pix":
        pagamento = (
            f"🔑 *Chave PIX:* {s.FINANCEIRO_PIX}\n"
            f"Depois de pagar, envie o comprovante para {s.FINANCEIRO_RESPONSAVEL}: "
            f"https://wa.me/55{s.FINANCEIRO_WHATSAPP}"
        )
    elif "Cartão" in metodo:
        pagamento = (
            f"💳 *Pagamento:* {metodo}\n"
            f"Peça seu link de pagamento para {s.FINANCEIRO_RESPONSAVEL}: "
            f"https://wa.me/55{s.FINANCEIRO_WHATSAPP}"
        )
    else:
        pagamento = f"💵 *Pagamento:* {metodo}"
    return (
        f"*PEDIDO REGISTRADO - {s.TEXTO_BANNER}* 🐾\n\n"
        f"Olá, *{cliente}*! Recebemos o seu pedido:\n\n"
        f"{_linhas_itens(itens)}\n\n"
        f"💰 *Total:* {format_currency(total)}\n\n"
        f"{pagamento}\n\n"
        "Se algo estiver errado, é só responder esta mensagem. 🚀"
    )


def texto_vendedor(vendedor, cliente, telefone, itens, total, metodo, origem):
    return (
        f"*NOVA VENDA - {origem}* 🛒\n\n"
        f"Olá, *{vendedor}*! Uma venda foi registrada.\n\n"
        f"👤 {cliente}\n📱 https://wa.me/{telefone_internacional(telefone)}\n\n"
        f"{_linhas_itens(itens)}\n\n"
        f"💰 *Total:* {format_currency(total)}\n💳 {metodo} (pagamento a conferir)"
    )


def enfileirar_pedido(session, *, venda_ids, cliente, telefone, itens, total, metodo,
                      origem, vendedor_nome=None, vendedor_telefone=None):
    """Cria as mensagens do cliente e do vendedor. NÃO faz commit.

    itens: dicts com nome, qtd, subtotal e, opcionalmente, tamanho e
    personalizacao. Sem telefone do vendedor (ou em pedido feito pela loja),
    o aviso vai para o responsável financeiro.
    """
    ids = "," + "".join(f"{i}," for i in venda_ids)
    if not telefone_internacional(vendedor_telefone):
        vendedor_nome, vendedor_telefone = s.FINANCEIRO_RESPONSAVEL, s.FINANCEIRO_WHATSAPP
    vendedor_nome = vendedor_nome or "Vendedor"
    dados = [
        ("cliente", cliente, telefone, texto_cliente(cliente, itens, total, metodo)),
        ("vendedor", vendedor_nome, vendedor_telefone,
         texto_vendedor(vendedor_nome, cliente, telefone, itens, total, metodo, origem)),
    ]
    mensagens = [
        Mensagens(venda_ids=ids, destino=destino, nome=nome,
                  telefone=telefone_internacional(tel), texto=texto,
                  status="pendente", criado_em=datetime.now())
        for destino, nome, tel, texto in dados if telefone_internacional(tel)
    ]
    session.add_all(mensagens)
    return mensagens


def cancelar_mensagens_da_venda(session, venda_id):
    """No estorno, tira da fila o que ainda não saiu. NÃO faz commit."""
    return (
        session.query(Mensagens)
        .filter(Mensagens.venda_ids.contains(f",{venda_id},"),
                Mensagens.status.in_(["pendente", "erro"]))
        .update({"status": "cancelada"}, synchronize_session=False)
    )


def reservar_proxima(session):
    """Reserva (com commit) a pendente mais antiga; None se a fila acabou.

    O UPDATE condicional impede que dois computadores enviem a mesma mensagem.
    """
    while True:
        msg = session.query(Mensagens).filter_by(status="pendente").order_by(Mensagens.id).first()
        if msg is None:
            return None
        msg_id = msg.id
        reservadas = (
            session.query(Mensagens).filter_by(id=msg_id, status="pendente")
            .update({"status": "enviando"}, synchronize_session=False)
        )
        session.commit()
        if reservadas:
            return session.get(Mensagens, msg_id)


def marcar(session, mensagem_id, status):
    """Atualiza o status e faz commit."""
    msg = session.get(Mensagens, mensagem_id)
    if msg:
        msg.status = status
        msg.enviado_em = datetime.now() if status == "enviada" else None
        session.commit()
    return msg
