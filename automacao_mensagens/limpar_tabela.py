# -*- coding: utf-8 -*-
"""Limpa a planilha de respostas do Google Forms e gera a planilha de pedidos.

Lê e grava sempre na pasta deste script. As duas planilhas contêm dados reais
de clientes: nunca as envie para o GitHub.
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd

PASTA = Path(__file__).resolve().parent
ARQUIVO_ENTRADA = PASTA / "Formulário de Pedido - Atlética Frenética (respostas).xlsx"
ARQUIVO_SAIDA = PASTA / "pedidos_frenetica_final.xlsx"

COLUNA_TELEFONE = "Telefone para Contato (WhatsApp)"


def formatar_tel(t):
    """Formata o telefone como (XX) XXXXX-XXXX; devolve None se não houver dígitos."""
    t = re.sub(r"\.0$", "", str(t))  # números lidos do Excel como float
    t = "".join(filter(str.isdigit, t))
    if not t:
        return None
    if len(t) == 11:
        return f'({t[:2]}) {t[2:7]}-{t[7:]}'
    if len(t) == 10:
        return f'({t[:2]}) {t[2:6]}-{t[6:]}'
    return t


def deixar_colunas_unicas(cols):
    """Numera os nomes repetidos: "camisa", "camisa_1", "camisa_2"..."""
    seen = {}
    out = []
    for c in cols:
        if c in seen:
            seen[c] += 1
            out.append(f"{c}_{seen[c]}")
        else:
            seen[c] = 0
            out.append(c)
    return out


def normalizar_colunas(colunas):
    """Minúsculas, sem espaços sobrando e sem nomes repetidos."""
    limpas = colunas.str.strip().str.lower().str.replace(r'\s+', ' ', regex=True)
    return deixar_colunas_unicas(limpas)


def limpar_lista(valores):
    """Descarta nulos e vazios e remove o termo '1 unidade'."""
    if isinstance(valores, pd.Series):
        valores = valores.tolist()
    if not isinstance(valores, (list, np.ndarray)):
        valores = [valores]

    resultado = []
    for v in valores:
        if np.isscalar(v) and pd.isna(v):
            continue
        v_str = re.sub(r'1\s*unidade', '', str(v).strip(), flags=re.IGNORECASE).strip()
        v_str = v_str.strip(',').strip()
        if v_str != "" and v_str.lower() != "nan":
            resultado.append(v_str)
    return resultado


def listas_por_linha(dados, colunas):
    """Uma lista limpa por linha, juntando as colunas informadas."""
    return pd.Series([limpar_lista(linha) for _, linha in dados[colunas].iterrows()],
                     index=dados.index, dtype=object)


def processar(dados):
    """Transforma as respostas do formulário no DataFrame final de pedidos."""
    dados = dados.copy()
    dados.columns = normalizar_colunas(dados.columns)
    colunas = list(dados.columns)

    def colunas_do_produto(termo):
        return [c for c in colunas if termo in c and "referente" not in c]

    col_kit = colunas_do_produto("kit")
    col_camisa = colunas_do_produto("camisa")
    col_calca = colunas_do_produto("calça")
    col_top = colunas_do_produto("top")

    camisas = listas_por_linha(dados, col_camisa)
    calcas = listas_por_linha(dados, col_calca)
    tops = listas_por_linha(dados, col_top)

    # Vale qualquer resposta preenchida, mesmo que seja só "1 unidade".
    preenchidos = pd.DataFrame({
        "Kit": dados[col_kit].notna().any(axis=1),
        "Camisa": dados[col_camisa].notna().any(axis=1),
        "Calça": dados[col_calca].notna().any(axis=1),
        "Top": dados[col_top].notna().any(axis=1),
    })

    df_final = pd.DataFrame()
    df_final["Cliente"] = dados["nome completo"]
    df_final["Telefone"] = dados[COLUNA_TELEFONE.lower()].apply(formatar_tel)
    df_final["Pedidos"] = [
        ", ".join(produto for produto in preenchidos.columns if linha[produto]) or "Nenhum"
        for _, linha in preenchidos.iterrows()
    ]
    df_final["Tamanhos"] = [
        {"camisa": camisa, "calça": calca, "top": top}
        for camisa, calca, top in zip(camisas, calcas, tops)
    ]
    df_final["Nomes na Camisa"] = listas_por_linha(dados, [c for c in colunas if "nome referente" in c])
    df_final["Números na Camisa"] = listas_por_linha(dados, [c for c in colunas if "numero referente" in c])
    df_final["Forma de Pagamento"] = dados["forma de pagamento preferida:"]
    df_final["Gestao"] = dados["gestao"]
    df_final["Qtd Camisas"] = dados[col_camisa].notna().sum(axis=1)
    df_final["Qtd Kits"] = dados[col_kit].notna().sum(axis=1)
    return df_final


def main():
    if not ARQUIVO_ENTRADA.exists():
        raise SystemExit(f"Planilha de respostas não encontrada: {ARQUIVO_ENTRADA}")
    df_final = processar(pd.read_excel(ARQUIVO_ENTRADA))
    df_final.to_excel(ARQUIVO_SAIDA, index=False)
    print(f"{len(df_final)} pedidos gravados em {ARQUIVO_SAIDA}")


if __name__ == "__main__":
    main()
