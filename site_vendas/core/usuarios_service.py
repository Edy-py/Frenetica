# -*- coding: utf-8 -*-
"""Regras de contas de acesso, sem nada de tela.

Toda operação administrativa recebe `ator_id` e confere NO BANCO se quem pede
é um administrador ativo: esconder a aba não é controle de acesso.
"""
import re
from datetime import datetime, timedelta
from functools import lru_cache

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from core.config import ler_segredo
from core.database import Usuarios
from core.permissoes import PERFIS, PERFIS_COMPARTILHADOS
from core.seguranca import gerar_hash, hash_valido, validar_forca_senha, verificar_senha
from core.utils import validar_telefone

MAX_TENTATIVAS = 5
TEMPO_BLOQUEIO = timedelta(minutes=15)
# Numa conta compartilhada, os erros de uma pessoa trancariam todas as outras:
# o limite é maior e o bloqueio, curto. Ainda assim freia a força bruta.
MAX_TENTATIVAS_COMPARTILHADA = 20
TEMPO_BLOQUEIO_COMPARTILHADA = timedelta(minutes=1)

# Mensagem única: não revela se a conta existe, está inativa ou bloqueada.
MSG_LOGIN_INVALIDO = (
    "Usuário ou senha inválidos. Depois de várias tentativas erradas, "
    "o acesso fica bloqueado por alguns minutos."
)

# Valor de exemplo do secrets.toml.example; nunca é aceito como senha.
SENHA_DE_EXEMPLO = "TROQUE-ESTA-SENHA"

_FORMATO_USUARIO = re.compile(r"[a-z0-9._-]{3,30}")


class ErroUsuario(Exception):
    """Regra violada. A mensagem pode ser mostrada na tela."""


# --- APOIO ---

def normalizar_usuario(usuario):
    return (usuario or "").strip().lower()


def _validar_nome(nome):
    nome = (nome or "").strip()
    if not nome:
        raise ErroUsuario("Informe o nome.")
    return nome


def _validar_role(role):
    if role not in PERFIS:
        raise ErroUsuario("Perfil de acesso inválido.")
    return role


def _validar_telefone(telefone):
    """Telefone é opcional: vazio vira None; preenchido, só dígitos."""
    if not (telefone or "").strip():
        return None
    valido, digitos = validar_telefone(telefone)
    if not valido:
        raise ErroUsuario("WhatsApp inválido. Use DDD + número, ex.: (64) 91234-5678.")
    return digitos


def _validar_senha(senha, usuario):
    if senha.strip().upper() == SENHA_DE_EXEMPLO:
        raise ErroUsuario("Essa é a senha de exemplo. Escolha uma senha própria.")
    valida, motivo = validar_forca_senha(senha, usuario)
    if not valida:
        raise ErroUsuario(motivo)


def _montar_usuario(usuario, nome, role, senha, deve_trocar_senha, telefone=None):
    usuario = normalizar_usuario(usuario)
    if not _FORMATO_USUARIO.fullmatch(usuario):
        raise ErroUsuario(
            "Usuário inválido: use de 3 a 30 letras sem acento, números, ponto, hífen ou _."
        )
    nome, role = _validar_nome(nome), _validar_role(role)
    telefone = _validar_telefone(telefone)
    _validar_senha(senha, usuario)
    return Usuarios(
        usuario=usuario, nome=nome, role=role, telefone=telefone,
        senha_hash=gerar_hash(senha), deve_trocar_senha=deve_trocar_senha,
    )


def _admins_ativos(session):
    """Administradores ativos, com as linhas travadas até o fim da transação.

    A trava (ignorada no SQLite) impede que dois administradores se rebaixem
    ao mesmo tempo e o sistema fique sem nenhum.
    """
    consulta = (
        select(Usuarios)
        .where(Usuarios.role == "admin", Usuarios.ativo.is_(True))
        .order_by(Usuarios.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return session.scalars(consulta).all()


def _exigir_admin(session, ator_id):
    """Retorna os administradores ativos ou falha se o ator não for um deles."""
    admins = _admins_ativos(session)
    if ator_id is None or ator_id not in {a.id for a in admins}:
        session.rollback()
        raise ErroUsuario("Apenas administradores ativos podem gerenciar usuários.")
    return admins


def _buscar(session, usuario_id):
    alvo = session.get(Usuarios, usuario_id, populate_existing=True)
    if alvo is None:
        session.rollback()
        raise ErroUsuario("Usuário não encontrado. Ele pode ter sido excluído.")
    return alvo


def _proteger_admin(admins, ator_id, alvo_id):
    """Barra a perda do último administrador e ações contra a própria conta."""
    if [a.id for a in admins] == [alvo_id]:
        raise ErroUsuario("Este é o último administrador ativo; o sistema não pode ficar sem um.")
    if ator_id == alvo_id:
        raise ErroUsuario("Você não pode excluir, desativar ou rebaixar a sua própria conta.")


# --- LOGIN ---

@lru_cache(maxsize=1)
def _hash_ficticio():
    return gerar_hash("conta-inexistente")


def autenticar(session, usuario, senha):
    """Retorna o usuário autenticado ou levanta ErroUsuario com a mensagem única."""
    conta = session.scalar(
        select(Usuarios).where(Usuarios.usuario == normalizar_usuario(usuario))
    )
    # O bcrypt roda sempre, para o tempo de resposta não denunciar quais contas existem.
    senha_ok = verificar_senha(senha, conta.senha_hash if conta else _hash_ficticio())
    if conta is None or not conta.ativo:
        raise ErroUsuario(MSG_LOGIN_INVALIDO)

    agora = datetime.now()
    if conta.bloqueado_ate:
        if conta.bloqueado_ate > agora:
            raise ErroUsuario(MSG_LOGIN_INVALIDO)
        conta.bloqueado_ate = None
        conta.tentativas_falhas = 0
        session.flush()

    if not senha_ok:
        _registrar_falha(session, conta, agora)
        raise ErroUsuario(MSG_LOGIN_INVALIDO)

    conta.tentativas_falhas = 0
    conta.bloqueado_ate = None
    conta.ultimo_login = agora
    session.commit()
    return conta


def _registrar_falha(session, conta, agora):
    # Soma feita pelo banco: tentativas simultâneas não se sobrescrevem.
    session.execute(
        update(Usuarios)
        .where(Usuarios.id == conta.id)
        .values(tentativas_falhas=Usuarios.tentativas_falhas + 1)
        .execution_options(synchronize_session=False)
    )
    session.refresh(conta)
    compartilhada = conta.role in PERFIS_COMPARTILHADOS
    limite = MAX_TENTATIVAS_COMPARTILHADA if compartilhada else MAX_TENTATIVAS
    if conta.tentativas_falhas >= limite:
        duracao = TEMPO_BLOQUEIO_COMPARTILHADA if compartilhada else TEMPO_BLOQUEIO
        conta.bloqueado_ate = agora + duracao
    session.commit()


def trocar_propria_senha(session, usuario_id, senha_atual, senha_nova):
    conta = _buscar(session, usuario_id)
    if not conta.ativo:
        raise ErroUsuario("Conta desativada.")
    # Numa conta compartilhada, quem trocasse a senha trancaria todos os outros.
    if conta.role in PERFIS_COMPARTILHADOS and not conta.deve_trocar_senha:
        raise ErroUsuario("A senha desta conta só pode ser alterada por um administrador.")
    if not verificar_senha(senha_atual, conta.senha_hash):
        raise ErroUsuario("A senha atual está incorreta.")
    if senha_nova == senha_atual:
        raise ErroUsuario("A nova senha precisa ser diferente da atual.")
    _validar_senha(senha_nova, conta.usuario)
    conta.senha_hash = gerar_hash(senha_nova)
    conta.deve_trocar_senha = False
    session.commit()
    return conta


# --- OPERAÇÕES DO ADMINISTRADOR ---

def listar(session, ator_id):
    """Lista de dicionários, sem o hash da senha."""
    _exigir_admin(session, ator_id)
    campos = ("id", "usuario", "nome", "telefone", "role", "ativo",
              "deve_trocar_senha", "bloqueado_ate", "criado_em", "ultimo_login")
    contas = session.scalars(select(Usuarios).order_by(Usuarios.nome, Usuarios.id)).all()
    resultado = [{c: getattr(conta, c) for c in campos} for conta in contas]
    session.rollback()  # só leitura: solta a trava dos administradores
    return resultado


def criar_usuario(session, ator_id, usuario, nome, role, senha,
                  deve_trocar_senha=None, telefone=None):
    """Sem `deve_trocar_senha`, a troca é exigida só em contas não compartilhadas."""
    _exigir_admin(session, ator_id)
    if deve_trocar_senha is None:
        deve_trocar_senha = role not in PERFIS_COMPARTILHADOS
    conta = _montar_usuario(usuario, nome, role, senha, deve_trocar_senha, telefone)
    session.add(conta)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise ErroUsuario(f"Já existe uma conta com o usuário '{conta.usuario}'.") from None
    return conta


def atualizar(session, ator_id, usuario_id, nome=None, role=None, ativo=None, telefone=None):
    """Altera só o que for informado. `telefone=""` apaga o número salvo."""
    admins = _exigir_admin(session, ator_id)
    conta = _buscar(session, usuario_id)
    novo_nome = conta.nome if nome is None else _validar_nome(nome)
    novo_role = conta.role if role is None else _validar_role(role)
    novo_ativo = conta.ativo if ativo is None else bool(ativo)
    novo_telefone = conta.telefone if telefone is None else _validar_telefone(telefone)

    era_admin_ativo = conta.role == "admin" and conta.ativo
    if era_admin_ativo and not (novo_role == "admin" and novo_ativo):
        _proteger_admin(admins, ator_id, conta.id)

    conta.nome, conta.role = novo_nome, novo_role
    conta.ativo, conta.telefone = novo_ativo, novo_telefone
    session.commit()
    return conta


def redefinir_senha(session, ator_id, usuario_id, senha_nova, deve_trocar_senha=None):
    """Define outra senha, desbloqueia a conta e derruba as sessões abertas dela."""
    _exigir_admin(session, ator_id)
    if ator_id == usuario_id:
        raise ErroUsuario("Para a sua própria conta, use 'Trocar minha senha' na barra lateral.")
    conta = _buscar(session, usuario_id)
    _validar_senha(senha_nova, conta.usuario)
    if deve_trocar_senha is None:
        deve_trocar_senha = conta.role not in PERFIS_COMPARTILHADOS
    conta.senha_hash = gerar_hash(senha_nova)
    conta.deve_trocar_senha = deve_trocar_senha
    conta.tentativas_falhas = 0
    conta.bloqueado_ate = None
    session.commit()
    return conta


def excluir(session, ator_id, usuario_id):
    admins = _exigir_admin(session, ator_id)
    conta = _buscar(session, usuario_id)
    _proteger_admin(admins, ator_id, conta.id)
    session.delete(conta)
    session.commit()


# --- PRIMEIRO ACESSO ---

def garantir_admin_inicial(session):
    """Cria o primeiro administrador a partir de `[admin_inicial]` dos secrets.

    Aceita `senha_hash` (gerado por trocar-senhas.ps1, sem troca obrigatória)
    ou `senha` provisória. Junto, cria as contas de `[contas_iniciais]`.
    Só age quando não existe administrador ativo. Retorna None se o sistema tem
    administrador; caso contrário, o motivo de ainda não ter.
    """
    if _tem_admin(session):
        return None
    usuario = str(ler_segredo("admin_inicial", "usuario", env="ADMIN_USUARIO", padrao=""))
    senha = str(ler_segredo("admin_inicial", "senha", env="ADMIN_SENHA", padrao=""))
    senha_hash = str(ler_segredo("admin_inicial", "senha_hash", env="ADMIN_SENHA_HASH", padrao=""))
    if not usuario.strip() or not (senha or senha_hash):
        return "As credenciais do primeiro administrador ainda não foram configuradas."
    try:
        if senha_hash:
            session.add(_conta_com_hash(usuario, "admin", senha_hash))
        else:
            session.add(_montar_usuario(usuario, usuario.strip(), "admin", senha, True))
        session.flush()
        _criar_contas_iniciais(session)
        session.commit()
    except ErroUsuario as erro:
        session.rollback()
        return f"A configuração inicial foi recusada. {erro}"
    except IntegrityError:
        session.rollback()
        if _tem_admin(session):  # outra sessão criou no mesmo instante
            return None
        return ("O usuário de [admin_inicial] já existe, mas não é um administrador ativo. "
                "Informe outro nome de usuário.")
    return None


def _conta_com_hash(usuario, role, senha_hash):
    usuario = normalizar_usuario(usuario)
    if not _FORMATO_USUARIO.fullmatch(usuario):
        raise ErroUsuario("Nome de usuário inválido.")
    if not hash_valido(senha_hash):
        raise ErroUsuario(f"O hash da conta '{usuario}' está incompleto. Copie o texto de novo.")
    return Usuarios(usuario=usuario, nome=usuario.capitalize(), role=role,
                    senha_hash=senha_hash, deve_trocar_senha=False)


def _criar_contas_iniciais(session):
    """`[contas_iniciais]`: perfil = hash. O usuário tem o mesmo nome do perfil."""
    for role in PERFIS:
        senha_hash = ler_segredo("contas_iniciais", role)
        if role == "admin" or not senha_hash:
            continue
        if session.scalar(select(Usuarios.id).where(Usuarios.usuario == role)) is None:
            session.add(_conta_com_hash(role, role, str(senha_hash)))


def _tem_admin(session):
    consulta = select(Usuarios.id).where(Usuarios.role == "admin", Usuarios.ativo.is_(True))
    return session.scalar(consulta.limit(1)) is not None
