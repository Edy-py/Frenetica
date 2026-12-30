# -*- coding: utf-8 -*-
"""Contas de acesso: senhas, regras do serviço e telas de login e gestão."""
import tomllib
from datetime import datetime, timedelta

import pytest
from streamlit.testing.v1 import AppTest

from conftest import RAIZ
from core import seguranca
from core import usuarios_service as servico
from core.database import Usuarios, get_session
from core.strings_config import NOMES_ABAS

SENHA = "senha-de-teste-1"
OUTRA = "senha-de-teste-2"


def _conta(session, usuario, role, ativo=True, trocar=False):
    conta = Usuarios(usuario=usuario, nome=usuario.title(), role=role, ativo=ativo,
                     senha_hash=seguranca.gerar_hash(SENHA), deve_trocar_senha=trocar)
    session.add(conta)
    session.commit()
    return conta


@pytest.fixture
def admin(session):
    return _conta(session, "chefe", "admin")


def _errar(session, usuario, vezes):
    for _ in range(vezes):
        with pytest.raises(servico.ErroUsuario):
            servico.autenticar(session, usuario, "errada")


# --- SENHAS ---

def test_hash_confere_e_nao_repete():
    um, dois = seguranca.gerar_hash(SENHA), seguranca.gerar_hash(SENHA)
    assert um != dois and SENHA not in um
    assert seguranca.verificar_senha(SENHA, um)
    assert not seguranca.verificar_senha(OUTRA, um)


def test_senha_acima_de_72_bytes_nao_quebra():
    assert not seguranca.verificar_senha("a" * 73, seguranca.gerar_hash("a" * 72))
    with pytest.raises(ValueError):
        seguranca.gerar_hash("a" * 73)


def test_hash_corrompido_conta_como_senha_errada():
    assert not seguranca.verificar_senha(SENHA, "nao-e-um-hash")


@pytest.mark.parametrize("senha, valida", [
    ("a" * 7, False), ("a" * 8, True), ("a" * 72, True), ("a" * 73, False), ("é" * 37, False),
])
def test_forca_da_senha(senha, valida):
    ok, motivo = seguranca.validar_forca_senha(senha)
    assert ok is valida and bool(motivo) is not valida


# --- LOGIN ---

def test_login_normaliza_usuario(session, admin):
    assert servico.autenticar(session, "  CHEFE ", SENHA).id == admin.id
    assert admin.ultimo_login is not None


def test_login_tem_mensagem_unica(session, admin):
    _conta(session, "inativo", "vendedor", ativo=False)
    mensagens = set()
    for usuario, senha in [("ninguem", SENHA), ("chefe", "errada"), ("inativo", SENHA)]:
        with pytest.raises(servico.ErroUsuario) as erro:
            servico.autenticar(session, usuario, senha)
        mensagens.add(str(erro.value))
    assert mensagens == {servico.MSG_LOGIN_INVALIDO}


def test_usuario_inexistente_tambem_roda_bcrypt(session, monkeypatch):
    chamadas = []
    monkeypatch.setattr(servico, "verificar_senha", lambda s, h: chamadas.append(h) or True)
    with pytest.raises(servico.ErroUsuario):
        servico.autenticar(session, "ninguem", SENHA)
    assert len(chamadas) == 1


def test_bloqueio_apos_cinco_erros_e_liberacao(session, admin):
    _errar(session, "chefe", 4)
    assert admin.bloqueado_ate is None
    _errar(session, "chefe", 1)
    falta = admin.bloqueado_ate - datetime.now()
    assert timedelta(minutes=14) < falta <= timedelta(minutes=15)
    with pytest.raises(servico.ErroUsuario):
        servico.autenticar(session, "chefe", SENHA)

    admin.bloqueado_ate = datetime.now() - timedelta(seconds=1)
    session.commit()
    _errar(session, "chefe", 1)  # a contagem recomeça depois do bloqueio
    assert admin.tentativas_falhas == 1 and admin.bloqueado_ate is None
    servico.autenticar(session, "chefe", SENHA)
    assert admin.tentativas_falhas == 0


def test_conta_compartilhada_tem_bloqueio_mais_brando(session):
    conta = _conta(session, "cliente", "cliente")
    _errar(session, "cliente", 5)
    assert conta.bloqueado_ate is None
    _errar(session, "cliente", 15)
    assert conta.bloqueado_ate - datetime.now() <= timedelta(minutes=1)


# --- OPERAÇÕES DO ADMINISTRADOR ---

def test_criar_usuario(session, admin):
    conta = servico.criar_usuario(session, admin.id, " Maria.Fin ", " Maria ", "financeiro", SENHA,
                                  telefone="(64) 91234-5678")
    assert (conta.usuario, conta.nome, conta.telefone) == ("maria.fin", "Maria", "64912345678")
    assert conta.deve_trocar_senha
    assert SENHA not in conta.senha_hash


def test_perfil_compartilhado_nao_exige_troca_por_padrao(session, admin):
    conta = servico.criar_usuario(session, admin.id, "cliente", "Cliente", "cliente", SENHA)
    assert not conta.deve_trocar_senha


@pytest.mark.parametrize("mudanca", [
    {"usuario": "ab"}, {"usuario": "joão"}, {"usuario": "com espaco"}, {"usuario": "CHEFE"},
    {"nome": "  "}, {"role": "diretor"}, {"senha": "curta"}, {"senha": "a" * 73},
    {"senha": servico.SENHA_DE_EXEMPLO}, {"telefone": "123"},
])
def test_criar_recusa_dados_invalidos(session, admin, mudanca):
    dados = {"usuario": "novo", "nome": "Novo", "role": "vendedor", "senha": SENHA} | mudanca
    with pytest.raises(servico.ErroUsuario):
        servico.criar_usuario(session, admin.id, **dados)
    assert session.query(Usuarios).count() == 1


@pytest.mark.parametrize("ator", ["vendedor", "admin_inativo", "inexistente", None])
def test_so_admin_ativo_gerencia(session, admin, ator):
    ids = {
        "vendedor": _conta(session, "vend", "vendedor").id,
        "admin_inativo": _conta(session, "antigo", "admin", ativo=False).id,
        "inexistente": 9999,
        None: None,
    }
    ator_id, alvo_id = ids[ator], ids["vendedor"]
    for operacao in (
        lambda: servico.listar(session, ator_id),
        lambda: servico.criar_usuario(session, ator_id, "novo", "Novo", "admin", SENHA),
        lambda: servico.atualizar(session, ator_id, alvo_id, role="admin"),
        lambda: servico.redefinir_senha(session, ator_id, alvo_id, OUTRA),
        lambda: servico.excluir(session, ator_id, alvo_id),
    ):
        with pytest.raises(servico.ErroUsuario, match="Apenas administradores"):
            operacao()
    assert session.get(Usuarios, alvo_id).role == "vendedor"


@pytest.mark.parametrize("com_outro_admin, motivo", [(False, "último"), (True, "própria")])
def test_admin_nao_se_remove(session, admin, com_outro_admin, motivo):
    if com_outro_admin:
        _conta(session, "vice", "admin")
    for operacao in (
        lambda: servico.atualizar(session, admin.id, admin.id, role="vendedor"),
        lambda: servico.atualizar(session, admin.id, admin.id, ativo=False),
        lambda: servico.excluir(session, admin.id, admin.id),
    ):
        with pytest.raises(servico.ErroUsuario, match=motivo):
            operacao()
    session.refresh(admin)
    assert admin.role == "admin" and admin.ativo


def test_admin_pode_rebaixar_outro_e_editar_o_proprio_nome(session, admin):
    vice = _conta(session, "vice", "admin")
    servico.atualizar(session, admin.id, vice.id, role="vendedor", ativo=False)
    assert (vice.role, vice.ativo) == ("vendedor", False)
    servico.atualizar(session, admin.id, admin.id, nome="Chefia", telefone="64912345678")
    assert (admin.nome, admin.telefone) == ("Chefia", "64912345678")
    servico.atualizar(session, admin.id, admin.id, telefone="")
    assert admin.telefone is None and admin.nome == "Chefia"


def test_redefinir_senha_desbloqueia(session, admin):
    conta = _conta(session, "vend", "vendedor")
    _errar(session, "vend", 5)
    servico.redefinir_senha(session, admin.id, conta.id, OUTRA)
    assert servico.autenticar(session, "vend", OUTRA).deve_trocar_senha
    with pytest.raises(servico.ErroUsuario):
        servico.redefinir_senha(session, admin.id, admin.id, OUTRA)


def test_excluir_e_listar_sem_hash(session, admin):
    conta = _conta(session, "vend", "vendedor")
    assert all("senha_hash" not in c for c in servico.listar(session, admin.id))
    servico.excluir(session, admin.id, conta.id)
    assert [c["usuario"] for c in servico.listar(session, admin.id)] == ["chefe"]


def test_trocar_propria_senha(session):
    conta = _conta(session, "vend", "vendedor", trocar=True)
    for atual, nova in [("errada", OUTRA), (SENHA, SENHA), (SENHA, "curta")]:
        with pytest.raises(servico.ErroUsuario):
            servico.trocar_propria_senha(session, conta.id, atual, nova)
    servico.trocar_propria_senha(session, conta.id, SENHA, OUTRA)
    assert not conta.deve_trocar_senha
    assert seguranca.verificar_senha(OUTRA, conta.senha_hash)


def test_conta_compartilhada_nao_troca_a_propria_senha(session):
    conta = _conta(session, "cliente", "cliente")
    with pytest.raises(servico.ErroUsuario, match="administrador"):
        servico.trocar_propria_senha(session, conta.id, SENHA, OUTRA)


# --- PRIMEIRO ADMINISTRADOR ---

@pytest.fixture
def credenciais(monkeypatch):
    monkeypatch.setenv("ADMIN_USUARIO", "Edy")
    monkeypatch.setenv("ADMIN_SENHA", SENHA)


def test_admin_inicial_criado_uma_vez(session, credenciais):
    assert servico.garantir_admin_inicial(session) is None
    assert servico.garantir_admin_inicial(session) is None
    conta = session.query(Usuarios).one()
    assert (conta.usuario, conta.role, conta.deve_trocar_senha) == ("edy", "admin", True)


def test_admin_inicial_ignorado_se_ja_ha_admin(session, admin, credenciais):
    assert servico.garantir_admin_inicial(session) is None
    assert session.query(Usuarios).count() == 1


def test_admin_inicial_sem_credenciais(session):
    assert "configuradas" in servico.garantir_admin_inicial(session)
    assert session.query(Usuarios).count() == 0


def test_admin_inicial_nao_promove_conta_existente(session, credenciais):
    conta = _conta(session, "edy", "vendedor")
    assert "já existe" in servico.garantir_admin_inicial(session)
    assert conta.role == "vendedor"


def test_senha_do_arquivo_de_exemplo_e_recusada(session, monkeypatch):
    texto = (RAIZ / ".streamlit" / "secrets.toml.example").read_text(encoding="utf-8")
    exemplo = tomllib.loads(texto)["admin_inicial"]
    monkeypatch.setenv("ADMIN_USUARIO", exemplo["usuario"])
    monkeypatch.setenv("ADMIN_SENHA", exemplo["senha"])
    assert "exemplo" in servico.garantir_admin_inicial(session)
    assert session.query(Usuarios).count() == 0


# --- TELAS ---

def _abrir():
    app = AppTest.from_file(str(RAIZ / "main.py"), default_timeout=60).run()
    assert not app.exception
    return app


def _botao(app, rotulo):
    return next(b for b in app.button if b.label == rotulo)


def _entrar(app, usuario, senha):
    app.text_input(key="login_usuario").input(usuario)
    app.text_input(key="login_senha").input(senha)
    _botao(app, "Entrar no Sistema").click().run()
    assert not app.exception
    return app


def _abas(app):
    return {aba.label for aba in app.tabs}


def _logado(app):
    return bool(app.session_state["auth"])


def test_tela_sem_admin_mostra_instrucoes(session):
    app = _abrir()
    assert "Configuração pendente" in app.warning[0].value
    assert "[admin_inicial]" in app.code[0].value


def test_tela_senha_errada(session, admin):
    app = _entrar(_abrir(), "chefe", "errada")
    assert app.error[0].value == servico.MSG_LOGIN_INVALIDO
    assert not _logado(app) and not app.tabs


def test_fluxo_do_primeiro_admin(session, credenciais):
    app = _entrar(_abrir(), "edy", SENHA)
    assert _logado(app) and not app.tabs  # preso na troca de senha

    app.text_input(key="troca_atual_obrigatoria").input(SENHA)
    app.text_input(key="troca_nova_obrigatoria").input(OUTRA)
    app.text_input(key="troca_confirma_obrigatoria").input(OUTRA)
    _botao(app, "Salvar nova senha").click().run()
    assert not app.exception
    assert NOMES_ABAS["usuarios"] in _abas(app)

    app.selectbox(key="novo_role_0").select("financeiro").run()
    app.text_input(key="novo_nome_0").input("Maria")
    app.text_input(key="novo_usuario_0").input("maria")
    app.text_input(key="novo_senha_0").input(SENHA)
    app.text_input(key="novo_confirma_0").input(SENHA)
    _botao(app, "Criar usuário").click().run()
    assert not app.exception
    assert any("maria" in aviso.value for aviso in app.success)
    conta = session.query(Usuarios).filter_by(usuario="maria").one()
    assert (conta.role, conta.deve_trocar_senha) == ("financeiro", True)


@pytest.mark.parametrize("role", ["financeiro", "vendedor", "cliente", "parceiro"])
def test_outros_perfis_nao_veem_a_aba_usuarios(session, admin, role):
    _conta(session, "pessoa", role)
    app = _entrar(_abrir(), "pessoa", SENHA)
    assert app.tabs and NOMES_ABAS["usuarios"] not in _abas(app)
    tem_troca = any(b.label == "Salvar nova senha" for b in app.button)
    assert tem_troca is (role in ("financeiro", "vendedor"))


@pytest.mark.parametrize("acao", [
    lambda s, a, c: servico.atualizar(s, a, c, ativo=False),
    lambda s, a, c: servico.excluir(s, a, c),
    lambda s, a, c: servico.redefinir_senha(s, a, c, OUTRA),
])
def test_sessao_aberta_e_encerrada(session, admin, acao):
    conta = _conta(session, "pessoa", "parceiro")
    app = _entrar(_abrir(), "pessoa", SENHA)
    assert _logado(app)
    acao(session, admin.id, conta.id)
    app.run()
    assert not app.exception and not _logado(app) and not app.tabs


def test_mudanca_de_perfil_vale_na_sessao_aberta(session, admin):
    conta = _conta(session, "pessoa", "parceiro")
    app = _entrar(_abrir(), "pessoa", SENHA)
    servico.atualizar(session, admin.id, conta.id, role="cliente")
    app.run()
    assert app.session_state["role"] == "cliente" and NOMES_ABAS["loja"] in _abas(app)


def test_encerrar_sessao_limpa_tudo(session, admin):
    app = _entrar(_abrir(), "chefe", SENHA)
    app.session_state["carrinho_qualquer"] = [1]
    _botao(app, "🚪 Encerrar Sessão").click().run()
    assert not app.exception and not _logado(app)
    assert "carrinho_qualquer" not in app.session_state and "user_id" not in app.session_state


def test_tela_edita_redefine_e_exclui(session, admin):
    alvo = _conta(session, "pessoa", "vendedor").id
    app = _entrar(_abrir(), "chefe", SENHA)
    app.selectbox(key="usuarios_escolhido").select(alvo).run()

    app.text_input(key=f"editar_telefone_{alvo}_0").input("(64) 91234-5678")
    _botao(app, "Salvar alterações").click().run()
    app.text_input(key=f"redefinir_senha_{alvo}_1").input(OUTRA)
    app.text_input(key=f"redefinir_confirma_{alvo}_1").input(OUTRA)
    _botao(app, "Redefinir senha").click().run()
    assert not app.exception
    with get_session() as outra:
        conta = outra.get(Usuarios, alvo)
        assert conta.telefone == "64912345678"
        assert seguranca.verificar_senha(OUTRA, conta.senha_hash)

    app.text_input(key=f"excluir_confirma_{alvo}_2").input("errado")
    _botao(app, "Excluir usuário").click().run()
    with get_session() as outra:
        assert outra.get(Usuarios, alvo) is not None
    app.text_input(key=f"excluir_confirma_{alvo}_2").input("pessoa")
    _botao(app, "Excluir usuário").click().run()
    assert not app.exception
    with get_session() as outra:
        assert outra.get(Usuarios, alvo) is None
