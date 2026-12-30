# -*- coding: utf-8 -*-
import sys
from pathlib import Path

from core import strings_config as s
from core.database import Mensagens
from core.mensagens_service import (
    cancelar_mensagens_da_venda, enfileirar_pedido, link_whatsapp, telefone_internacional,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "automacao_mensagens"))


def _pedido(session, ids=(12, 13), metodo="Pix", **extra):
    msgs = enfileirar_pedido(
        session, venda_ids=ids, cliente="ANA", telefone="64912345678",
        itens=[{"nome": "CAMISA", "qtd": 2, "subtotal": 150.0, "tamanho": "M"}],
        total=150.0, metodo=metodo, origem="Loja", **extra)
    session.commit()
    return msgs


def test_pix_gera_mensagem_para_cliente_e_financeiro(session):
    cliente, vendedor = _pedido(session)
    assert cliente.telefone == "5564912345678"
    for trecho in ("ANA", "2x CAMISA", "R$ 150,00", s.FINANCEIRO_PIX):
        assert trecho in cliente.texto
    assert vendedor.nome == s.FINANCEIRO_RESPONSAVEL


def test_dinheiro_nao_manda_chave_pix(session):
    assert s.FINANCEIRO_PIX not in _pedido(session, metodo="Dinheiro")[0].texto


def test_vendedor_com_telefone_recebe_o_aviso(session):
    vendedor = _pedido(session, vendedor_nome="Bia", vendedor_telefone="(64) 99999-1111")[1]
    assert (vendedor.nome, vendedor.telefone) == ("Bia", "5564999991111")


def test_estorno_cancela_so_a_venda_exata(session):
    _pedido(session, ids=(12,))
    _pedido(session, ids=(1, 2))
    assert cancelar_mensagens_da_venda(session, 1) == 2
    session.commit()
    assert session.query(Mensagens).filter_by(status="pendente").count() == 2


def test_link_codifica_o_texto():
    assert link_whatsapp("64912345678", "a & b\n") == "https://wa.me/5564912345678?text=a%20%26%20b%0A"
    assert telefone_internacional("123") == ""


def test_script_envia_uma_vez_e_registra_erro(session):
    from enviar_fila import processar_fila
    _pedido(session)
    chamadas = []

    def falso(telefone, texto):
        chamadas.append(telefone)
        if len(chamadas) == 2:
            raise RuntimeError("falha")

    assert processar_fila(session, falso) == (1, 1)
    assert processar_fila(session, falso) == (0, 0)
    assert len(chamadas) == 2
