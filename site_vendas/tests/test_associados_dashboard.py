# -*- coding: utf-8 -*-
"""Testes de utilidades, sócios/parceiros, dashboard e dos scripts de planilha."""
import datetime
import importlib.util
from io import BytesIO
from pathlib import Path

import pandas as pd
import pytest
from PIL import Image
from sqlalchemy.exc import OperationalError
from streamlit.testing.v1 import AppTest

from core import utils
from core.database import Associados, Parceiros, Vendas
from paginas import associados, dashboard

CPF_A = "52998224725"
CPF_B = "11144477735"
AUTOMACAO = Path(__file__).resolve().parent.parent.parent / "automacao_mensagens"


# --- Apoio ---

class Upload(BytesIO):
    """Imita o UploadedFile do Streamlit (nome + getbuffer)."""
    def __init__(self, nome, conteudo):
        super().__init__(conteudo)
        self.name = nome


def _imagem(formato="PNG", tamanho=(4, 4)):
    saida = BytesIO()
    Image.new("RGB", tamanho, "blue").save(saida, formato)
    return saida.getvalue()


def _socio(nome="ANA SILVA", cpf=CPF_A, status="Ativo", dias=0, **extra):
    ativacao = None if dias is None else datetime.datetime.now() - datetime.timedelta(days=dias)
    return Associados(nome=nome, codigo_unico=cpf, status=status, telefone="64912345678",
                      data_ativacao=ativacao, **extra)


def _pagina(modulo, funcao):
    import importlib
    getattr(importlib.import_module(modulo), funcao)()


def _abrir(role, modulo="paginas.associados", funcao="render_associados"):
    at = AppTest.from_function(_pagina, kwargs={"modulo": modulo, "funcao": funcao}, default_timeout=30)
    at.session_state["role"] = role
    at.run()
    assert not at.exception, at.exception
    return at


def _botao(at, rotulo):
    return next(b for b in at.button if b.label == rotulo)


def _campo(at, rotulo):
    return next(c for c in at.text_input if c.label == rotulo)


def _textos(elementos):
    return " ".join(str(e.value) for e in elementos)


# --- core/utils.py ---

@pytest.mark.parametrize("cpf, esperado", [
    ("529.982.247-25", (True, CPF_A)),
    (CPF_B, (True, CPF_B)),
    ("52998224724", (False, "52998224724")),
    ("11111111111", (False, "11111111111")),
    ("123", (False, "123")),
    ("abc", (False, "")),
    ("", (False, "")),
    (None, (False, "")),
])
def test_validar_cpf(cpf, esperado):
    assert utils.validar_cpf(cpf) == esperado


@pytest.mark.parametrize("telefone, esperado", [
    ("(64) 91234-5678", (True, "64912345678")),
    ("6412345678", (False, "6412345678")),
    ("", (False, "")),
    (None, (False, "")),
])
def test_validar_telefone(telefone, esperado):
    assert utils.validar_telefone(telefone) == esperado


def test_format_currency():
    assert utils.format_currency(1234.5) == "R$ 1.234,50"
    assert utils.format_currency(None) == "R$ 0,00"
    assert utils.format_currency(float("nan")) == "R$ 0,00"


@pytest.fixture
def pasta_imagens(tmp_path, monkeypatch):
    pasta = tmp_path / "imagens"
    monkeypatch.setattr(utils, "IMAGENS_DIR", pasta)
    monkeypatch.setattr(associados, "IMAGENS_DIR", pasta)
    return pasta


def test_salvar_imagem_nao_sai_da_pasta_nem_sobrescreve(pasta_imagens):
    nomes = {utils.salvar_imagem(Upload(n, _imagem()), "parceiros")
             for n in ("../../main.png", "..\\..\\main.png", "main.png")}
    assert len(nomes) == 3
    assert all(n.startswith("main-") and n.endswith(".png") for n in nomes)
    assert {p.name for p in pasta_imagens.rglob("*") if p.is_file()} == nomes
    assert {p.name for p in (pasta_imagens / "parceiros").iterdir()} == nomes


def test_salvar_imagem_usa_a_extensao_do_conteudo(pasta_imagens):
    assert utils.salvar_imagem(Upload("Ação.png", _imagem("JPEG")), "produtos").endswith(".jpg")


def test_salvar_imagem_sem_arquivo():
    assert utils.salvar_imagem(None, "produtos") is None


@pytest.mark.parametrize("nome, conteudo", [
    ("virus.exe", _imagem()),
    ("sem_extensao", _imagem()),
    ("falsa.png", b"<script>alert(1)</script>"),
    ("vazia.png", b""),
    ("cortada.png", _imagem(tamanho=(200, 200))[:-60]),
    ("gif.png", _imagem("GIF")),
    ("grande.png", b"0" * (utils.TAMANHO_MAX_IMAGEM_MB * 1024 * 1024 + 1)),
])
def test_salvar_imagem_recusa_arquivo_invalido(pasta_imagens, nome, conteudo):
    with pytest.raises(ValueError):
        utils.salvar_imagem(Upload(nome, conteudo), "produtos")
    assert not pasta_imagens.exists()


def test_salvar_imagem_recusa_subpasta_perigosa(pasta_imagens):
    with pytest.raises(ValueError):
        utils.salvar_imagem(Upload("a.png", _imagem()), "../fora")


# --- Expiração e busca de sócios ---

def test_expiracao(session):
    session.add_all([
        _socio("VENCIDO", "1", dias=31), _socio("RECENTE", "2", dias=29), _socio("ANTIGO", "3", dias=None),
    ])
    session.commit()
    associados.atualizar_expiracao_socios(session)
    situacao = {x.nome: (x.status, x.data_ativacao is None) for x in session.query(Associados)}
    assert situacao == {"VENCIDO": ("Inativo", True), "RECENTE": ("Ativo", False), "ANTIGO": ("Ativo", True)}


def test_expiracao_registra_a_falha_no_log(session, monkeypatch, caplog):
    session.add(_socio(dias=31))
    session.commit()

    def falhar():
        raise OperationalError("update", {}, Exception("banco fora"))
    monkeypatch.setattr(session, "commit", falhar)
    associados.atualizar_expiracao_socios(session)
    assert "expiração dos sócios" in caplog.text


def test_busca_de_socios(session):
    session.add_all([_socio("JOAO SILVA", CPF_A), _socio("JOAO SOUZA", CPF_B)])
    session.commit()
    assert [x.nome for x in associados.buscar_socios(session, nome="joão")] == ["JOAO SILVA", "JOAO SOUZA"]
    assert [x.nome for x in associados.buscar_socios(session, cpf="111.444.777-35", nome="x")] == ["JOAO SOUZA"]
    assert associados.buscar_socios(session, nome="%") == []
    assert associados.buscar_socios(session, cpf="abc") == []


def test_card_escapa_html(pasta_imagens):
    card = associados.html_card_parceiro("<script>x</script>", "a\n\n<img src=x>", "../../main.py")
    assert "<script>" not in card and "<img" not in card
    assert "\n" not in card


# --- Página de associados ---

def test_associados_por_perfil(session):
    session.add_all([_socio(), Parceiros(nome="PIZZARIA", vantagem="10%")])
    session.commit()
    # perfil: (verifica CPF, altera status, vê a lista, cadastra)
    esperado = {
        "admin": (True, True, True, True),
        "financeiro": (False, True, True, False),
        "parceiro": (True, False, False, False),
        "cliente": (False, False, False, False),
    }
    for role, permissoes in esperado.items():
        at = _abrir(role)
        campos = {c.label for c in at.text_input}
        visto = ("Digite o CPF" in campos, associados.so["BUSCA_CPF"] in campos,
                 len(at.dataframe) == 1, associados.so["LABEL_CPF"] in campos)
        assert visto == permissoes, role
        assert "PIZZARIA" in _textos(at.markdown), role


def test_associados_bloqueia_outros_perfis(session):
    session.add(Parceiros(nome="PIZZARIA", vantagem="10%"))
    session.commit()
    for role in ("vendedor", None):
        at = _abrir(role)
        assert "Acesso restrito" in _textos(at.error)
        assert not at.markdown


def test_parceiro_verifica_cpf(session):
    session.add_all([_socio(), _socio("BIA", CPF_B, status="Inativo", dias=None)])
    session.commit()
    at = _abrir("parceiro")

    def verificar(cpf):
        _campo(at, "Digite o CPF").set_value(cpf)
        _botao(at, "Verificar Status").click().run()
        assert not at.exception

    verificar(CPF_A)
    assert "ANA SILVA" in _textos(at.success) and CPF_A not in _textos(at.success)
    verificar(CPF_B)
    assert "INATIVO" in _textos(at.warning)
    verificar("123")
    assert "inválido" in _textos(at.error)
    verificar("39053344705")
    assert "não encontrado" in _textos(at.error)


def test_admin_cadastra_socio_e_recusa_repetido(session):
    at = _abrir("admin")
    for esperado in ("success", "error"):
        _campo(at, associados.so["LABEL_NOME"]).set_value("José da Silva")
        _campo(at, associados.so["LABEL_TEL"]).set_value("64912345678")
        _campo(at, associados.so["LABEL_CPF"]).set_value(CPF_A)
        _botao(at, associados.so["BOTAO_SALVAR"]).click().run()
        assert not at.exception
        assert getattr(at, esperado)
    assert [x.nome for x in session.query(Associados)] == ["JOSE DA SILVA"]


def test_admin_nao_repete_nome_ao_editar_parceiro(session):
    session.add_all([Parceiros(nome="A", vantagem="x"), Parceiros(nome="B", vantagem="y")])
    session.commit()
    at = _abrir("admin")
    [c for c in at.text_input if c.label == "Nome da Empresa"][1].set_value("a")
    [b for b in at.button if b.label == "💾 Salvar Alterações"][1].click().run()
    assert not at.exception
    assert "Já existe um parceiro" in _textos(at.error)
    assert {p.nome for p in session.query(Parceiros)} == {"A", "B"}


def test_admin_exclui_parceiro(session):
    session.add(Parceiros(nome="A", vantagem="x"))
    session.commit()
    at = _abrir("admin")
    _botao(at, "🗑️ Excluir Parceiro").click().run()
    assert not at.exception
    assert session.query(Parceiros).count() == 0


def test_busca_com_varios_nomes_exige_escolha(session):
    session.add_all([_socio("JOAO SILVA", CPF_A), _socio("JOAO SOUZA", CPF_B)])
    session.commit()
    at = _abrir("financeiro")
    _campo(at, associados.so["BUSCA_NOME"]).set_value("joao").run()
    assert "Confirmar Alteração" not in {b.label for b in at.button}

    souza = session.query(Associados).filter_by(codigo_unico=CPF_B).one().id
    at.selectbox(key="escolha_status_socio").set_value(souza).run()
    at.selectbox(key=f"novo_status_{souza}_Ativo").set_value("Inativo")
    _botao(at, "Confirmar Alteração").click().run()
    assert not at.exception
    session.expire_all()
    assert {x.nome: x.status for x in session.query(Associados)} == {
        "JOAO SILVA": "Ativo", "JOAO SOUZA": "Inativo"}


def test_acao_confere_o_perfil_no_clique(session):
    session.add(_socio())
    session.commit()
    at = _abrir("financeiro")
    _campo(at, associados.so["BUSCA_CPF"]).set_value(CPF_A).run()
    at.session_state["role"] = "cliente"
    _botao(at, "Confirmar Alteração").click().run()
    assert not at.exception
    assert not at.success


# --- Dashboard ---

def _venda(produto, qtd, valor, lucro, data, status="Pago"):
    return Vendas(nome_prod=produto, qtd_vendida=qtd, preco_venda_total=valor, lucro=lucro,
                  data=data, status_pagamento=status)


def _abrir_dashboard(role="admin"):
    return _abrir(role, "paginas.dashboard", "render_dashboard")


def test_dashboard_sem_vendas(session):
    at = _abrir_dashboard("financeiro")
    metricas = {m.label: m.value for m in at.metric}
    assert metricas["💰 Faturamento Bruto"] == "R$ 0,00"
    assert metricas["📦 Pedidos Totais"] == "0"


def test_dashboard_com_vendas(session):
    session.add_all([
        _venda("CANECA", 5, 100.0, 40.0, datetime.datetime(2026, 1, 31, 10)),
        _venda("CAMISA", 1, 60.0, 20.0, datetime.datetime(2026, 2, 1, 9), "Pago 50%"),
        _venda("CAMISA", 1, 60.0, 20.0, datetime.datetime(2026, 2, 1, 22), "Pagamento Pendente"),
        _venda(None, None, None, None, datetime.datetime(2026, 2, 2), None),
        _socio(), _socio("VENCIDO", CPF_B, dias=40),
    ])
    session.commit()
    at = _abrir_dashboard()
    metricas = {m.label: m.value for m in at.metric}
    assert metricas["💰 Faturamento Bruto"] == "R$ 220,00"
    assert metricas["✅ Valor Recebido"] == "R$ 130,00"
    assert metricas["⏳ Valor a Receber"] == "R$ 90,00"
    assert metricas["📈 Lucro Líquido"] == "R$ 80,00"
    assert metricas["📦 Pedidos Totais"] == "4"
    assert metricas["🦁 Sócios Ativos"] == "1 atletas"
    assert list(at.dataframe[0].value["Atleta"]) == ["VENCIDO"]


def test_dashboard_bloqueia_outros_perfis(session):
    for role in ("vendedor", "cliente", "parceiro"):
        at = _abrir_dashboard(role)
        assert "Acesso restrito" in _textos(at.error)
        assert not at.metric


def test_agrupamentos_do_dashboard():
    df = pd.DataFrame({
        "nome_prod": ["CAMISA", "CAMISA", "CANECA"], "qtd_vendida": [1, 1, 5],
        "preco_venda_total": [10.0, 20.0, 30.0],
        "data": pd.to_datetime(["2026-02-01 08:00", "2026-02-01 20:00", "2026-01-31 00:00"]),
    })
    dias = dashboard.faturamento_por_dia(df)
    assert list(dias["Dia"].dt.day) == [31, 1]
    assert list(dias["Valor"]) == [30.0, 30.0]
    assert list(dashboard.ranking_produtos(df)["Produto"]) == ["CANECA", "CAMISA"]


def test_csv_sem_formulas():
    csv = dashboard.gerar_csv(pd.DataFrame({"Atleta": ["=1+1", " @x", "ANA"], "n": [-1, 2, 3]})).decode("utf-8-sig")
    assert csv.splitlines() == ["Atleta,n", "'=1+1,-1", "' @x,2", "ANA,3"]


# --- automacao_mensagens ---

def _script(nome):
    spec = importlib.util.spec_from_file_location(nome, AUTOMACAO / f"{nome}.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _formulario():
    return pd.DataFrame({
        "Nome Completo": ["Pessoa Um", "Pessoa Dois"],
        "Telefone para Contato (WhatsApp)": [64912345678.0, None],
        "Kit  Camisa": ["1 unidade", None],
        "Camisa": ["P", "M"],
        "Calça": ["G", None],
        "Top": [None, "1 unidade"],
        "Nome referente à camisa": ["UM", None],
        "Numero referente à camisa": [7.0, None],
        "Forma de pagamento preferida:": ["PIX", "PIX"],
        "Gestao": ["nao", "sim"],
    })


def test_planilha_e_mensagens():
    df = _script("limpar_tabela").processar(_formulario())
    assert list(df["Pedidos"]) == ["Kit, Camisa, Calça", "Camisa, Top"]
    assert df.loc[0, "Telefone"] == "(64) 91234-5678"
    assert df.loc[0, "Tamanhos"] == {"camisa": ["P"], "calça": ["G"], "top": []}
    assert list(df["Qtd Kits"]) == [1, 0]

    df["Tamanhos"] = df["Tamanhos"].astype(str)  # como volta do Excel
    telefones, mensagens = _script("funcoes").gerar_mensagens(df)
    assert telefones[0] == "64912345678"
    assert "R$ 165.00" in mensagens[0]
    assert "R$ 100.00" in mensagens[1]


def test_envio_recusa_telefone_vazio():
    with pytest.raises(ValueError):
        _script("funcoes").enviar_mensagem("", "oi")
