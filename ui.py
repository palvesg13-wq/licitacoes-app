"""Visual do app: estilos, cabeçalho e etiquetas."""
from __future__ import annotations

import html

import streamlit as st

CORES = {
    "viável": ("#DCFCE7", "#166534"), "arriscado": ("#FEF3C7", "#92400E"),
    "inviável": ("#FEE2E2", "#991B1B"), "pendente": ("#E5E7EB", "#374151"),
}
ROTULOS = {"viável": "Viável", "arriscado": "Arriscado", "inviável": "Inviável", "pendente": "Falta cotar"}

CSS = """
<style>
.block-container {padding-top: 1.2rem; max-width: 1400px;}
/* cabeçalho */
.hero {background: linear-gradient(120deg, #4F46E5 0%, #7C3AED 55%, #DB2777 120%); color: #fff;
       border-radius: 1.1rem; padding: 1.1rem 1.5rem; margin-bottom: .8rem; display: flex;
       align-items: center; gap: 1rem; box-shadow: 0 10px 30px -12px rgba(79,70,229,.55);}
.hero .logo {font-size: 2rem; background: rgba(255,255,255,.18); border-radius: .9rem; width: 3.2rem;
             height: 3.2rem; display: flex; align-items: center; justify-content: center;}
.hero h1 {color: #fff; font-size: 1.45rem; margin: 0; padding: 0; line-height: 1.2;}
.hero .sub {opacity: .9; font-size: .9rem; margin-top: .15rem;}
.hero .dot {display: inline-block; width: .55rem; height: .55rem; border-radius: 50%; background: #4ADE80;
            margin-right: .35rem; box-shadow: 0 0 0 3px rgba(74,222,128,.25);}
/* abas como pílulas */
.stTabs [data-baseweb="tab-list"] {gap: .35rem; background: #fff; padding: .35rem; border-radius: 999px;
                                   border: 1px solid #E3E6EF; width: fit-content;}
.stTabs [data-baseweb="tab"] {border-radius: 999px; padding: .35rem 1rem; height: auto;}
.stTabs [aria-selected="true"] {background: #EEF0FF;}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] {display: none;}
/* cartões */
[data-testid="stVerticalBlockBorderWrapper"] {background: #fff; transition: box-shadow .15s, transform .15s;}
[data-testid="stVerticalBlockBorderWrapper"]:hover {box-shadow: 0 8px 24px -14px rgba(17,24,39,.35);}
[data-testid="stMetric"] {background: #fff; border: 1px solid #E3E6EF; border-radius: .9rem; padding: .7rem .9rem;}
section[data-testid="stSidebar"] [data-testid="stMetric"] {background: #1F2937; border-color: #374151;}
[data-testid="stMetricLabel"] p {font-size: .8rem; color: #6B7280;}
/* etiquetas */
.pill {display: inline-block; padding: .12rem .6rem; border-radius: 999px; font-size: .78rem; font-weight: 600;
       margin-right: .35rem; white-space: nowrap;}
.muted {color: #6B7280; font-size: .85rem;}
.card-title {font-weight: 600; font-size: 1rem; margin: .25rem 0 .1rem 0;}
.big {font-size: 1.35rem; font-weight: 700;}
</style>
"""


def estilos():
    st.html(CSS)


def cabecalho(subtitulo: str):
    st.html(f"""<div class="hero"><div class="logo">📋</div><div>
<h1>Licita Inteligente</h1>
<div class="sub"><span class="dot"></span>{html.escape(subtitulo)}</div></div></div>""")


def pill(status: str) -> str:
    fundo, texto = CORES.get(status, CORES["pendente"])
    return (f'<span class="pill" style="background:{fundo};color:{texto}">'
            f'{ROTULOS.get(status, status)}</span>')


def etiqueta(texto: str, fundo: str = "#EEF0FF", cor: str = "#3730A3") -> str:
    return f'<span class="pill" style="background:{fundo};color:{cor}">{html.escape(texto)}</span>'
