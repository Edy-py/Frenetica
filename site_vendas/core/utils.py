# -*- coding: utf-8 -*-

# """
# Sistema de Gestão e Vendas - Frenética (A.A.A.T.J.B.)
# Desenvolvido por: Edílson Alves da Silva (Edy-py)
# Contato: edilsonalvesprofissional@gmail.com
# © 2026 - Todos os direitos reservados.
# """

import base64
import os
import re
import unicodedata
import uuid
from io import BytesIO
from pathlib import Path

from PIL import Image

from core.config import IMAGENS_DIR

TAMANHO_MAX_IMAGEM_MB = 5
PIXELS_MAX_IMAGEM = 40_000_000
EXTENSOES_IMAGEM = {".png", ".jpg", ".jpeg", ".webp"}
# Formato real do conteúdo -> extensão gravada em disco
FORMATOS_IMAGEM = {"PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp"}

def format_currency(value):
    """Converte um float para string no formato R$ 1.234,56"""
    try:
        if value is None or value != value:  # None ou NaN
            return "R$ 0,00"
        return f"R$ {value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except Exception:
        return "R$ 0,00"

def format_telefone(telefone):
    """Formata um número de telefone para o padrão (XX) XXXXX-XXXX"""
    if not telefone or not isinstance(telefone, str):
        return ""
    digits = ''.join(filter(str.isdigit, telefone))
    if len(digits) == 11:
        return f"({digits[:2]}) {digits[2:7]}-{digits[7:]}"
    elif len(digits) == 10:
        return f"({digits[:2]}) {digits[2:6]}-{digits[6:]}"
    else:
        return telefone 

def clean_text(text):
    """Remove acentos, espaços extras e converte para maiúsculas (Padronização para o Banco)"""
    if not text or not isinstance(text, str):
        return ""
    try:
        nfkd_form = unicodedata.normalize('NFKD', text)
        text_normalized = "".join([c for c in nfkd_form if not unicodedata.combining(c)])
        return text_normalized.upper().strip()
    except Exception:
        return text.upper().strip()

def _formato_da_imagem(conteudo):
    """Abre o conteúdo como imagem e devolve o formato real, ou lança ValueError."""
    try:
        with Image.open(BytesIO(conteudo), formats=list(FORMATOS_IMAGEM)) as img:
            if img.width * img.height > PIXELS_MAX_IMAGEM:
                raise ValueError("A imagem tem dimensões grandes demais. Reduza e tente de novo.")
            img.load()  # decodifica tudo: pega arquivo truncado ou corrompido
            return img.format
    except (OSError, SyntaxError, Image.DecompressionBombError) as erro:
        raise ValueError("O arquivo enviado não é uma imagem válida.") from erro

def salvar_imagem(upload_file, subpasta):
    """Valida e salva o upload em imagens/{subpasta}; retorna o nome do arquivo gravado.

    O nome é sempre novo, então um envio nunca sobrescreve a imagem de outro.
    Lança ValueError, com mensagem pronta para o usuário, se o arquivo for recusado.
    """
    if upload_file is None:
        return None
    if Path(subpasta).name != subpasta or subpasta in ("", ".", ".."):
        raise ValueError("Pasta de imagens inválida.")

    nome_original = Path(str(upload_file.name).replace("\\", "/"))
    if nome_original.suffix.lower() not in EXTENSOES_IMAGEM:
        raise ValueError("Formato não aceito. Envie uma imagem PNG, JPG ou WEBP.")

    conteudo = bytes(upload_file.getbuffer())
    if len(conteudo) > TAMANHO_MAX_IMAGEM_MB * 1024 * 1024:
        raise ValueError(f"A imagem deve ter no máximo {TAMANHO_MAX_IMAGEM_MB} MB.")
    extensao = FORMATOS_IMAGEM[_formato_da_imagem(conteudo)]

    base = re.sub(r"[^a-z0-9]+", "-", clean_text(nome_original.stem).lower()).strip("-")[:40]
    nome_final = f"{base or 'imagem'}-{uuid.uuid4().hex[:12]}{extensao}"

    diretorio = IMAGENS_DIR / subpasta
    diretorio.mkdir(parents=True, exist_ok=True)
    (diretorio / nome_final).write_bytes(conteudo)
    return nome_final

def get_base64_image(image_path):
    """Converte imagem local para Base64 para exibição em HTML (Cards)"""
    try:
        if os.path.exists(image_path):
            with open(image_path, "rb") as img_file:
                return base64.b64encode(img_file.read()).decode()
        return None
    except Exception:
        return None

def validar_telefone(telefone):
    """
    Verifica se o telefone tem 11 dígitos (DDD + 9 + número)
    Exemplo aceito: 64912345678
    """
    # Remove tudo que não for número
    apenas_numeros = re.sub(r'[^0-9]', '', str(telefone or ''))
    
    # Verifica se tem 11 dígitos e se começa com DDD válido (2 dígitos) + o 9
    # Regex: ^[1-9]{2} (DDD) + 9 (prefixo celular) + [0-9]{8} (restante)
    padrao = r'^[1-9]{2}9[0-9]{8}$'
    
    if re.match(padrao, apenas_numeros):
        return True, apenas_numeros
    return False, apenas_numeros

def validar_cpf(cpf):
    """
    Valida e limpa o CPF. Retorna (True, cpf_limpo) ou (False, cpf_limpo).
    """
    # Remove caracteres não numéricos
    cpf = re.sub(r'[^0-9]', '', str(cpf or ''))

    # Verifica se tem 11 dígitos ou se é uma sequência repetida (ex: 111.111.111-11)
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False, cpf

    # Cálculo dos dígitos verificadores
    for i in range(9, 11):
        soma = sum(int(cpf[num]) * ((i + 1) - num) for num in range(i))
        digito = (soma * 10 % 11) % 10
        if digito != int(cpf[i]):
            return False, cpf

    return True, cpf
