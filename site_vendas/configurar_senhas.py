# -*- coding: utf-8 -*-
"""Pede as senhas novas, guarda só os hashes e copia o texto dos Secrets.

Use pelo `trocar-senhas.ps1`, na raiz do projeto. As senhas não aparecem na
tela e não são gravadas em lugar nenhum.
"""
import re
import subprocess
from getpass import getpass
from pathlib import Path

from core.seguranca import gerar_hash, validar_forca_senha

ARQUIVO = Path(__file__).resolve().parent / ".streamlit" / "secrets.toml"
CONTAS = ("financeiro", "vendedor", "cliente", "parceiro")
SECOES = ("admin_inicial", "contas_iniciais")


def pedir_senha(usuario, opcional=False):
    """Repete até a senha ser aceita. Retorna o hash, ou None se for pulada."""
    while True:
        senha = getpass(f"Senha nova de '{usuario}'{' (Enter para pular)' if opcional else ''}: ")
        if not senha and opcional:
            return None
        valida, motivo = validar_forca_senha(senha, usuario)
        if not valida:
            print(f"  {motivo}")
        elif getpass("  Repita a senha: ") != senha:
            print("  As senhas não são iguais. Tente de novo.")
        else:
            return gerar_hash(senha)


def pedir_admin():
    while True:
        usuario = input("Usuário do administrador [edy]: ").strip().lower() or "edy"
        if re.fullmatch(r"[a-z0-9._-]{3,30}", usuario) and usuario not in CONTAS:
            return usuario
        print("  Use de 3 a 30 letras sem acento, números, ponto, hífen ou _.")


def montar_texto(admin, hash_admin, contas):
    linhas = ["[admin_inicial]", f'usuario = "{admin}"', f'senha_hash = "{hash_admin}"', "", "[contas_iniciais]"]
    linhas += [f'{conta} = "{h}"' for conta, h in contas.items() if h]
    return "\n".join(linhas) + "\n"


def juntar(atual, novo):
    """Troca só as nossas seções; o resto do secrets.toml fica como está."""
    mantidas, manter = [], True
    for linha in atual.splitlines():
        secao = re.match(r"\s*\[\s*([^\]]+?)\s*\]", linha)
        if secao:
            manter = secao.group(1) not in SECOES
        if manter:
            mantidas.append(linha)
    resto = "\n".join(mantidas).strip()
    return f"{resto}\n\n{novo}" if resto else novo


def main():
    print("As senhas não aparecem enquanto você digita. Não reutilize as antigas.\n")
    admin = pedir_admin()
    hash_admin = pedir_senha(admin)
    texto = montar_texto(admin, hash_admin, {c: pedir_senha(c, opcional=True) for c in CONTAS})

    atual = ARQUIVO.read_text(encoding="utf-8-sig") if ARQUIVO.exists() else ""
    ARQUIVO.parent.mkdir(exist_ok=True)
    ARQUIVO.write_text(juntar(atual, texto), encoding="utf-8")
    print(f"\nHashes salvos em {ARQUIVO} (fora do Git).")
    try:
        subprocess.run(["clip"], input=texto, text=True, encoding="ascii", check=True)
        print("O texto já foi COPIADO. No Streamlit Cloud: Settings > Secrets, cole abaixo de [database] e salve.")
    except (OSError, subprocess.CalledProcessError):
        print(f"Copie este texto para Settings > Secrets, abaixo de [database]:\n\n{texto}")
    print("Se já existir [admin_inicial] ou [contas_iniciais] lá, substitua em vez de repetir.")


if __name__ == "__main__":
    main()
