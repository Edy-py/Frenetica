# -*- coding: utf-8 -*-
"""Hash e validação de senhas. Nenhuma senha ou hash fica escrito no código."""
import bcrypt

CUSTO_BCRYPT = 12
TAMANHO_MINIMO = 8
TAMANHO_MAXIMO_BYTES = 72  # limite do próprio bcrypt


def gerar_hash(senha):
    """Gera o hash bcrypt. Levanta ValueError se a senha passar de 72 bytes."""
    dados = senha.encode("utf-8")
    if len(dados) > TAMANHO_MAXIMO_BYTES:
        raise ValueError("Senha acima do limite de 72 bytes.")
    return bcrypt.hashpw(dados, bcrypt.gensalt(rounds=CUSTO_BCRYPT)).decode("ascii")


def verificar_senha(senha, hash):
    """Confere a senha. Senha longa demais ou hash corrompido contam como erro."""
    try:
        dados = senha.encode("utf-8")
        if len(dados) > TAMANHO_MAXIMO_BYTES:
            return False
        return bcrypt.checkpw(dados, hash.encode("ascii"))
    except ValueError:
        return False


def validar_forca_senha(senha, usuario=""):
    """Diz se a senha pode ser usada. Retorna (True, "") ou (False, motivo).

    Ponto único para novas regras; `usuario` está aqui para permitir regras
    como "a senha não pode conter o nome de usuário".
    """
    if len(senha) < TAMANHO_MINIMO:
        return False, f"A senha precisa ter pelo menos {TAMANHO_MINIMO} caracteres."
    if len(senha.encode("utf-8")) > TAMANHO_MAXIMO_BYTES:
        return False, "A senha é longa demais (máximo de 72 bytes; acentos contam em dobro)."
    # TODO(human): regras extras (ex.: senha óbvia ou que contém o usuário)
    return True, ""
