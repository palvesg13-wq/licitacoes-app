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
/* abas como botões */
.stTabs [role="tablist"] {gap: .45rem; border: none !important; box-shadow: none !important; flex-wrap: wrap;}
.stTabs [role="tab"] {background: #fff; border: 1px solid #D5D9E6 !important; border-radius: 999px;
    padding: .45rem 1.1rem !important; height: auto; box-shadow: 0 1px 2px rgba(17,24,39,.08); cursor: pointer;
    transition: all .15s;}
.stTabs [role="tab"]:hover {border-color: #4F46E5 !important; color: #4F46E5; transform: translateY(-1px);
    box-shadow: 0 4px 10px -4px rgba(79,70,229,.45);}
.stTabs [role="tab"][aria-selected="true"] {background: #4F46E5; color: #fff !important; border-color: #4F46E5 !important;
    box-shadow: 0 6px 16px -6px rgba(79,70,229,.7);}
.stTabs [role="tab"][aria-selected="true"] p {color: #fff !important;}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"],
.stTabs [data-testid="stTabsHighlight"] {display: none !important;}
/* botões */
[data-testid^="stBaseButton-secondary"], [data-testid^="stBaseLinkButton-secondary"],
[data-testid="stDownloadButton"] button {background: #fff !important; border: 1.5px solid #C7CBE0 !important;
    color: #3730A3 !important; font-weight: 600; box-shadow: 0 2px 4px -1px rgba(17,24,39,.12);
    transition: all .15s;}
[data-testid^="stBaseButton-secondary"]:hover, [data-testid^="stBaseLinkButton-secondary"]:hover,
[data-testid="stDownloadButton"] button:hover {border-color: #4F46E5 !important; background: #EEF0FF !important;
    transform: translateY(-1px); box-shadow: 0 6px 14px -6px rgba(79,70,229,.55);}
[data-testid^="stBaseButton-primary"], [data-testid^="stBaseLinkButton-primary"] {
    background: linear-gradient(120deg, #4F46E5, #7C3AED) !important; border: none !important; color: #fff !important;
    font-weight: 600; box-shadow: 0 6px 16px -6px rgba(79,70,229,.75); transition: all .15s;}
[data-testid^="stBaseButton-primary"]:hover, [data-testid^="stBaseLinkButton-primary"]:hover {
    transform: translateY(-1px); filter: brightness(1.08);}
section[data-testid="stSidebar"] [data-testid^="stBaseButton-secondary"] {background: #1F2937 !important;
    color: #E5E7EB !important; border-color: #4B5563 !important;}
section[data-testid="stSidebar"] [data-testid^="stBaseButton-secondary"]:hover {background: #374151 !important;}
/* seções que abrem e fecham */
[data-testid="stExpander"] details summary {background: #fff; border-radius: .8rem; cursor: pointer;
    transition: background .15s;}
[data-testid="stExpander"] details summary:hover {background: #EEF0FF; color: #3730A3;}
section[data-testid="stSidebar"] [data-testid="stExpander"] details summary {background: #1F2937;}
/* links de texto viram botõezinhos */
[data-testid="stMarkdownContainer"] a {display: inline-block; padding: .1rem .55rem; margin: .1rem .1rem;
    border-radius: 999px; background: #EEF0FF; color: #3730A3 !important; border: 1px solid #C7CBE0;
    text-decoration: none !important; font-weight: 500; transition: all .15s;}
[data-testid="stMarkdownContainer"] a:hover {background: #4F46E5; color: #fff !important; border-color: #4F46E5;}
[data-testid="stMarkdownContainer"] h1 a, [data-testid="stMarkdownContainer"] h2 a,
[data-testid="stMarkdownContainer"] h3 a, [data-testid="stMarkdownContainer"] h4 a {display: none;}
/* cartões */
[data-testid="stVerticalBlockBorderWrapper"] {background: #fff; transition: box-shadow .15s, transform .15s;}
[data-testid="stVerticalBlockBorderWrapper"]:hover {box-shadow: 0 8px 24px -14px rgba(17,24,39,.35);}
[data-testid="stMetric"] {background: #fff; border: 1px solid #E3E6EF; border-radius: .9rem; padding: .7rem .9rem;}
section[data-testid="stSidebar"] [data-testid="stMetric"] {background: #1F2937; border-color: #374151;}
[data-testid="stMetricLabel"] p {font-size: .8rem; color: #6B7280;}
[data-testid="stMetricValue"] {font-size: 1.45rem !important;}
[data-testid="stMetricValue"] > div {overflow: visible; white-space: normal;}
/* etiquetas */
.pill {display: inline-block; padding: .12rem .6rem; border-radius: 999px; font-size: .78rem; font-weight: 600;
       margin-right: .35rem; white-space: nowrap;}
.muted {color: #6B7280; font-size: .85rem;}
.card-title {font-weight: 600; font-size: 1rem; margin: .25rem 0 .1rem 0;}
.big {font-size: 1.35rem; font-weight: 700;}
.big .pill {font-size: 1rem; padding: .3rem .9rem;}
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
