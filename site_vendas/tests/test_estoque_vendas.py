# -*- coding: utf-8 -*-
"""Regras de estoque, kits e vendas, e fumaça das três páginas."""
from collections import Counter

import pytest
from streamlit.testing.v1 import AppTest

from core import estoque_service as servico
from core.database import Associados, Estoque, KitComponentes, Mensagens, Usuarios, Vendas, get_session
from core.estoque_service import ErroEstoque, ItemPedido, SocioInativo

CPF = "52998224725"
TEL = "64912345678"


def produto(session, nome, qtd=10, preco=50.0, custo=20.0, **extras):
    p = Estoque(nome_produto=nome, quantidade=qtd, preco_custo=custo, preco_venda_un=preco, **extras)
    session.add(p)
    session.commit()
    return p.id


def kit(session, nome, componentes, preco=80.0):
    nome, _ = servico.salvar_kit(session, nome, componentes, preco)
    return session.query(Estoque).filter_by(nome_produto=nome).one().id


def socio(session, status="Ativo"):
    session.add(Associados(nome="ANA", codigo_unico=CPF, status=status, telefone=TEL))
    session.commit()


def item(pid, qtd=1, cliente="ANA", telefone=TEL, **extras):
    return ItemPedido(produto_id=pid, quantidade=qtd, cliente=cliente, telefone=telefone, **extras)


def vender(session, *itens, metodo="Pix", origem="Loja", **extras):
    return servico.registrar_venda(session, list(itens), metodo, origem, **extras)


def saldo(session, pid):
    session.expire_all()
    return session.get(Estoque, pid).quantidade


# --- KITS E DISPONIBILIDADE ---

def test_kit_usa_o_gargalo_e_baixa_e_devolve_as_pecas(session):
    camisa, caneca = produto(session, "CAMISA", 10), produto(session, "CANECA", 5)
    k = kit(session, "Calouro", {camisa: 1, caneca: 2})
    assert servico.carregar_catalogo(session).disponivel(k) == 2

    venda = vender(session, item(k, 2))
    assert (saldo(session, camisa), saldo(session, caneca), saldo(session, k)) == (8, 1, 0)

    assert servico.cancelar_venda(session, venda.pedidos[0].venda_ids[0]) == ("[KIT] CALOURO", True)
    assert (saldo(session, camisa), saldo(session, caneca), saldo(session, k)) == (10, 5, 2)
    assert session.query(Vendas).count() == 0


def test_kit_antigo_casa_pelo_nome_ou_usa_a_propria_quantidade(session):
    camisa = produto(session, "CAMISA", 3)
    antigo, avulso = produto(session, "[KIT] CAMISA + BONE", 99), produto(session, "[KIT] SURPRESA", 4)
    catalogo = servico.carregar_catalogo(session)
    assert (catalogo.disponivel(antigo), catalogo.disponivel(avulso)) == (3, 4)
    vender(session, item(antigo), item(avulso))
    assert (saldo(session, camisa), saldo(session, avulso)) == (2, 3)


def test_renomear_produto_nao_quebra_kit_antigo(session):
    camisa = produto(session, "CAMISA", 3)
    antigo = produto(session, "[KIT] CAMISA + BONE", 99)
    servico.atualizar_produto(session, camisa, "Camiseta Azul", 20, 50)
    assert servico.carregar_catalogo(session).componentes[antigo] == {camisa: 1}


# --- CARRINHO ---

@pytest.mark.parametrize("com_kit", [False, True])
def test_carrinho_soma_pecas_e_nada_e_gravado_se_faltar(session, com_kit):
    camisa = produto(session, "CAMISA", 3)
    outro = kit(session, "K", {camisa: 1}) if com_kit else camisa
    with pytest.raises(ErroEstoque, match="CAMISA .*pedido: 4, disponível: 3"):
        vender(session, item(camisa, 2), item(outro, 2))
    assert saldo(session, camisa) == 3
    assert session.query(Vendas).count() == session.query(Mensagens).count() == 0


def test_produto_excluido_do_estoque_da_erro_claro(session):
    with pytest.raises(ErroEstoque, match="BONE não está mais à venda"):
        vender(session, item(999, nome="BONE"))


def test_desconto_so_em_nao_kits_e_centavos_fecham(session):
    socio(session)
    camisa = produto(session, "CAMISA", preco=33.33, custo=10)
    k = kit(session, "K", {camisa: 1}, preco=80)
    venda = vender(session, item(camisa, 3), item(k), cpf_socio=CPF)
    linhas = session.query(Vendas).order_by(Vendas.id).all()
    assert [vd.preco_venda_total for vd in linhas] == [90.0, 80.0]
    assert [vd.lucro for vd in linhas] == [60.0, 70.0]
    assert venda.total == 170.0


def test_socio_inativo_e_preco_alterado_bloqueiam(session):
    socio(session, status="Inativo")
    camisa = produto(session, "CAMISA", preco=50)
    with pytest.raises(SocioInativo):
        vender(session, item(camisa), cpf_socio=CPF)
    with pytest.raises(ErroEstoque, match="preços mudaram"):
        vender(session, item(camisa), total_exibido=45.0)
    assert session.query(Vendas).count() == 0


# --- MENSAGENS ---

def test_mensagens_por_cliente_sem_misturar_dados(session):
    camisa, caneca = produto(session, "CAMISA"), produto(session, "CANECA")
    venda = vender(session, item(camisa), item(caneca, cliente="BIA", telefone="64987654321"),
                   item(camisa, 2), origem="Balcão", vendedor_nome="Leo", vendedor_telefone="64911112222")
    msgs = session.query(Mensagens).all()
    assert Counter(m.destino for m in msgs) == {"cliente": 2, "vendedor": 2}
    assert {m.telefone for m in msgs if m.destino == "vendedor"} == {"5564911112222"}
    ana, bia = venda.pedidos
    assert (len(ana.venda_ids), ana.total, bia.total) == (2, 150.0, 50.0)
    assert "CANECA" not in ana.texto and "BIA" not in ana.texto
    assert "CAMISA" not in bia.texto and "ANA" not in bia.texto
    ids_bia = f",{bia.venda_ids[0]},"
    assert {m.venda_ids for m in msgs if "BIA" in m.texto} == {ids_bia}


def test_falha_na_fila_desfaz_a_venda(session, monkeypatch):
    camisa = produto(session, "CAMISA", 3)

    def falhar(*args, **kwargs):
        raise RuntimeError("fila indisponível")

    monkeypatch.setattr(servico, "enfileirar_pedido", falhar)
    with pytest.raises(RuntimeError):
        vender(session, item(camisa))
    assert saldo(session, camisa) == 3
    assert session.query(Vendas).count() == 0


def test_estorno_cancela_mensagens_pendentes(session):
    camisa = produto(session, "CAMISA")
    primeira, segunda = vender(session, item(camisa)), vender(session, item(camisa))
    servico.cancelar_venda(session, primeira.pedidos[0].venda_ids[0])
    status = Counter((m.venda_ids, m.status) for m in session.query(Mensagens))
    assert status == {(f",{primeira.pedidos[0].venda_ids[0]},", "cancelada"): 2,
                      (f",{segunda.pedidos[0].venda_ids[0]},", "pendente"): 2}


def test_estorno_inexistente_e_de_produto_excluido(session):
    with pytest.raises(ErroEstoque, match="ID 77"):
        servico.cancelar_venda(session, 77)
    camisa = produto(session, "CAMISA")
    venda = vender(session, item(camisa))
    servico.excluir_produto(session, camisa)
    assert servico.cancelar_venda(session, venda.pedidos[0].venda_ids[0]) == ("CAMISA", False)


# --- CADASTRO ---

def test_cadastro_recusa_duplicado_e_negativo(session):
    servico.criar_produto(session, "Camisa", 1, 1, 1)
    with pytest.raises(ErroEstoque, match="já existe"):
        servico.criar_produto(session, "camisa ", 1, 1, 1)
    with pytest.raises(ErroEstoque, match="negativos"):
        servico.criar_produto(session, "Bone", -1, 1, 1)


def test_salvar_kit_de_novo_substitui_componentes_e_foto(session):
    a, b = produto(session, "A1", custo=10), produto(session, "B1", custo=5)
    k = kit(session, "K", {a: 1})
    assert servico.salvar_kit(session, "K", {b: 2}, 30, "nova.png") == ("[KIT] K", False)
    session.expire_all()
    salvo = session.get(Estoque, k)
    assert (salvo.preco_custo, salvo.preco_venda_un, salvo.foto_url) == (10.0, 30, "nova.png")
    assert [(c.produto_id, c.quantidade) for c in session.query(KitComponentes)] == [(b, 2)]


def test_excluir_componente_e_bloqueado_e_kit_leva_suas_linhas(session):
    camisa = produto(session, "CAMISA")
    k = kit(session, "K", {camisa: 1})
    with pytest.raises(ErroEstoque, match=r"\[KIT\] K"):
        servico.excluir_produto(session, camisa)
    servico.excluir_produto(session, k)
    assert session.query(KitComponentes).count() == 0
    servico.excluir_produto(session, camisa)


# --- PÁGINAS ---

def _app_vendas():
    import streamlit as st
    from paginas.vendas import render_vendas
    render_vendas(can_edit_status=st.session_state.role in ("admin", "financeiro"))


def _app_compras():
    from paginas.compras import render_compras
    render_compras()


def _app_estoque():
    import streamlit as st
    from paginas.estoque import render_estoque
    render_estoque(readonly=st.session_state.role != "admin")


def abrir(app, role, **estado):
    at = AppTest.from_function(app, default_timeout=30)
    at.session_state["authenticated"] = True
    at.session_state["role"] = role
    for chave, valor in estado.items():
        at.session_state[chave] = valor
    return rodar(at)


def rodar(at):
    at.run()
    assert not at.exception, at.exception
    return at


def botao(at, texto):
    return next(b for b in at.button if texto in b.label)


def campo(at, texto):
    return next(c for c in at.text_input if texto in c.label)


def consultar(modelo):
    with get_session() as nova:
        return nova.query(modelo).order_by(modelo.id).all()


@pytest.fixture
def loja(session):
    camisa = produto(session, "CAMISA <b>X</b>", 3, personalizavel=True)
    kit(session, "Calouro", {camisa: 1})
    produto(session, "ESGOTADO", 0)
    produto(session, "SEM VALORES", None, None, None)
    socio(session)
    return session


@pytest.mark.parametrize("app, role", [
    (_app_vendas, "admin"), (_app_vendas, "vendedor"), (_app_vendas, "financeiro"),
    (_app_compras, "admin"), (_app_compras, "cliente"),
    (_app_estoque, "admin"), (_app_estoque, "vendedor"),
])
def test_paginas_abrem(loja, app, role):
    camisa = loja.query(Estoque).filter(Estoque.nome_produto.like("CAMISA%")).one().id
    vender(loja, item(camisa))
    at = abrir(app, role)
    rotulos = [b.label for b in at.button]
    if app is _app_vendas:
        assert ("➕ Adicionar ao Pedido" in rotulos) == (role != "financeiro")
        assert ("Confirmar Estorno" in rotulos) == (role == "admin")
        assert ("Salvar Alterações" in rotulos) == (role != "vendedor")
    if app is _app_compras:
        cards = " ".join(m.value for m in at.markdown)
        assert "&lt;b&gt;X" in cards and "<b>X" not in cards
        assert rotulos.count("🛒 Adicionar") == 2  # esgotado e sem preço não aparecem
    if app is _app_estoque:
        assert bool(at.radio) == (role == "admin")
        tabela = at.dataframe[0].value.set_index("PRODUTO")["QTD"]
        assert tabela["[KIT] CALOURO"] == 2


def test_venda_de_balcao_completa(loja):
    vendedor = Usuarios(usuario="leo", nome="Leo", senha_hash="x", role="vendedor", telefone="64911112222")
    loja.add(vendedor)
    loja.commit()
    at = abrir(_app_vendas, "vendedor", user_id=vendedor.id)
    campo(at, "Nome do Cliente").input("Ana")
    campo(at, "WhatsApp").input(TEL)
    campo(at, "Personalização").input("ANA 10")
    botao(at, "Adicionar ao Pedido").click()
    rodar(at)
    campo(at, "Código de Associado").input("529.982.247-25")
    rodar(at)
    botao(at, "Confirmar Venda").click()
    rodar(at)
    assert at.session_state["ultimo_pedido_balcao"]["total"] == 45.0
    assert at.session_state["carrinho"] == []
    assert [(vd.nome_cliente, vd.personalizacao) for vd in consultar(Vendas)] == [("ANA", "ANA 10")]
    assert {m.telefone for m in consultar(Mensagens)} == {"55" + TEL, "5564911112222"}


def test_carrinho_do_balcao_avisa_cpf_nao_encontrado(loja):
    at = abrir(_app_vendas, "vendedor")
    campo(at, "Nome do Cliente").input("Ana")
    campo(at, "WhatsApp").input(TEL)
    botao(at, "Adicionar ao Pedido").click()
    rodar(at)
    campo(at, "Código de Associado").input("111.444.777-35")
    rodar(at)
    assert any("não encontrado" in e.value for e in at.error)


def test_estorno_na_tela_avisa_id_inexistente(loja):
    at = abrir(_app_vendas, "admin")
    botao(at, "Confirmar Estorno").click()
    rodar(at)
    assert any("Nenhuma venda encontrada" in e.value for e in at.error)


def test_compra_na_loja_remove_item_e_finaliza(loja):
    at = abrir(_app_compras, "cliente")
    for _ in range(2):
        botao(at, "🛒 Adicionar").click()
        rodar(at)
    botao(at, "Remover").click()
    rodar(at)
    assert len(at.session_state["carrinho_cliente"]) == 1
    campo(at, "Nome Completo").input("Bia")
    next(c for c in at.text_input if "com DDD" in c.label).input(TEL)
    botao(at, "Finalizar e Pagar").click()
    rodar(at)
    assert at.session_state["ultimo_pedido"] == {
        "total": 50.0, "metodo": "Pix", "cliente": "BIA", "comemorado": True}
    assert len(consultar(Vendas)) == 1
    assert len(consultar(Mensagens)) == 2


def test_socio_desativado_perde_o_desconto_no_checkout(loja):
    logado = {"nome": "ANA", "cpf": CPF, "telefone": TEL}
    at = abrir(_app_compras, "cliente", socio_logado=logado)
    botao(at, "🛒 Adicionar").click()
    rodar(at)
    loja.query(Associados).update({"status": "Inativo"})
    loja.commit()
    botao(at, "Finalizar e Pagar").click()
    rodar(at)
    assert at.session_state["socio_logado"] is None
    assert any("não está ativa" in w.value for w in at.warning)
    assert consultar(Vendas) == []


def test_kit_e_edicao_pela_tela(loja):
    camisa = loja.query(Estoque).filter(Estoque.nome_produto.like("CAMISA%")).one().id
    at = abrir(_app_estoque, "admin")
    at.radio[0].set_value("📦 Gerenciar Kits")
    rodar(at)
    at.multiselect[0].set_value([camisa])
    rodar(at)
    campo(at, "Nome do Kit").input("Veterano")
    next(n for n in at.number_input if "Unidades" in n.label).set_value(2)
    botao(at, "SALVAR KIT").click()
    rodar(at)
    assert any("VETERANO" in m.value for m in at.success)
    assert consultar(KitComponentes)[-1].quantidade == 2

    at.radio[0].set_value("Atualizar por ID")
    rodar(at)
    at.number_input[0].set_value(camisa)
    rodar(at)
    next(n for n in at.number_input if n.label == "Nova Qtd").set_value(9)
    botao(at, "CONFIRMAR").click()
    rodar(at)
    assert {p.nome_produto: p.quantidade for p in consultar(Estoque)}["[KIT] VETERANO"] == 4


def _app_todas():
    from paginas.compras import render_compras
    from paginas.estoque import render_estoque
    from paginas.vendas import render_vendas
    render_estoque(readonly=False)
    render_vendas(can_edit_status=True)
    render_compras()


def test_admin_ve_as_paginas_juntas_com_dois_pedidos_abertos(loja):
    abrir(_app_todas, "admin")
    pedido = {"total": 10.0, "metodo": "Pix", "cliente": "ANA",
              "pedidos": [{"cliente": "ANA", "telefone": TEL, "texto": "Oi"}]}
    abrir(_app_todas, "admin", ultimo_pedido=dict(pedido), ultimo_pedido_balcao=dict(pedido))


def test_status_grava_so_as_vendas_informadas(session):
    camisa = produto(session, "CAMISA")
    primeira = vender(session, item(camisa)).pedidos[0].venda_ids[0]
    segunda = vender(session, item(camisa)).pedidos[0].venda_ids[0]
    servico.alterar_status_vendas(session, {segunda: "Pago"})
    assert session.get(Vendas, primeira).status_pagamento == "Pagamento Pendente"
    assert session.get(Vendas, segunda).status_pagamento == "Pago"
    with pytest.raises(ErroEstoque):
        servico.alterar_status_vendas(session, {segunda: "Grátis"})
