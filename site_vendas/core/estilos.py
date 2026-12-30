# -*- coding: utf-8 -*-
"""CSS do portal e da tela de login."""
import streamlit as st

from core import strings_config as s


def aplicar_estilos():
    """Identidade visual comum a todas as telas."""
    st.markdown(f"""
    <style>
        /* Importação de fontes Google Fonts */
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Montserrat:wght@700;800&display=swap');

        :root {{
            --primary: {s.COR_AZUL_MARCA};
            --secondary: {s.COR_AMARELO_MARCA};
            --bg-light: #f4f7f9;
            --white: #ffffff;
            --text-dark: #1e293b;
            --text-muted: #64748b;
        }}

        /* Reset e Tipografia Base */
        .stApp {{
            background-color: var(--bg-light);
            font-family: 'Inter', sans-serif;
        }}

        h1, h2, h3 {{
            font-family: 'Montserrat', sans-serif !important;
            font-weight: 800 !important;
        }}

        /* Banner Frenético Modernizado */
        .banner-wrapper {{
            background: linear-gradient(135deg, #0f172a 0%, var(--primary) 100%);
            padding: 50px 20px;
            border-radius: 24px;
            margin-bottom: 40px;
            box-shadow: 0 20px 40px rgba(0,0,0,0.15);
            text-align: center;
            border-bottom: 8px solid var(--secondary);
            position: relative;
        }}

        .banner-wrapper h1 {{
            color: white !important;
            font-size: 3.5rem !important;
            text-transform: uppercase;
            letter-spacing: -1.5px;
            margin-top: 20px !important;
            text-shadow: 0 4px 12px rgba(0,0,0,0.3);
        }}

        /* --- SISTEMA DE CARDS COM HOVER EXPANSIVO --- */
        .card-parceiro {{
            background: var(--white);
            border-radius: 22px;
            padding: 30px;
            box-shadow: 0 4px 15px rgba(0,0,0,0.05);
            transition: all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275);
            border: 1px solid rgba(0,0,0,0.05);
            display: flex;
            flex-direction: column;
            align-items: center;
            height: 380px; /* Altura padrão alinhada */
            text-align: center;
            overflow: hidden;
            position: relative;
        }}

        /* Efeito ao passar o cursor */
        .card-parceiro:hover {{
            transform: translateY(-10px);
            box-shadow: 0 25px 50px rgba(0,0,0,0.12);
            border-color: var(--secondary);
            height: auto; /* Expande para mostrar todo o conteúdo */
            min-height: 380px;
            z-index: 99;
        }}

        .card-img {{
            width: 110px;
            height: 110px;
            border-radius: 50%;
            object-fit: cover;
            border: 4px solid #f8fafc;
            box-shadow: 0 8px 15px rgba(0,0,0,0.1);
            margin-bottom: 20px;
            transition: transform 0.3s ease;
        }}

        .card-parceiro:hover .card-img {{
            transform: scale(1.08);
            border-color: var(--secondary);
        }}

        .card-title {{
            font-size: 1.4rem !important;
            color: var(--text-dark) !important;
            margin: 10px 0 !important;
            height: 60px;
            display: flex;
            align-items: center;
            justify-content: center;
        }}

        .card-text {{
            font-size: 0.95rem;
            color: var(--text-muted);
            line-height: 1.6;
            /* Limitação inicial de 3 linhas */
            display: -webkit-box;
            -webkit-line-clamp: 3;
            -webkit-box-orient: vertical;
            overflow: hidden;
            transition: all 0.3s ease;
        }}

        /* Expansão do texto no hover */
        .card-parceiro:hover .card-text {{
            -webkit-line-clamp: unset;
            display: block;
            overflow: visible;
            color: #334155;
        }}

        /* Estilização das Tabs (Navegação) */
        .stTabs [data-baseweb="tab-list"] {{
            gap: 12px;
            background-color: transparent;
        }}

        .stTabs [data-baseweb="tab"] {{
            background-color: var(--white) !important;
            border-radius: 12px !important;
            padding: 12px 24px !important;
            color: var(--text-muted) !important;
            font-weight: 600 !important;
            border: 1px solid rgba(0,0,0,0.05) !important;
            transition: 0.3s;
        }}

        .stTabs [aria-selected="true"] {{
            background: var(--primary) !important;
            color: var(--white) !important;
            border: none !important;
            transform: translateY(-2px);
            box-shadow: 0 4px 12px rgba(0,0,0,0.15);
        }}

        /* Botões Estilo Premium */
        div.stButton > button {{
            border-radius: 12px !important;
            padding: 10px 20px !important;
            font-weight: 600 !important;
            border: 2px solid var(--primary) !important;
            transition: all 0.3s ease !important;
        }}

        div.stButton > button:hover {{
            background-color: var(--primary) !important;
            color: white !important;
        }}
    </style>
""", unsafe_allow_html=True)


def aplicar_estilos_login():
    """Cartão de login e selo de perfil da barra lateral."""
    st.markdown(f"""
        <style>
            /* Centralização e Fundo */
            [data-testid="stForm"] {{
                background-color: white;
                padding: 40px;
                border-radius: 20px;
                box-shadow: 0 15px 35px rgba(0,0,0,0.1);
                border: 1px solid #eee;
            }}
            
            /* Título e Subtítulo */
            .login-header {{
                text-align: center;
                margin-bottom: 30px;
            }}
            
            .login-header h2 {{
                color: {s.COR_AZUL_MARCA} !important;
                font-weight: 800 !important;
                margin-bottom: 5px !important;
            }}
            
            /* Estilização dos Inputs */
            .stTextInput input {{
                border-radius: 10px !important;
                height: 45px !important;
            }}
            
            /* Ícone de Nível na Sidebar */
            .role-badge {{
                display: flex;
                align-items: center;
                padding: 10px;
                background-color: {s.COR_AZUL_MARCA};
                color: white;
                border-radius: 10px;
                margin-bottom: 10px;
                font-weight: 600;
                border-left: 5px solid {s.COR_AMARELO_MARCA};
            }}
        </style>
    """, unsafe_allow_html=True)
