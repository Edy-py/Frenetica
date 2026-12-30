# -*- coding: utf-8 -*-
"""Hash e validação de senhas. Nenhuma senha ou hash fica escrito no código."""
import re

import bcrypt

CUSTO_BCRYPT = 12
TAMANHO_MINIMO = 8
PALAVRAS_OBVIAS = ("frenetica", "frenética", "ufcat", "senha", "atletica", "atlética")
TAMANHO_MAXIMO_BYTES = 72  # limite do próprio bcrypt


def gerar_hash(senha):
    """Gera o hash bcrypt. Levanta ValueError se a senha passar de 72 bytes."""
    dados = senha.encode("utf-8")
    if len(dados) > TAMANHO_MAXIMO_BYTES:
        raise ValueError("Senha acima do limite de 72 bytes.")
    return bcrypt.hashpw(dados, bcrypt.gensalt(rounds=CUSTO_BCRYPT)).decode("ascii")


def hash_valido(texto):
    """Confere só o formato de um hash bcrypt."""
    return re.fullmatch(r"\$2[aby]\$\d{2}\$[./A-Za-z0-9]{53}", str(texto or "")) is not None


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
    minuscula, usuario = senha.lower(), usuario.strip().lower()
    if senha.isdigit():
        return False, "A senha não pode ter só números."
    if usuario and usuario in minuscula:
        return False, "A senha não pode conter o nome de usuário."
    if any(palavra in minuscula for palavra in PALAVRAS_OBVIAS):
        return False, "A senha é fácil de adivinhar: evite palavras como 'frenetica', 'ufcat' ou 'senha'."
    return True, ""
