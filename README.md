# ⚡ Frenética — Sistema de Gestão e Vendas

Ferramentas da **Associação Atlética Acadêmica Thiago Jabur Bittar (Frenética)**, da UFCAT:

| Pasta | O que é |
|---|---|
| [`site_vendas/`](site_vendas/README.md) | Portal web (Streamlit): loja, vendas, estoque, sócios, parceiros, mensagens, usuários e dashboard |
| [`automacao_mensagens/`](#-automação-de-mensagens) | Scripts que rodam no computador da atlética e enviam mensagens pelo WhatsApp Desktop |

```text
Frenetica/
├── README.md
├── site_vendas/
│   ├── main.py              # Entrada do portal
│   ├── core/                # Banco, login, permissões, regras e textos
│   ├── paginas/             # Uma página por aba
│   ├── tests/               # Testes automatizados
│   └── README.md            # Instalação, senhas, perfis e publicação
└── automacao_mensagens/
    ├── enviar_fila.py       # Envia as mensagens que o portal colocou na fila
    ├── limpar_tabela.py     # Organiza a planilha do Google Forms
    ├── funcoes.py           # Monta as mensagens da planilha e envia em lote
    ├── pedidos_frenetica_final_ficticios.xlsx   # Planilha de exemplo
    └── requirements.txt
```

## 🚀 Começando

Para rodar o portal, siga o [README do site_vendas](site_vendas/README.md). Em resumo:

```bash
git clone https://github.com/edy-py/frenetica.git
cd frenetica/site_vendas
pip install -r requirements.txt
streamlit run main.py
```

Antes do primeiro acesso é preciso [configurar os segredos](site_vendas/README.md#-segredos-e-primeiro-administrador).

## 🤖 Automação de mensagens

Os scripts controlam **teclado e mouse** do computador: não use a máquina durante o envio. Para interromper, leve o
mouse até um canto da tela. É preciso um PC com **Windows** e o **WhatsApp Desktop** conectado na conta da atlética.
O Streamlit Cloud não consegue enviar mensagens sozinho.

### Pedidos feitos no portal: `enviar_fila.py`

Cada pedido grava mensagens numa fila: a confirmação para o cliente (com a chave Pix, quando for o caso) e o aviso
para o vendedor. O caminho normal é enviá-las pela aba **Mensagens** do portal. Este script é opcional e faz o envio
automático:

```bash
cd site_vendas
pip install -r requirements.txt -r ../automacao_mensagens/requirements.txt

python ../automacao_mensagens/enviar_fila.py            # simulação: só mostra quantas estão pendentes
python ../automacao_mensagens/enviar_fila.py --enviar   # envia e continua monitorando (Ctrl+C para parar)
```

Rode **de dentro de `site_vendas/`** e com o `.streamlit/secrets.toml` de produção; sem ele, o script consulta o banco
local, e não os pedidos reais.

### Pedidos do Google Forms: `limpar_tabela.py` e `funcoes.py`

```bash
cd automacao_mensagens
pip install -r requirements.txt
python limpar_tabela.py
```

1. Salve em `automacao_mensagens/` a planilha exportada do Forms, com o nome
   `Formulário de Pedido - Atlética Frenética (respostas).xlsx`.
2. `limpar_tabela.py` padroniza telefones, tamanhos e personalizações e gera `pedidos_frenetica_final.xlsx` na mesma pasta.
3. `funcoes.py` calcula os valores (com preços da gestão e descontos de kit), monta as mensagens e envia:

```python
import pandas as pd
from funcoes import gerar_mensagens, enviar_lote

df = pd.read_excel("pedidos_frenetica_final.xlsx")
telefones, mensagens = gerar_mensagens(df)
print(mensagens[0])  # confira antes de enviar, principalmente o valor total

# enviados, erros = enviar_lote(telefones, mensagens, df)
```

> ⚠️ **As duas planilhas (a do Forms e a gerada) têm dados reais de clientes.** Nunca as envie para o GitHub; guarde-as em
> `dados_reais/`, que o Git ignora, quando terminar.

## 🔒 Segurança

- Senhas, hashes e a URL do banco nunca ficam no código: veja [Segredos](site_vendas/README.md#-segredos-e-primeiro-administrador).
- Antes de cada commit, confira no `git status` se não entrou planilha, banco `.db` ou `secrets.toml`.

## 📧 Contato

- **Autor:** Edílson Alves da Silva (Edy-py) — [GitHub](https://github.com/Edy-py) · [LinkedIn](https://www.linkedin.com/in/edy-py) · `edilsonalvesprofissional@gmail.com`
- **Financeiro / chave Pix:** Alfredo — `freneticaufcat@gmail.com`
- **Instituição:** Universidade Federal de Catalão (UFCAT)
