# -*- coding: utf-8 -*-
import tomllib

import pytest
from sqlalchemy import select

import configurar_senhas as cs
from core import usuarios_service as servico
from core.database import Usuarios
from core.seguranca import gerar_hash, validar_forca_senha

SENHA = "Girassol-Azul-42"


@pytest.fixture
def segredos(monkeypatch):
    dados = {}
    monkeypatch.setattr(servico, "ler_segredo",
                        lambda secao, chave, env=None, padrao=None: dados.get(secao, {}).get(chave, padrao))
    return dados


def test_texto_gerado_cria_as_contas_e_permite_entrar(session, segredos):
    h = gerar_hash(SENHA)
    segredos.update(tomllib.loads(cs.montar_texto("edy", h, {"financeiro": h, "cliente": None})))
    assert servico.garantir_admin_inicial(session) is None
    contas = {c.usuario: c.role for c in session.scalars(select(Usuarios))}
    assert contas == {"edy": "admin", "financeiro": "financeiro"}
    assert servico.autenticar(session, "edy", SENHA).deve_trocar_senha is False
    assert servico.autenticar(session, "financeiro", SENHA)


def test_conta_excluida_nao_volta(session, segredos):
    h = gerar_hash(SENHA)
    segredos.update(tomllib.loads(cs.montar_texto("edy", h, {"vendedor": h})))
    servico.garantir_admin_inicial(session)
    contas = {c.usuario: c.id for c in session.scalars(select(Usuarios))}
    servico.excluir(session, contas["edy"], contas["vendedor"])
    servico.garantir_admin_inicial(session)
    assert session.scalars(select(Usuarios.usuario)).all() == ["edy"]


def test_hash_cortado_nao_cria_nada(session, segredos):
    h = gerar_hash(SENHA)
    segredos.update(tomllib.loads(cs.montar_texto("edy", h, {"vendedor": h[:-5]})))
    assert "incompleto" in servico.garantir_admin_inicial(session)
    assert session.scalars(select(Usuarios)).all() == []


def test_juntar_preserva_o_banco_e_nao_repete_secoes():
    antes = '[database]\nurl = "x"\n\n[admin_inicial]\nusuario = "velho"\n\n[outra]\na = 1\n'
    final = tomllib.loads(cs.juntar(antes, cs.montar_texto("edy", "h", {"cliente": "c"})))
    assert final["database"]["url"] == "x" and final["outra"]["a"] == 1
    assert final["admin_inicial"]["usuario"] == "edy"


def test_main_salva_somente_hashes(monkeypatch, tmp_path):
    copiado = {}
    respostas = iter(["12345678", SENHA, SENHA] + [""] * 4)
    monkeypatch.setattr(cs, "ARQUIVO", tmp_path / ".streamlit" / "secrets.toml")
    monkeypatch.setattr("builtins.input", lambda _: "")
    monkeypatch.setattr(cs, "getpass", lambda _: next(respostas))
    monkeypatch.setattr(cs.subprocess, "run", lambda *a, **k: copiado.update(k))
    cs.main()
    gravado = cs.ARQUIVO.read_text(encoding="utf-8")
    assert SENHA not in gravado and gravado == copiado["input"]


@pytest.mark.parametrize("senha", ["12345678", "Frenetica2026", "ufcat-abc-1"])
def test_senhas_obvias_sao_recusadas(senha):
    assert validar_forca_senha(senha)[0] is False


def test_senha_pode_conter_o_usuario():
    assert validar_forca_senha("edy-girassol-42")[0] is True
