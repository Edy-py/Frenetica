# -*- coding: utf-8 -*-
"""Regras de estoque, kits e vendas (sem Streamlit).

As funções que gravam abrem e fecham a própria transação: ou tudo é salvo,
ou nada é. Erros de regra de negócio saem como `ErroEstoque`, com uma
mensagem que pode ser mostrada ao usuário.
"""
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.exc import IntegrityError

from core import strings_config as s
from core.database import Associados, Estoque, KitComponentes, Vendas
from core.mensagens_service import cancelar_mensagens_da_venda, enfileirar_pedido
from core.utils import clean_text

MARCA_KIT = "[KIT]"
CENTAVO = Decimal("0.01")


class ErroEstoque(Exception):
    """Regra de negócio violada. O texto é seguro para exibir."""


class SocioInativo(ErroEstoque):
    """O CPF informado não é de um sócio ativo."""


# ==============================================================================
# CATÁLOGO E DISPONIBILIDADE
# ==============================================================================

@dataclass
class Catalogo:
    """Fotografia do estoque: produtos por id e composição de cada kit."""
    produtos: dict
    componentes: dict  # {kit_id: {produto_id: quantidade}}; vazio se desconhecida

    def necessidade(self, produto_id, quantidade=1):
        """Peças que saem do estoque: {produto_id: quantidade}."""
        pecas = self.componentes.get(produto_id) or {produto_id: 1}
        return Counter({pid: qtd * quantidade for pid, qtd in pecas.items()})

    def saldo(self, produto_id):
        produto = self.produtos.get(produto_id)
        return (produto.quantidade or 0) if produto else 0

    def disponivel(self, produto_id):
        """Quantas unidades dá para vender (nos kits, o gargalo das peças)."""
        return max(0, min(self.saldo(pid) // qtd
                          for pid, qtd in self.necessidade(produto_id).items()))

    def kits_com(self, produto_id):
        return [self.produtos[kid] for kid, pecas in self.componentes.items() if produto_id in pecas]


def eh_kit(nome):
    return MARCA_KIT in (nome or "")


def carregar_catalogo(session, bloquear=False):
    """Lê todo o estoque. Com `bloquear`, trava as linhas em ordem de id.

    Travar sempre na mesma ordem evita deadlock entre vendas simultâneas
    (o SQLite ignora o FOR UPDATE).
    """
    consulta = session.query(Estoque).order_by(Estoque.id)
    if bloquear:
        consulta = consulta.with_for_update().populate_existing()
    produtos = {p.id: p for p in consulta}

    componentes = {p.id: {} for p in produtos.values() if eh_kit(p.nome_produto)}
    for kc in session.query(KitComponentes):
        if kc.kit_id in componentes:
            pecas = componentes[kc.kit_id]
            pecas[kc.produto_id] = pecas.get(kc.produto_id, 0) + max(1, kc.quantidade or 1)

    # Kits antigos não têm composição gravada: vale o nome dos produtos
    # contido no nome do kit. Se nada casar, o kit usa a própria quantidade.
    simples = [p for p in produtos.values() if p.nome_produto and not eh_kit(p.nome_produto)]
    for kit_id, pecas in componentes.items():
        if not pecas:
            nome_kit = produtos[kit_id].nome_produto
            pecas.update({p.id: 1 for p in simples if p.nome_produto in nome_kit})
    return Catalogo(produtos, componentes)


def _sincronizar_kits(catalogo):
    """Mantém a coluna `quantidade` dos kits igual ao calculado."""
    for kit_id, pecas in catalogo.componentes.items():
        if pecas:
            catalogo.produtos[kit_id].quantidade = catalogo.disponivel(kit_id)


@contextmanager
def _transacao(session):
    try:
        yield
        session.commit()
    except IntegrityError as erro:
        session.rollback()
        raise ErroEstoque("Já existe um item com esse nome ou ele está em uso por um kit.") from erro
    except BaseException:
        session.rollback()
        raise


# ==============================================================================
# PREÇOS
# ==============================================================================

def _dinheiro(valor):
    return Decimal(str(valor or 0)).quantize(CENTAVO, ROUND_HALF_UP)


def preco_unitario(produto, desconto_socio=False, usar_preco_kit=False):
    """Preço em centavos exatos. Kits e preço de kit não recebem desconto."""
    if usar_preco_kit and produto.preco_kit:
        return _dinheiro(produto.preco_kit)
    preco = _dinheiro(produto.preco_venda_un)
    if desconto_socio and not eh_kit(produto.nome_produto):
        preco = (preco * (1 - Decimal(str(s.DESCONTO_VALOR)))).quantize(CENTAVO, ROUND_HALF_UP)
    return preco


# ==============================================================================
# VENDAS
# ==============================================================================

@dataclass
class ItemPedido:
    produto_id: int
    quantidade: int
    cliente: str = ""
    telefone: str = ""
    nome: str = ""  # nome visto no carrinho, usado só nas mensagens de erro
    tamanho: str | None = None
    personalizacao: str | None = None
    usar_preco_kit: bool = False


@dataclass
class PedidoRegistrado:
    """Parte da venda que pertence a um único cliente."""
    cliente: str
    telefone: str
    total: float
    venda_ids: list
    texto: str = ""  # mensagem do cliente; vazio se o telefone não serve


@dataclass
class VendaRegistrada:
    total: float
    pedidos: list = field(default_factory=list)


def buscar_socio_ativo(session, cpf):
    return session.query(Associados).filter_by(codigo_unico=cpf, status="Ativo").first() if cpf else None


def verificar_estoque(catalogo, itens):
    """Confere o carrinho INTEIRO, somando itens repetidos e peças de kits."""
    necessario = Counter()
    for item in itens:
        if item.quantidade < 1:
            raise ErroEstoque("A quantidade precisa ser de pelo menos 1.")
        produto = catalogo.produtos.get(item.produto_id)
        if produto is None or produto.preco_venda_un is None:
            nome = item.nome or (produto.nome_produto if produto else "Um dos itens")
            raise ErroEstoque(f"{nome} não está mais à venda. Remova o item do carrinho.")
        necessario.update(catalogo.necessidade(item.produto_id, item.quantidade))

    faltas = []
    for pid, qtd in sorted(necessario.items()):
        if qtd > catalogo.saldo(pid):
            peca = catalogo.produtos.get(pid)
            kits = sorted({catalogo.produtos[i.produto_id].nome_produto for i in itens
                           if i.produto_id != pid and pid in catalogo.necessidade(i.produto_id)})
            texto = (f"{peca.nome_produto if peca else 'componente removido'} "
                     f"(pedido: {qtd}, disponível: {max(0, catalogo.saldo(pid))}")
            faltas.append(texto + (f", contando {', '.join(kits)})" if kits else ")"))
    if faltas:
        raise ErroEstoque("Estoque insuficiente: " + "; ".join(faltas) + ".")


def registrar_venda(session, itens, metodo, origem, cpf_socio=None, total_exibido=None,
                    vendedor_nome=None, vendedor_telefone=None):
    """Registra o carrinho: vendas, baixa do estoque e mensagens, tudo junto.

    Preço, estoque e situação do sócio são relidos do banco aqui. Se
    `total_exibido` for informado e o total tiver mudado, nada é gravado.
    """
    if not itens:
        raise ErroEstoque("O carrinho está vazio.")
    if any(not i.cliente or not i.telefone for i in itens):
        raise ErroEstoque(s.MSG_ERRO_CAMPOS)

    with _transacao(session):
        catalogo = carregar_catalogo(session, bloquear=True)
        if cpf_socio and not buscar_socio_ativo(session, cpf_socio):
            raise SocioInativo("A associação informada não está ativa, então o desconto não vale mais.")
        verificar_estoque(catalogo, itens)

        agora = datetime.now()
        por_cliente = {}  # um cliente nunca recebe os dados de outro
        for item in itens:
            produto = catalogo.produtos[item.produto_id]
            total = preco_unitario(produto, bool(cpf_socio), item.usar_preco_kit) * item.quantidade
            venda = Vendas(
                nome_prod=produto.nome_produto, qtd_vendida=item.quantidade,
                preco_venda_total=float(total), data=agora,
                lucro=float(total - _dinheiro(produto.preco_custo) * item.quantidade),
                nome_cliente=item.cliente, telefone=item.telefone, tamanho=item.tamanho,
                personalizacao=item.personalizacao, metodo_pagamento=metodo,
                is_associado=bool(cpf_socio),
            )
            session.add(venda)
            por_cliente.setdefault((item.cliente, item.telefone), []).append((venda, total))

        soma = sum(t for linhas in por_cliente.values() for _, t in linhas)
        if total_exibido is not None and _dinheiro(total_exibido) != soma:
            raise ErroEstoque("Os preços mudaram. Confira o novo total e confirme novamente.")

        for item in itens:
            for pid, qtd in catalogo.necessidade(item.produto_id, item.quantidade).items():
                catalogo.produtos[pid].quantidade -= qtd
        _sincronizar_kits(catalogo)
        session.flush()

        resultado = VendaRegistrada(total=float(soma))
        for (cliente, telefone), linhas in por_cliente.items():
            ids = [venda.id for venda, _ in linhas]
            total = float(sum(t for _, t in linhas))
            mensagens = enfileirar_pedido(
                session, venda_ids=ids, cliente=cliente, telefone=telefone,
                itens=[{"nome": vd.nome_prod, "qtd": vd.qtd_vendida, "subtotal": float(t),
                        "tamanho": vd.tamanho, "personalizacao": vd.personalizacao}
                       for vd, t in linhas],
                total=total, metodo=metodo, origem=origem,
                vendedor_nome=vendedor_nome, vendedor_telefone=vendedor_telefone,
            )
            texto = next((m.texto for m in mensagens if m.destino == "cliente"), "")
            resultado.pedidos.append(PedidoRegistrado(cliente, telefone, total, ids, texto))
    return resultado


def cancelar_venda(session, venda_id):
    """Apaga a venda, devolve o estoque e cancela mensagens não enviadas.

    Retorna (nome do produto, se o estoque foi devolvido). O estoque não
    volta quando o produto foi excluído ou renomeado depois da venda.
    """
    with _transacao(session):
        catalogo = carregar_catalogo(session, bloquear=True)
        # A trava impede que dois estornos simultâneos devolvam em dobro.
        venda = session.query(Vendas).filter_by(id=venda_id).with_for_update().first()
        if venda is None:
            raise ErroEstoque(f"Nenhuma venda encontrada com o ID {venda_id}.")
        nome = venda.nome_prod
        produto = next((p for p in catalogo.produtos.values() if p.nome_produto == nome), None)
        if produto:
            for pid, qtd in catalogo.necessidade(produto.id, venda.qtd_vendida or 0).items():
                if pid in catalogo.produtos:
                    catalogo.produtos[pid].quantidade = catalogo.saldo(pid) + qtd
            _sincronizar_kits(catalogo)
        cancelar_mensagens_da_venda(session, venda_id)
        session.delete(venda)
    return nome, produto is not None


def alterar_status_vendas(session, novos_status):
    """Grava só as vendas de `novos_status` ({venda_id: status})."""
    if any(status not in s.VENDAS["STATUS_PAG"] for status in novos_status.values()):
        raise ErroEstoque("Status de pagamento inválido.")
    with _transacao(session):
        for venda in session.query(Vendas).filter(Vendas.id.in_(list(novos_status))):
            venda.status_pagamento = novos_status[venda.id]


# ==============================================================================
# CADASTRO DE PRODUTOS E KITS
# ==============================================================================

def _validar(catalogo, nome, valores, ignorar_id=None):
    if not nome:
        raise ErroEstoque(s.ESTOQUE["MSG_NOME_OBRIGATORIO"])
    if any(p.nome_produto == nome and p.id != ignorar_id for p in catalogo.produtos.values()):
        raise ErroEstoque(s.ESTOQUE["MSG_EXISTE"])
    if any(valor is not None and valor < 0 for valor in valores):
        raise ErroEstoque("Quantidade e preços não podem ser negativos.")


def criar_produto(session, nome, quantidade, preco_custo, preco_venda, personalizavel=False, foto_url=None):
    nome = clean_text(nome)
    if eh_kit(nome):
        raise ErroEstoque("Para cadastrar um kit, use a opção Gerenciar Kits.")
    with _transacao(session):
        _validar(carregar_catalogo(session), nome, [quantidade, preco_custo, preco_venda])
        session.add(Estoque(
            nome_produto=nome, quantidade=quantidade, preco_custo=preco_custo,
            preco_venda_un=preco_venda, personalizavel=personalizavel, foto_url=foto_url,
        ))
        session.flush()
        _sincronizar_kits(carregar_catalogo(session))
    return nome


def _gravar_componentes(session, kit_id, pecas):
    session.query(KitComponentes).filter_by(kit_id=kit_id).delete(synchronize_session=False)
    session.add_all(KitComponentes(kit_id=kit_id, produto_id=pid, quantidade=qtd)
                    for pid, qtd in pecas.items())


def atualizar_produto(session, produto_id, nome, preco_custo, preco_venda, quantidade=None, foto_url=None):
    """Edita produto ou kit. `quantidade` e `foto_url` None mantêm o atual."""
    nome = clean_text(nome)
    with _transacao(session):
        catalogo = carregar_catalogo(session, bloquear=True)
        item = catalogo.produtos.get(produto_id)
        if item is None:
            raise ErroEstoque(s.ESTOQUE["MSG_NAO_ENCONTRADO"])
        if eh_kit(item.nome_produto):
            # Sem a marca, o kit viraria um produto comum.
            nome = nome.replace(MARCA_KIT, "").strip()
            nome = f"{MARCA_KIT} {nome}" if nome else ""
        elif eh_kit(nome):
            raise ErroEstoque("Um produto comum não pode ter [KIT] no nome.")
        _validar(catalogo, nome, [quantidade, preco_custo, preco_venda], ignorar_id=produto_id)

        if nome != item.nome_produto:
            # Kits antigos dependem dos nomes: grava a composição atual antes
            # de renomear, para que o kit continue com as mesmas peças.
            com_registro = {kid for (kid,) in session.query(KitComponentes.kit_id).distinct()}
            for kit_id, pecas in catalogo.componentes.items():
                afetado = (kit_id == produto_id or produto_id in pecas
                           or nome in catalogo.produtos[kit_id].nome_produto)
                if pecas and afetado and kit_id not in com_registro:
                    _gravar_componentes(session, kit_id, pecas)
            item.nome_produto = nome
        item.preco_custo = preco_custo
        item.preco_venda_un = preco_venda
        if quantidade is not None and not catalogo.componentes.get(produto_id):
            item.quantidade = quantidade
        if foto_url:
            item.foto_url = foto_url
        session.flush()
        _sincronizar_kits(carregar_catalogo(session))
    return nome


def salvar_kit(session, nome, componentes, preco_venda, foto_url=None):
    """Cria o kit ou, se o nome já existir, substitui composição e preço.

    componentes: {produto_id: quantidade por kit}. Retorna (nome, criado).
    """
    nome = clean_text(nome).replace(MARCA_KIT, "").strip()
    if not nome or not componentes:
        raise ErroEstoque("Selecione os produtos e dê um nome ao Kit.")
    if any(qtd < 1 for qtd in componentes.values()):
        raise ErroEstoque("Cada produto do kit precisa de pelo menos 1 unidade.")
    if preco_venda < 0:
        raise ErroEstoque("Quantidade e preços não podem ser negativos.")
    nome_final = f"{MARCA_KIT} {nome}"
    with _transacao(session):
        catalogo = carregar_catalogo(session, bloquear=True)
        pecas = [catalogo.produtos.get(pid) for pid in componentes]
        if any(p is None or eh_kit(p.nome_produto) for p in pecas):
            raise ErroEstoque("Um dos produtos escolhidos não existe mais. Selecione novamente.")
        kit = next((p for p in catalogo.produtos.values() if p.nome_produto == nome_final), None)
        criado = kit is None
        if criado:
            kit = Estoque(nome_produto=nome_final, quantidade=0)
            session.add(kit)
        kit.preco_venda_un = preco_venda
        kit.preco_custo = float(sum(_dinheiro(p.preco_custo) * componentes[p.id] for p in pecas))
        kit.personalizavel = any(p.personalizavel for p in pecas)
        if foto_url:
            kit.foto_url = foto_url
        session.flush()
        _gravar_componentes(session, kit.id, componentes)
        session.flush()
        _sincronizar_kits(carregar_catalogo(session))
    return nome_final, criado


def excluir_produto(session, produto_id):
    """Exclui produto ou kit. Produto que compõe um kit não pode sair."""
    with _transacao(session):
        catalogo = carregar_catalogo(session, bloquear=True)
        item = catalogo.produtos.get(produto_id)
        if item is None:
            raise ErroEstoque(s.ESTOQUE["MSG_NAO_ENCONTRADO"])
        nome = item.nome_produto
        kits = catalogo.kits_com(produto_id)
        if kits:
            nomes = ", ".join(k.nome_produto for k in kits)
            raise ErroEstoque(f"{nome} faz parte de: {nomes}. Exclua ou altere o kit antes.")
        # O SQLite não aplica o ON DELETE CASCADE por padrão.
        session.query(KitComponentes).filter_by(kit_id=produto_id).delete(synchronize_session=False)
        session.delete(item)
    return nome
