# 🛒 Portal Frenética — Gestão e Vendas

Aplicação web em **Python + Streamlit** da **Associação Atlética Acadêmica Thiago Jabur Bittar (Frenética)**, da UFCAT.
Reúne a loja, as vendas de balcão, o estoque, os sócios, os parceiros e os indicadores financeiros.

## ✨ Funcionalidades

- **Loja e compras:** vitrine com fotos, tamanhos, personalização e carrinho. Sócio ativo ganha 10% de desconto; kits
  têm preço fixo e não acumulam esse desconto.
- **Vendas:** venda de balcão, histórico de pedidos, status do pagamento e estorno.
- **Estoque:** cadastro e edição de produtos, indicação de quais aceitam personalização, e kits. A quantidade de um kit
  com composição cadastrada vem do item que acaba primeiro: com 10 camisas e 2 canecas, há 2 kits.
- **Associados e parceiros:** cadastro com validação de CPF, ativação por **30 dias**, verificação de CPF pelos
  parceiros e vitrine de benefícios. Sócios antigos, sem data de ativação, não expiram automaticamente.
- **Mensagens:** confirmação do pedido para o cliente e aviso para o vendedor, prontos para enviar pelo WhatsApp.
- **Dashboard:** faturamento, valor recebido e a receber, lucro, evolução por dia, produtos mais vendidos e sócios inativos (com CSV).
- **Usuários:** o administrador cria, edita, desativa e exclui contas e redefine senhas.

## 👥 Perfis de acesso

| Perfil | Abas | Pode fazer |
|---|---|---|
| **Administrador** | Dashboard, Estoque, Vendas, Associados, Compras, Mensagens, Usuários | Tudo, inclusive gerenciar usuários |
| **Financeiro** | Dashboard, Vendas, Associados, Mensagens | Status de pagamento; lista e ativação de sócios |
| **Vendedor** | Estoque (só leitura), Vendas, Mensagens | Registrar vendas e enviar as mensagens |
| **Parceiro** | Parceiros | Verificar CPF de sócio e ver os benefícios |
| **Cliente** | Loja, Parceiros | Comprar e ver os benefícios |

As abas de cada perfil são definidas em `core/permissoes.py`.

## 🔧 Instalação e execução

Requer **Python 3.10 ou mais novo**.

```bash
git clone https://github.com/edy-py/frenetica.git
cd frenetica/site_vendas

python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Linux / macOS

pip install -r requirements.txt
```

Configure os segredos (próxima seção) e inicie o portal **de dentro de `site_vendas/`**, pois o Streamlit procura
`.streamlit/secrets.toml` na pasta em que é iniciado:

```bash
streamlit run main.py
```

Abra `http://localhost:8501` no navegador.

## 🔑 Segredos e primeiro administrador

**Jeito mais fácil (Windows).** Na raiz do projeto, rode no PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\trocar-senhas.ps1
```

1. Digite as senhas novas do administrador e, se quiser, das contas `financeiro`, `vendedor`, `cliente` e `parceiro`.
2. O script salva os hashes em `site_vendas/.streamlit/secrets.toml` e copia o texto para a área de transferência.
3. No Streamlit Cloud, em **Settings > Secrets**, cole o texto abaixo de `[database]` e salve.

As contas são criadas **somente enquanto não houver nenhum administrador ativo**. Depois disso, senhas e contas são
gerenciadas no próprio portal (aba **Usuários** e **Trocar minha senha**), e rodar o script de novo não muda nada lá.

Para configurar à mão, copie `.streamlit/secrets.toml.example` para `.streamlit/secrets.toml`:

| Seção e chave | Variável de ambiente | Uso |
|---|---|---|
| `[database]` `url` | `DATABASE_URL` | Banco PostgreSQL. Sem ela, o portal usa o SQLite local `frenetica_local.db` |
| `[admin_inicial]` `usuario` | `ADMIN_USUARIO` | Login do primeiro administrador |
| `[admin_inicial]` `senha_hash` | `ADMIN_SENHA_HASH` | Hash bcrypt gerado pelo script |
| `[admin_inicial]` `senha` | `ADMIN_SENHA` | Alternativa ao hash: senha provisória, com troca obrigatória no primeiro acesso |
| `[contas_iniciais]` *perfil* | — | Hash da conta de cada perfil (opcional) |

O `secrets.toml` é ignorado pelo Git. **Nunca o envie para o GitHub nem escreva senhas no código.** O banco guarda
apenas o hash bcrypt das senhas.

## ☁️ Publicação no Streamlit Cloud

- Arquivo principal: `site_vendas/main.py`.
- O `secrets.toml` do seu computador não vai para a nuvem. Cole o mesmo conteúdo em **Settings > Secrets** do aplicativo.
- Configure sempre a `url` do banco: sem ela, os dados iriam para um SQLite que some a cada reinício.
- **As imagens enviadas pelo portal ficam num disco temporário** e somem quando o aplicativo reinicia ou é republicado.
  Para manter uma foto, coloque-a em `imagens/produtos/` ou `imagens/parceiros/` e faça o commit
  (o `.gitignore` pode exigir `git add -f`). O nome do arquivo precisa ser o que está gravado no banco.

## 💬 Mensagens de WhatsApp

Todo pedido coloca duas mensagens na fila (tabela `mensagens`):

- **Cliente:** resumo do pedido e instruções de pagamento, com a chave Pix quando essa for a forma escolhida.
- **Vendedor:** aviso da venda, com o pagamento indicado como *a conferir*. Vai para o WhatsApp do usuário que vendeu.
  Esse telefone é opcional no cadastro; sem ele, ou em pedido feito pela loja, o aviso vai para o contato do financeiro.

**O portal não verifica pagamentos.** Confira o comprovante e atualize o status na aba Vendas.

Na aba **Mensagens** (administrador, financeiro e vendedor):

1. Clique em **Abrir no WhatsApp**: a conversa abre com o texto pronto.
2. Envie a mensagem no WhatsApp.
3. Volte e clique em **Marcar como enviada**. O portal não tem como saber sozinho que você enviou.

O envio automático é opcional, feito por um script num PC com Windows, já que o Streamlit Cloud não envia mensagens.
Veja [Automação de mensagens](../README.md#-automação-de-mensagens).

## 🧪 Testes

```bash
pip install pytest openpyxl
python -m pytest tests -q
```

Os testes usam um banco temporário e não leem o seu `secrets.toml`.

## 📁 Estrutura

```text
site_vendas/
├── .streamlit/
│   ├── config.toml             # Tema e servidor
│   └── secrets.toml.example    # Modelo dos segredos (sem valores reais)
├── main.py                     # Entrada: login, cabeçalho e abas
├── core/
│   ├── config.py               # Caminhos e leitura dos segredos
│   ├── database.py             # Tabelas e conexão
│   ├── auth.py                 # Telas de login e troca de senha
│   ├── seguranca.py            # Hash e regras de senha
│   ├── permissoes.py           # Perfis e abas de cada um
│   ├── usuarios_service.py     # Regras das contas
│   ├── estoque_service.py      # Regras de estoque e kits
│   ├── mensagens_service.py    # Textos e fila do WhatsApp
│   ├── data_manager.py         # Consultas em cache
│   ├── strings_config.py       # Textos, cores e contatos da interface
│   ├── estilos.py              # CSS
│   └── utils.py                # Validações, formatação e imagens
├── paginas/                    # Uma por aba: dashboard, estoque, vendas, associados, compras, mensagens, usuarios
├── tests/
├── icons/, midia/              # Identidade visual
├── imagens/                    # Fotos de produtos e logos de parceiros
└── requirements.txt
```

## ⚙️ Personalização

- **Textos, cores, desconto, chave Pix e contato do financeiro:** `core/strings_config.py`
- **Tema do Streamlit:** `.streamlit/config.toml`
- **Imagens enviadas:** PNG, JPG ou WEBP de até 5 MB (`core/utils.py`)

## 👤 Autor

**Edílson Alves da Silva (Edy-py)**, vice-presidente da Atlética Frenética — Gestão 2026 ·
[GitHub](https://github.com/Edy-py) · [LinkedIn](https://www.linkedin.com/in/edy-py)

© 2026 — Todos os direitos reservados.
