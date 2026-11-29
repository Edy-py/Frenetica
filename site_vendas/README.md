# 🛒 Site de Vendas — Frenética

Aplicação web desenvolvida em **Python** com **Streamlit** para gerenciamento de vendas, catálogo de produtos, controle de estoque, gestão de associados e visualização de métricas da **Frenética**.

---

## ✨ Funcionalidades

Com base na arquitetura modular do sistema, a aplicação contempla:

- **🔐 Autenticação (`auth.py`):** Controle de acesso e gerenciamento de sessões de usuários/administradores.
- **🛍️ Loja e Compras (`compras.py`):** Vitrine de produtos, seleção de itens e fluxo de realização de pedidos.
- **💰 Gestão de Vendas (`vendas.py`):** Registro, acompanhamento e controle das vendas realizadas.
- **📦 Controle de Estoque (`estoque.py`):** Cadastro, atualização e monitoramento da disponibilidade dos produtos.
- **🤝 Gestão de Associados (`associados.py`):** Cadastro e gerenciamento de associados e benefícios/parceiros.
- **📊 Dashboard (`dashboard.py`):** Painel analítico com indicadores e resumo das operações.
- **⚙️ Centralização de Textos (`strings_config.py`):** Facilita a manutenção e personalização dos textos exibidos na interface.

---

## 📁 Estrutura de Pastas

```text
site_vendas/
├── .streamlit/
│   └── config.toml          # Configurações de tema e comportamento do Streamlit
├── icons/
│   └── icone_aba.png        # Ícone exibido na aba do navegador (favicon)
├── imagens/
│   ├── parceiros/           # Logos e imagens de parceiros (ex: LOGOFNC.png)
│   └── produtos/            # Fotos dos produtos, logo e banner da loja
├── midia/                   # Arquivos de identidade visual (logo e banner)
├── main.py                  # Ponto de entrada principal da aplicação
├── auth.py                  # Módulo de autenticação e login
├── compras.py               # Módulo de compras e vitrine
├── vendas.py                # Módulo de gerenciamento de vendas
├── estoque.py               # Módulo de controle de estoque
├── associados.py            # Módulo de gestão de associados
├── dashboard.py             # Painel de métricas e gráficos
├── database.py              # Conexão e operações com o banco de dados
├── data_manager.py          # Camada de manipulação e tratamento de dados
├── strings_config.py        # Constantes e textos configuráveis da interface
├── utils.py                 # Funções utilitárias compartilhadas
├── requirements.txt         # Lista de dependências Python do projeto
├── site_vendas.md           # Documentação auxiliar do módulo
└── README.md                # Este arquivo
```

---

## 🚀 Pré-requisitos

Antes de começar, certifique-se de ter instalado em sua máquina:

- [Python 3.9+](https://www.python.org/downloads/)
- `pip` (gerenciador de pacotes do Python)
- [Git](https://git-scm.com/) (opcional, para clonar o repositório)

---

## 🔧 Instalação e Execução

1. **Clone o repositório** (caso ainda não tenha feito):
   ```bash
   git clone https://github.com/edy-py/frenetica.git
   ```

2. **Acesse a pasta `site_vendas`:**
   ```bash
   cd frenetica/site_vendas
   ```

3. **Crie e ative um ambiente virtual (recomendado):**
   - **Windows:**
     ```bash
     python -m venv venv
     venv\Scripts\activate
     ```
   - **Linux / macOS:**
     ```bash
     python3 -m venv venv
     source venv/bin/activate
     ```

4. **Instale as dependências:**
   ```bash
   pip install -r requirements.txt
   ```

5. **Execute a aplicação:**
   ```bash
   streamlit run main.py
   ```

Após executar o comando, a aplicação será aberta automaticamente no seu navegador padrão (geralmente em `http://localhost:8501`).

---

## ⚙️ Configurações e Personalização

- **Aparência e Tema:** Edite o arquivo `.streamlit/config.toml` para ajustar cores, fontes e configurações do servidor Streamlit.
- **Textos da Interface:** Altere títulos, mensagens e rótulos diretamente em `strings_config.py`.
- **Banco de Dados e Segredos:** Caso utilize credenciais externas ou variáveis sensíveis em `database.py` ou `auth.py`, configure-as no arquivo `.streamlit/secrets.toml` (certifique-se de mantê-lo listado no `.gitignore` para não expor senhas).
- **Novas Imagens:**
  - Adicione fotos de novos itens em `imagens/produtos/`.
  - Adicione logos de parceiros em `imagens/parceiros/`.

---

## 📝 Licença

Este projeto pertence ao repositório **edy-py/frenetica**. Consulte o responsável pelo projeto para informações sobre uso e distribuição.
