"""App de intermediação em licitações municipais (PNCP).

Rodar:  streamlit run app.py
"""
from __future__ import annotations

import html
import os
from datetime import datetime

import pandas as pd
import streamlit as st

import db
import fornecedores as fz
import pncp
from viabilidade import ARRISCADO, INVIAVEL, PENDENTE, ROTULO, VIAVEL, ItemCalc, Parametros, calcular

st.set_page_config(page_title="Licita Inteligente", page_icon="📋", layout="wide")
try:
    import ui
    ui.estilos()
except ImportError:
    ui = None

_faltando = [m for m in ("custos", "triagem", "varredura", "historico", "edital", "acompanhamento", "decisao", "ui",
                         "mercado")
             if not (__import__("pathlib").Path(__file__).parent / f"{m}.py").exists()]
if _faltando:
    st.warning("O app acabou de baixar uma parte da atualização. **Feche o programa e abra de novo** para "
               "terminar.")
    st.stop()
import decisao  # noqa: E402
con = db.conectar()


@st.cache_data
def _municipios():
    return pncp.carregar_municipios()


MUN = _municipios()


def brl(v: float | None) -> str:
    if v is None:
        return "-"
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pct(v: float) -> str:
    return f"{v * 100:.1f}%".replace(".", ",")


def data_br(s: str | None) -> str:
    if not s:
        return "-"
    try:
        return datetime.fromisoformat(s[:19]).strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return s


# ---------------- Configurações ----------------
cfg_padrao = {
    "cidade_centro": "2916401",  # Itapetinga-BA
    "raio_km": 150,
    "interesses": "",
    "dias": 60,
    "so_municipal": True,
    "modalidades": pncp.MODALIDADES_REVENDA,
    "palavras": "",
    "excluir": "obra, engenharia, pavimentacao, construcao, reforma, consultoria, locacao, transporte escolar, show, evento",
    "empresa": "",
    "contato": "",
    "cidade_entrega": "Itapetinga-BA",
    "aliquota": 0.06, "desagio": 0.20, "margem": 0.10, "custo_fixo": 300.0, "meses": 2.0, "juros": 0.02,
    "embalagem": 0.01, "entrega_km": 1.50, "seguranca": 0.05,
    "api_key": "",
    "modelo": "claude-haiku-5-5",
    "limite_mes": 2.0,
    "me_epp": True,
    "capital": 0.0,
}
cfg = {**cfg_padrao, **db.get_config(con, "cfg", {})}
if not cfg.get("raio_v7"):  # versão 7: raio de 150 km enquanto o app está em desenvolvimento
    cfg.update(raio_km=150, raio_v7=True)
    db.set_config(con, "cfg", cfg)
if not cfg.get("custo_v2"):  # versão 6: troca o modelo caro pelo Haiku uma única vez
    cfg.update(modelo="claude-haiku-5-5", custo_v2=True)
    db.set_config(con, "cfg", cfg)
try:
    import custos
    custos.LIMITE_MENSAL = float(cfg["limite_mes"])
except ImportError:
    custos = None

_ult_h = db.get_config(con, "ultima_atualizacao")
_sub = (f"Revenda em licitações · {cfg['raio_km']} km ao redor de "
        f"{MUN.get(cfg['cidade_centro'], MUN['2916401']).nome}")
if _ult_h:
    _sub += f" · lista atualizada em {_ult_h[8:10]}/{_ult_h[5:7]} às {_ult_h[11:16]}"
if ui:
    ui.cabecalho(_sub)
else:
    st.title("📋 Licitações abertas para revenda")
with st.sidebar:
    import atualizador
    st.caption(f"Versão {atualizador.versao_local()} · atualiza sozinho ao abrir. "
               "Seus dados ficam salvos neste computador.")
    if custos:
        st.metric("Gasto com IA neste mês", f"US$ {custos.gasto_mes():.2f}",
                  help=f"Limite: US$ {custos.LIMITE_MENSAL:.2f} (mude em Configurações). Valor estimado pelo app; "
                       "o valor oficial fica em console.anthropic.com, em Usage.")
        _por = custos.gasto_por_tarefa() if hasattr(custos, "gasto_por_tarefa") else {}
        if _por:
            st.caption("Por função: " + " · ".join(f"{t_}: US$ {v_:.2f}" for t_, v_ in
                                                   sorted(_por.items(), key=lambda x: -x[1])))
        with st.expander("Últimos usos da IA"):
            for quando, tarefa, mod, valor in reversed(custos.chamadas_mes()[-15:]):
                st.caption(f"{quando[8:10]}/{quando[5:7]} {quando[11:16]} · {tarefa} · {mod.split('-')[1]} · "
                           f"US$ {valor:.3f}")
    if st.button("⏻ Fechar o programa"):
        st.info("Programa encerrado. Pode fechar esta janela.")
        import threading
        threading.Timer(1.0, lambda: os._exit(0)).start()
aba_painel, aba_busca, aba_analise, aba_me, aba_guia, aba_cfg = st.tabs(
    ["🏠 Painel", "🔎 1. Buscar licitações", "🧮 2. Analisar e cotar", "🏭 Mercado Eletrônico (B2B)",
     "📚 Como funciona", "⚙️ Configurações"])

if not st.session_state.get("auto_varredura"):
    st.session_state["auto_varredura"] = True
    _ult = db.get_config(con, "ultima_atualizacao")
    try:
        import varredura as _v
        if not _ult or (datetime.now() - datetime.fromisoformat(_ult)).total_seconds() > 12 * 3600:
            _v.iniciar(cfg, MUN)
    except ImportError:
        pass

with aba_guia:
    from pathlib import Path as _P
    _g = _P(__file__).parent / "guia.md"
    st.markdown(_g.read_text("utf-8") if _g.exists() else "Guia indisponível: feche e abra o programa.")

with aba_cfg:
    st.subheader("Região")
    c1, c2, c3 = st.columns(3)
    centro_nome = c1.text_input("Cidade base (código IBGE)", cfg["cidade_centro"],
                                help="Itapetinga-BA = 2916401")
    raio = c2.number_input("Raio (km, em linha reta)", 50, 800, int(cfg["raio_km"]), step=25)
    dias = c3.number_input("Propostas encerrando em até (dias)", 5, 180, int(cfg["dias"]))
    if centro_nome in MUN:
        st.caption(f"Base: {MUN[centro_nome].nome}. A distância por estrada costuma ser ~30% maior que em linha reta.")
    else:
        st.error("Código IBGE não encontrado.")

    st.subheader("Sua empresa (vai no pedido de orçamento)")
    c1, c2, c3 = st.columns(3)
    empresa = c1.text_input("Nome da empresa", cfg["empresa"])
    contato = c2.text_input("Seu nome e telefone", cfg["contato"])
    cidade_entrega = c3.text_input("Cidade para cotar o frete", cfg["cidade_entrega"])
    c1, c2 = st.columns(2)
    me_epp = c1.checkbox("Minha empresa é ME ou EPP", cfg["me_epp"],
                         help="Licitações exclusivas para ME/EPP são descartadas se a empresa não for.")
    capital = c2.number_input("Capital disponível para comprar produtos (R$)", 0.0, 10_000_000.0,
                              float(cfg["capital"]), 1000.0,
                              help="Usado no score. 0 = não informado (o app usa faixas padrão).")

    st.subheader("Custos e premissas do cálculo")
    c1, c2, c3 = st.columns(3)
    aliquota = c1.number_input("Imposto sobre a venda (%)", 0.0, 30.0, cfg["aliquota"] * 100, 0.5,
                               help="Simples Nacional, comércio (Anexo I): de 4% a 7,3% nas faixas iniciais.") / 100
    desagio = c2.number_input("Deságio esperado do lance (%)", 0.0, 70.0, cfg["desagio"] * 100, 1.0,
                              help="Em pregão, o preço vencedor costuma ficar abaixo do valor estimado.") / 100
    margem = c3.number_input("Margem mínima de lucro (%)", 0.0, 60.0, cfg["margem"] * 100, 1.0) / 100
    c1, c2, c3 = st.columns(3)
    custo_fixo = c1.number_input("Custo fixo por licitação (R$)", 0.0, 100000.0, float(cfg["custo_fixo"]), 50.0,
                                 help="Certidões, plataforma de pregão, deslocamento, garantia, etc.")
    meses = c2.number_input("Meses até a prefeitura pagar", 0.0, 12.0, float(cfg["meses"]), 0.5)
    juros = c3.number_input("Custo do dinheiro ao mês (%)", 0.0, 10.0, cfg["juros"] * 100, 0.5) / 100
    c1, c2, c3 = st.columns(3)
    embalagem = c1.number_input("Embalagem e despesas operacionais (% da venda)", 0.0, 20.0,
                                cfg["embalagem"] * 100, 0.5) / 100
    entrega_km = c2.number_input("Entrega ao órgão (R$ por km rodado)", 0.0, 20.0, float(cfg["entrega_km"]), 0.1,
                                 help="Multiplicado pela distância por estrada, ida e volta.")
    seguranca = c3.number_input("Margem de segurança (%)", 0.0, 30.0, cfg["seguranca"] * 100, 1.0,
                                help="Se a margem ficar entre a mínima e a mínima + segurança, a oportunidade "
                                     "é classificada como arriscada.") / 100

    st.subheader("Busca de fornecedores com IA (opcional)")
    api_key = st.text_input("Chave da API da Anthropic", cfg["api_key"], type="password",
                            help="Crie em console.anthropic.com. Sem a chave, o app mostra links de busca no Google.")
    if api_key and not api_key.startswith("sk-ant-api"):
        st.warning("Essa chave não parece uma chave de API (deveria começar com sk-ant-api03-). "
                   "Crie uma em console.anthropic.com/settings/keys.")
    c1, c2 = st.columns(2)
    modelo = c1.selectbox("Modelo da IA", list(fz.MODELOS), list(fz.MODELOS).index(cfg["modelo"])
                          if cfg["modelo"] in fz.MODELOS else 0, format_func=fz.MODELOS.get,
                          help="O Haiku custa centavos por uso. Os outros são mais caros.")
    limite_mes = c2.number_input("Limite de gasto com IA por mês (US$)", 0.0, 500.0, float(cfg["limite_mes"]), 0.5,
                                 help="Quando o gasto do mês chegar aqui, o app para de chamar a IA. 0 = sem limite.")

    if st.button("Salvar configurações", type="primary"):
        cfg.update(cidade_centro=centro_nome, raio_km=raio, dias=dias, empresa=empresa, contato=contato,
                   cidade_entrega=cidade_entrega, aliquota=aliquota, desagio=desagio, margem=margem,
                   custo_fixo=custo_fixo, meses=meses, juros=juros, api_key=api_key, modelo=modelo,
                   embalagem=embalagem, entrega_km=entrega_km, seguranca=seguranca, limite_mes=limite_mes,
                   me_epp=me_epp, capital=capital)
        db.set_config(con, "cfg", cfg)
        st.success("Salvo.")

params = Parametros(cfg["aliquota"], cfg["desagio"], cfg["margem"], cfg["custo_fixo"], cfg["meses"], cfg["juros"],
                    cfg["embalagem"], cfg["entrega_km"], cfg["seguranca"])


def itens_escolhidos(lic_id: str, itens: list[dict]) -> list[dict]:
    """Itens marcados para cotar (padrão: todos os materiais)."""
    sel = db.get_config(con, f"sel_{lic_id}")
    mats = [i for i in itens if i.get("materialOuServico") == "M"] or itens
    return [i for i in itens if i["numeroItem"] in set(sel)] if sel is not None else mats


def analisar(lic: dict, escolhidos: list[dict]):
    calc = itens_calc(lic, escolhidos)
    riscos_edital = [f"Edital: {r}" for r in (db.get_config(con, f"edital_{lic['id']}") or {}).get("riscos", [])]
    return calcular(calc, params, distancia_km=lic["distancia_km"], srp=lic["srp"], riscos_extra=riscos_edital)


def itens_calc(lic: dict, escolhidos: list[dict]) -> list[ItemCalc]:
    melhor = db.melhor_orcamento_por_item(con, lic["id"])
    return [ItemCalc(
        numero=i["numeroItem"], descricao=i["descricao"], quantidade=float(i["quantidade"] or 0),
        valor_unit_estimado=float(i.get("valorUnitarioEstimado") or 0),
        custo_unit=melhor.get(i["numeroItem"], {}).get("custo_unit"),
        frete_total=melhor.get(i["numeroItem"], {}).get("frete_total") or 0.0,
        fonte_varejo="(varejo)" in (melhor.get(i["numeroItem"], {}).get("fornecedor") or ""),
        sigiloso=bool(i.get("orcamentoSigiloso")),
    ) for i in escolhidos]


def avaliar_lic(lic: dict, res, escolhidos: list[dict]):
    """Score e recomendação (regras, sem IA)."""
    excl = bool(escolhidos) and all(i.get("tipoBeneficio") == 1 or "exclusiva" in
                                    (i.get("tipoBeneficioNome") or "").lower() for i in escolhidos)
    return decisao.avaliar(res, lic, db.get_config(con, f"edital_{lic['id']}"), me_epp=cfg["me_epp"],
                           capital_disponivel=float(cfg["capital"]), margem_minima=cfg["margem"],
                           margem_seguranca=cfg["seguranca"], exclusiva_me_epp=excl)


def descartes() -> dict:
    return db.get_config(con, "descartes", {})


def pill_rec(rec: str, score: int) -> str:
    fundo, cor = decisao.COR[rec]
    if ui:
        return ui.etiqueta(f"{rec} · {score}/100", fundo, cor)
    return f"**{rec} · {score}/100**"

# ---------------- Mercado Eletrônico (B2B) ----------------
SITUACOES_ME = ["Aberta", "Respondida", "Ganha", "Perdida", "Descartada"]


def _salvar_ops(ops: list[dict]):
    db.set_config(con, "me_ops", ops)


with aba_me:
    import mercado as me
    b2b = {**me.B2B_PADRAO, **db.get_config(con, "me_cfg", {})}
    ops: list[dict] = db.get_config(con, "me_ops", [])
    st.subheader("Cotações de empresas no Mercado Eletrônico")
    st.caption("O Mercado Eletrônico não publica uma lista aberta de cotações: cada empresa compradora convida "
               "os fornecedores, e você só vê as cotações no portal do ME, com o seu login. Por isso esta aba "
               "não busca sozinha. Você traz a cotação para cá (planilha exportada do portal ou digitada) e o app "
               "calcula o lucro, o preço mínimo e a recomendação, com as mesmas regras das licitações e sem gastar IA.")
    st.link_button("Abrir o portal do Mercado Eletrônico", me.PORTAL)

    with st.expander("➕ Trazer uma cotação do ME", expanded=not ops):
        t_imp, t_man = st.tabs(["📥 Importar planilha", "✍️ Digitar à mão"])
        with t_imp:
            st.caption("Aceita a planilha Excel que o portal do ME exporta para responder a cotação (aba "
                       "ME_RfqItems) ou o modelo abaixo, preenchido por você. Uma cotação por número de cotação.")
            st.download_button("📄 Baixar modelo de planilha", me.planilha_modelo(), "modelo-cotacoes-me.xlsx")
            arq = st.file_uploader("Planilha da cotação (.xlsx ou .csv)", type=["xlsx", "csv"], key="me_upload")
            if arq and st.button("Importar", type="primary", key="me_importar"):
                try:
                    novas = me.importar(arq, arq.name)
                except Exception as e:  # noqa: BLE001
                    st.error(f"Não consegui ler a planilha: {e}")
                else:
                    if not novas:
                        st.warning("Nenhum item com descrição e quantidade foi encontrado.")
                    else:
                        _salvar_ops(ops + novas)
                        st.session_state["me_sel"] = novas[0]["id"]
                        st.success(f"{len(novas)} cotação(ões) importada(s), com "
                                   f"{sum(len(o['itens']) for o in novas)} itens.")
                        st.rerun()
        with t_man:
            with st.form("me_nova", clear_on_submit=True):
                c1, c2, c3 = st.columns(3)
                f_cot = c1.text_input("Número da cotação no ME")
                f_comp = c2.text_input("Empresa compradora")
                f_local = c3.text_input("Local de entrega (cidade-UF)")
                c1, c2, c3, c4 = st.columns(4)
                f_data = c1.date_input("Responder até", value=None, format="DD/MM/YYYY")
                f_hora = c2.time_input("Hora", value=datetime.strptime("17:00", "%H:%M").time())
                f_pag = c3.number_input("Prazo de pagamento (dias)", 0, 180, int(b2b["prazo_pag"]), 5)
                f_dist = c4.number_input("Distância até a entrega (km, linha reta)", 0.0, 5000.0, 0.0, 10.0)
                f_link = st.text_input("Link da cotação no portal (opcional)")
                st.caption("Itens: preço de referência = preço estimado pelo comprador, o da última compra, ou o "
                           "preço que você pretende cobrar. Meu custo = quanto você paga ao fornecedor.")
                f_itens = st.data_editor(
                    pd.DataFrame([{"descricao": "", "unidade": "un", "quantidade": 1.0, "preco_ref": None,
                                   "custo_unit": None}]),
                    num_rows="dynamic", hide_index=True, width="stretch", key="me_nova_itens",
                    column_config={
                        "descricao": st.column_config.TextColumn("Descrição", width="large"),
                        "unidade": st.column_config.TextColumn("Unid."),
                        "quantidade": st.column_config.NumberColumn("Quantidade", min_value=0.0),
                        "preco_ref": st.column_config.NumberColumn("Preço de referência (R$)", format="%.2f"),
                        "custo_unit": st.column_config.NumberColumn("Meu custo (R$)", format="%.2f"),
                    })
                if st.form_submit_button("Salvar cotação", type="primary"):
                    its = [r for r in f_itens.to_dict("records") if str(r.get("descricao") or "").strip()
                           and (r.get("quantidade") or 0) > 0]
                    if not its:
                        st.error("Coloque pelo menos um item com descrição e quantidade.")
                    else:
                        op = me.nova_oportunidade(
                            cotacao=f_cot.strip(), comprador=f_comp.strip(), local=f_local.strip(),
                            encerramento=(datetime.combine(f_data, f_hora).isoformat() if f_data else ""),
                            prazo_pag=int(f_pag), distancia_km=float(f_dist), link=f_link.strip())
                        op["itens"] = [{"numero": n, "descricao": str(r["descricao"]).strip(),
                                        "unidade": r.get("unidade") or "un", "quantidade": float(r["quantidade"]),
                                        "preco_ref": me.num(r.get("preco_ref")), "ref_origem": "",
                                        "custo_unit": me.num(r.get("custo_unit")), "frete_total": 0.0,
                                        "fornecedor": ""} for n, r in enumerate(its, 1)]
                        op["titulo"] = op["itens"][0]["descricao"][:60] + (
                            f" e mais {len(its) - 1}" if len(its) > 1 else "")
                        _salvar_ops(ops + [op])
                        st.session_state["me_sel"] = op["id"]
                        st.rerun()

    with st.expander("⚙️ Premissas do B2B"):
        st.caption("Imposto, margem mínima, juros e custo de entrega por km vêm das Configurações. "
                   "Estas valem só para o Mercado Eletrônico.")
        c1, c2, c3 = st.columns(3)
        b_desc = c1.number_input("Desconto esperado sobre o preço de referência (%)", 0.0, 60.0,
                                 b2b["desconto"] * 100, 1.0,
                                 help="Empresas costumam negociar. 0 = vender pelo preço de referência.") / 100
        b_fixo = c2.number_input("Custo fixo por cotação (R$)", 0.0, 10000.0, float(b2b["custo_fixo"]), 10.0)
        b_pag = c3.number_input("Prazo de pagamento padrão (dias)", 0, 180, int(b2b["prazo_pag"]), 5)
        if st.button("Salvar premissas do B2B"):
            b2b.update(desconto=b_desc, custo_fixo=b_fixo, prazo_pag=b_pag)
            db.set_config(con, "me_cfg", b2b)
            st.success("Salvo.")

    def _av_op(op):
        r = me.calcular_op(op, params, b2b)
        return r, me.avaliar(r, op, capital_disponivel=float(cfg["capital"]), margem_minima=cfg["margem"],
                             margem_seguranca=cfg["seguranca"])

    if not ops:
        st.info("Nenhuma cotação do ME ainda. Use **Trazer uma cotação do ME** acima.")
    else:
        mostrar_fechadas = st.toggle("Mostrar respondidas, ganhas, perdidas e descartadas", False, key="me_todas")
        vis = [o for o in ops if mostrar_fechadas or o.get("situacao", "Aberta") == "Aberta"]
        linhas = []
        for o in vis:
            r_, a_ = _av_op(o)
            linhas.append({"id": o["id"], "Recomendação": a_.recomendacao, "Score": a_.score,
                           "Cotação": o.get("cotacao") or "-", "Comprador": o.get("comprador") or "-",
                           "Itens": o.get("titulo") or "", "Responder até": data_br(o.get("encerramento")),
                           "Lucro": brl(r_.lucro) if r_.cotados else "-",
                           "Margem": pct(r_.margem) if r_.cotados else "-", "Situação": o.get("situacao", "Aberta")})
        if linhas:
            df_ops = pd.DataFrame(linhas).sort_values("Score", ascending=False)
            st.dataframe(df_ops.drop(columns="id"), hide_index=True, width="stretch")
        ids = [x["id"] for x in sorted(linhas, key=lambda x: -x["Score"])]
        nomes = {o["id"]: f"{o.get('cotacao') or 's/n'} · {o.get('comprador') or '?'} · {o.get('titulo', '')}"
                 for o in ops}
        if ids:
            if st.session_state.get("me_sel") not in ids:
                st.session_state.pop("me_sel", None)
            sel = st.selectbox("Abrir cotação", ids, format_func=nomes.get, key="me_sel")
            op = next(o for o in ops if o["id"] == sel)

            with st.container(border=True):
                c1, c2, c3 = st.columns(3)
                e_cot = c1.text_input("Cotação", op.get("cotacao", ""), key=f"mc_{sel}")
                e_comp = c2.text_input("Empresa compradora", op.get("comprador", ""), key=f"mb_{sel}")
                e_local = c3.text_input("Local de entrega", op.get("local", ""), key=f"ml_{sel}")
                c1, c2, c3, c4, c5 = st.columns(5)
                try:
                    _enc = datetime.fromisoformat(op["encerramento"][:19]) if op.get("encerramento") else None
                except ValueError:
                    _enc = None
                e_data = c1.date_input("Responder até", _enc.date() if _enc else None, format="DD/MM/YYYY",
                                       key=f"md_{sel}")
                e_hora = c2.time_input("Hora", _enc.time() if _enc else datetime.strptime("17:00", "%H:%M").time(),
                                       key=f"mh_{sel}")
                e_pag = c3.number_input("Pagamento (dias)", 0, 180, int(op.get("prazo_pag") or 0), 5, key=f"mp_{sel}")
                e_dist = c4.number_input("Distância (km)", 0.0, 5000.0, float(op.get("distancia_km") or 0), 10.0,
                                         key=f"mk_{sel}")
                e_sit = c5.selectbox("Situação", SITUACOES_ME, SITUACOES_ME.index(op.get("situacao", "Aberta"))
                                     if op.get("situacao", "Aberta") in SITUACOES_ME else 0, key=f"ms_{sel}")
                e_link = st.text_input("Link no portal do ME", op.get("link", ""), key=f"mlk_{sel}")

                st.markdown("**Itens** (edite o custo, o frete e o fornecedor depois de cotar)")
                df_it = pd.DataFrame(op["itens"], columns=["numero", "descricao", "unidade", "quantidade", "preco_ref",
                                                           "ref_origem", "custo_unit", "frete_total", "fornecedor"])
                ed = st.data_editor(
                    df_it, hide_index=True, width="stretch", num_rows="dynamic", key=f"mi_{sel}",
                    column_config={
                        "numero": st.column_config.NumberColumn("Item", step=1),
                        "descricao": st.column_config.TextColumn("Descrição", width="large"),
                        "unidade": st.column_config.TextColumn("Unid."),
                        "quantidade": st.column_config.NumberColumn("Qtd.", min_value=0.0),
                        "preco_ref": st.column_config.NumberColumn("Preço de referência (R$)", format="%.2f"),
                        "ref_origem": st.column_config.TextColumn("Origem do preço", disabled=True),
                        "custo_unit": st.column_config.NumberColumn("Meu custo (R$)", format="%.2f"),
                        "frete_total": st.column_config.NumberColumn("Frete do fornecedor (R$)", format="%.2f"),
                        "fornecedor": st.column_config.TextColumn("Fornecedor"),
                    })
                b1, b2, _ = st.columns([1, 1, 3])
                if b1.button("💾 Salvar alterações", type="primary", key=f"msv_{sel}"):
                    novos = []
                    for n, r in enumerate(ed.to_dict("records"), 1):
                        if not str(r.get("descricao") or "").strip() or not me.num(r.get("quantidade")):
                            continue
                        novos.append({"numero": int(me.num(r.get("numero")) or n),
                                      "descricao": str(r["descricao"]).strip(), "unidade": r.get("unidade") or "un",
                                      "quantidade": me.num(r["quantidade"]), "preco_ref": me.num(r.get("preco_ref")),
                                      "ref_origem": r.get("ref_origem") or "", "custo_unit": me.num(r.get("custo_unit")),
                                      "frete_total": me.num(r.get("frete_total")) or 0.0,
                                      "fornecedor": r.get("fornecedor") or ""})
                    op.update(cotacao=e_cot.strip(), comprador=e_comp.strip(), local=e_local.strip(),
                              encerramento=datetime.combine(e_data, e_hora).isoformat() if e_data else "",
                              prazo_pag=int(e_pag), distancia_km=float(e_dist), situacao=e_sit, link=e_link.strip(),
                              itens=novos)
                    _salvar_ops(ops)
                    st.success("Salvo.")
                    st.rerun()
                if b2.button("🗑 Apagar cotação", key=f"mdel_{sel}"):
                    _salvar_ops([o for o in ops if o["id"] != sel])
                    st.session_state.pop("me_sel", None)
                    st.rerun()
                if op.get("link"):
                    st.markdown(f"[Abrir esta cotação no portal]({op['link']})")

            res_me, av_me = _av_op(op)
            st.html(f'<div class="big">{pill_rec(av_me.recomendacao, av_me.score)}</div>')
            for m_ in av_me.motivos:
                st.markdown(f"- {m_}")
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Venda prevista", brl(res_me.receita) if res_me.cotados else "-")
            c2.metric("Lucro", brl(res_me.lucro) if res_me.cotados else "-")
            c3.metric("Margem", pct(res_me.margem) if res_me.cotados else "-")
            c4.metric("Dinheiro necessário", brl(res_me.capital) if res_me.cotados else "-")
            st.caption(f"Venda prevista = preço de referência com {pct(b2b['desconto'])} de desconto. "
                       f"Inclui imposto, embalagem, frete, entrega, juros de {op.get('prazo_pag', 0)} dias até "
                       f"receber e custo fixo de {brl(b2b['custo_fixo'])}.")

            st.dataframe(pd.DataFrame([{
                "Item": i.numero, "Descrição": i.descricao, "Qtd.": i.quantidade,
                "Referência": brl(i.teto_unit), "Pode pagar até": brl(i.custo_max_unit),
                "Meu custo": brl(i.custo_unit), "Preço mínimo": brl(i.preco_minimo_unit),
                "Lucro": brl(i.lucro), "Situação": ROTULO[i.status], "Motivo": i.motivo,
            } for i in res_me.itens]), hide_index=True, width="stretch")
            st.caption("**Pode pagar até** = custo máximo por unidade para ainda ter a margem mínima. "
                       "**Preço mínimo** = menor preço que você pode responder no ME sem perder a margem mínima.")

            with st.expander("📊 Como a nota foi calculada"):
                st.dataframe(pd.DataFrame([{"Critério": c_.nome, "Pontos": f"{c_.pontos:g} de {c_.peso}",
                                            "Por quê": c_.explica + (" (provisório)" if c_.estimado else "")}
                                           for c_ in av_me.criterios]), hide_index=True, width="stretch")
            if res_me.riscos:
                with st.expander("⚠️ Riscos"):
                    for r_ in res_me.riscos:
                        st.markdown(f"- {r_}")
            if res_me.cotados:
                with st.expander("📋 Preços para responder no portal"):
                    st.code(me.texto_resposta(op, res_me), language=None)
            with st.expander("🔎 Achar fornecedores e preços (links, sem IA)"):
                for it in op["itens"]:
                    links = {**fz.links_busca(it["descricao"]), **fz.links_varejo(it["descricao"])}
                    st.markdown(f"**{it['numero']}. {it['descricao'][:80]}** · "
                                + " ".join(f"[{k}]({v})" for k, v in links.items()))


# ---------------- Painel ----------------
with aba_painel:
    abertas = [x for x in pncp.filtrar(db.licitacoes(con), so_municipal=cfg["so_municipal"],
                                       modalidades=cfg["modalidades"], palavras=cfg["palavras"],
                                       excluir=cfg["excluir"]) if x["distancia_km"] <= cfg["raio_km"]]
    import triagem as _tr
    abertas, n_dup = _tr.deduplicar(abertas)
    desc = descartes()
    if "vistos" not in st.session_state:   # o que já existia na última vez que o app foi aberto
        st.session_state["vistos"] = set(db.get_config(con, "vistos", []))
        if abertas:
            db.set_config(con, "vistos", [x["id"] for x in abertas])
    novas = [x for x in abertas if x["id"] not in st.session_state["vistos"]] if st.session_state["vistos"] else []
    analisadas = []   # (licitação, resultado, avaliação)
    for lic_p in abertas:
        its = db.itens(con, lic_p["id"])
        if its:
            esc_p = itens_escolhidos(lic_p["id"], its)
            r_p = analisar(lic_p, esc_p)
            analisadas.append((lic_p, r_p, avaliar_lic(lic_p, r_p, esc_p)))
    ativas = [t for t in analisadas if t[0]["id"] not in desc and t[2].recomendacao != decisao.DESCARTAR]
    participar = [t for t in ativas if t[2].recomendacao == decisao.PARTICIPAR]
    k = st.columns(5)
    k[0].metric("Licitações abertas", len(abertas), help=f"{n_dup} republicações repetidas foram escondidas."
                if n_dup else None)
    k[1].metric("Novas", len(novas))
    k[2].metric("Para participar", len(participar))
    k[3].metric("Aguardando análise", len([t for t in ativas if t[2].recomendacao == decisao.ANALISAR]))
    k[4].metric("Lucro potencial", brl(sum(t[1].lucro for t in participar)))
    ult_p = db.get_config(con, "ultima_atualizacao")
    if not ult_p or (datetime.now() - datetime.fromisoformat(ult_p)).total_seconds() > 12 * 3600:
        st.info("A lista de licitações está sendo atualizada em segundo plano (veja a aba 1).")

    _int = [x.strip() for x in cfg["interesses"].split(",") if x.strip()]
    ids_analisadas = {t[0]["id"] for t in analisadas}
    melhores = sorted(((_tr.pontuar(x, _int)[0], x) for x in abertas
                       if x["id"] not in ids_analisadas and x["id"] not in desc),
                      key=lambda t: -t[0])[:5]
    urgentes = [x for x in abertas if (_tr.dias_para_encerrar(x) or 99) < 3]
    col_a, col_b = st.columns(2)
    with col_a.container(border=True):
        st.markdown("**⭐ Melhores ainda não analisadas**")
        for nota, x in melhores:
            st.caption(f"**{nota}** · {x['municipio']} · {x['modalidade']} · {brl(x['valor_estimado'])} · "
                       f"{x['objeto'][:70]}")
        if melhores and st.button("⚡ Pré-analisar essas 5", key="pre5"):
            from concurrent.futures import ThreadPoolExecutor
            cli_p5 = pncp.PNCP()
            with st.spinner("Baixando itens..."):
                with ThreadPoolExecutor(4) as ex:
                    res5 = list(ex.map(lambda t: (t[1]["id"], cli_p5.itens(t[1]["cnpj"], t[1]["ano"],
                                                                           t[1]["sequencial"])), melhores))
            for lid, its in res5:
                if its:
                    db.salvar_itens(con, lid, its)
            st.rerun()
    with col_b.container(border=True):
        st.markdown(f"**⏰ Encerram em menos de 3 dias ({len(urgentes)})**")
        for x in sorted(urgentes, key=lambda y: y["encerramento"] or "")[:6]:
            st.caption(f"{data_br(x['encerramento'])} · {x['municipio']} · {x['modalidade']} · {x['objeto'][:60]}")

    with st.expander("📊 O que a região mais compra (com base nos itens já baixados)"):
        from collections import Counter, defaultdict
        produtos, valor_prod = Counter(), defaultdict(float)
        for x in abertas:
            for it in db.itens(con, x["id"]):
                if it.get("materialOuServico") != "M":
                    continue
                chave_p = pncp.normalizar(fz.termo_curto(it.get("descricao", ""), 3))
                produtos[chave_p] += 1
                valor_prod[chave_p] += float(it.get("valorTotal") or 0)
        compradores = Counter(f"{x['municipio']}-{x['uf']}" for x in abertas)
        c_a, c_b = st.columns(2)
        if produtos:
            c_a.dataframe(pd.DataFrame([{"Produto": k_, "Pedidos": n_, "Valor total": valor_prod[k_]}
                                        for k_, n_ in produtos.most_common(15)]), hide_index=True,
                          column_config={"Valor total": st.column_config.NumberColumn(format="R$ %.0f")})
        else:
            c_a.caption("Baixe itens (Pré-analisar) para ver os produtos.")
        c_b.dataframe(pd.DataFrame([{"Comprador": k_, "Licitações abertas": n_}
                                    for k_, n_ in compradores.most_common(10)]), hide_index=True)
    acomp = db.get_config(con, "acompanhar", [])
    if acomp:
        todas_p = {x["id"]: x for x in db.licitacoes(con)}
        with st.container(border=True):
            h1, h2 = st.columns([4, 1])
            h1.markdown(f"#### 👁 Acompanhamento ({len(acomp)})")
            verificar = h2.button("Verificar novidades")
            try:
                import acompanhamento as ac
            except ImportError:
                ac = None
                st.error("Atualização incompleta: feche e abra o programa de novo.")
            if ac and verificar:
                cli_a = pncp.PNCP()
                with st.spinner("Consultando o PNCP..."):
                    for lid in acomp:
                        if lid not in todas_p:
                            continue
                        lp = todas_p[lid]
                        nums = [i["numeroItem"] for i in itens_escolhidos(lid, db.itens(con, lid))]
                        try:
                            nova = ac.foto(cli_a, lp, nums)
                        except Exception as e:  # noqa: BLE001
                            st.warning(f"{lp['municipio']}: falha ao consultar ({e}).")
                            continue
                        antiga = db.get_config(con, f"foto_{lid}")
                        novidades = ac.comparar(antiga, nova)
                        if novidades:
                            hist_av = db.get_config(con, f"avisos_{lid}", [])
                            db.set_config(con, f"avisos_{lid}",
                                          [[nova["verificado"], n] for n in novidades] + hist_av[:30])
                        db.set_config(con, f"foto_{lid}", nova)
            for lid in acomp:
                if lid not in todas_p:
                    continue
                lp = todas_p[lid]
                f = db.get_config(con, f"foto_{lid}") or {"encerramento": lp["encerramento"]}
                avisos = (ac.avisos_de_prazo(f) if ac else []) + [
                    f"{quando[8:10]}/{quando[5:7]} {quando[11:16]}: {n}"
                    for quando, n in db.get_config(con, f"avisos_{lid}", [])[:5]]
                a, b = st.columns([5, 1])
                a.markdown(f"**{lp['municipio']}-{lp['uf']}** · {f.get('situacao') or lp['modalidade']} · "
                           f"encerra {data_br(f.get('encerramento'))}  \n{lp['objeto'][:120]}"
                           + (f"  \n_verificado em {data_br(f.get('verificado'))}_" if f.get("verificado") else ""))
                for av in avisos:
                    a.warning(av)
                if b.button("Abrir", key=f"abrir_ac_{lid}"):
                    st.session_state["lic_id"] = lid
                    st.success("Aberta na aba **2. Analisar e cotar**.")
    if novas:
        with st.expander(f"🆕 Novas desde a última vez ({len(novas)})"):
            for x in sorted(novas, key=lambda y: -_tr.pontuar(y, _int)[0])[:15]:
                st.caption(f"{x['municipio']} · {x['modalidade']} · {brl(x['valor_estimado'])} · "
                           f"encerra {data_br(x['encerramento'])} · {x['objeto'][:90]}")
    st.markdown("#### 🎯 Oportunidades analisadas")
    if not ativas:
        st.info("Nenhuma oportunidade analisada ainda. Use **⚡ Pré-analisar** acima ou abra uma licitação na aba 1.")
    ordem_rec = {decisao.PARTICIPAR: 0, decisao.ANALISAR: 1, decisao.DESCARTAR: 2}
    for lic_p, r, av in sorted(ativas, key=lambda t: (ordem_rec[t[2].recomendacao], -t[2].score)):
        with st.container(border=True):
            a, b, c = st.columns([5, 3, 1.4])
            num = f"{lic_p.get('sequencial')}/{lic_p.get('ano')}"
            a.markdown(f"{pill_rec(av.recomendacao, av.score)}"
                       f"{ui.etiqueta(lic_p['modalidade'] or '') if ui else ''}"
                       f"<span class='muted'>📍 {lic_p['municipio']}-{lic_p['uf']} · nº {num} · abertura "
                       f"{data_br(lic_p.get('abertura'))} · encerra {data_br(lic_p['encerramento'])}</span>"
                       f"<div class='card-title'>{html.escape(lic_p['objeto'][:160])}</div>"
                       f"<span class='muted'>{html.escape(lic_p.get('orgao') or '')}</span>",
                       unsafe_allow_html=True)
            a.caption("→ " + " · ".join(av.motivos[:2]))
            com_preco = len(r.cotados)
            b.markdown(f"<span class='muted'>Itens: {len(r.itens)} ({com_preco} com preço)<br>"
                       f"Valor estimado: {brl(lic_p['valor_estimado'])}<br>"
                       f"Custo de aquisição: {brl(r.custo_produtos) if com_preco else '-'}<br>"
                       f"Lucro: <b>{brl(r.lucro) if com_preco else '-'}</b>"
                       f"{f' ({pct(r.margem)})' if com_preco else ''}</span>", unsafe_allow_html=True)
            if c.button("Abrir", key=f"abrir_{lic_p['id']}"):
                st.session_state["lic_id"] = lic_p["id"]
                st.success("Aberta na aba **2. Analisar e cotar**.")
            if c.button("Descartar", key=f"desc_{lic_p['id']}", help="Some do Painel. Dá para restaurar."):
                desc[lic_p["id"]] = {"motivo": "Descartada por você", "data": datetime.now().isoformat()[:16]}
                db.set_config(con, "descartes", desc)
                st.rerun()
    auto_desc = [t for t in analisadas if t[0]["id"] not in desc and t[2].recomendacao == decisao.DESCARTAR]
    man_desc = [t for t in analisadas if t[0]["id"] in desc] + [
        (x, None, None) for x in abertas if x["id"] in desc and x["id"] not in ids_analisadas]
    if auto_desc or man_desc:
        with st.expander(f"🗑 Descartadas ({len(auto_desc) + len(man_desc)}) e motivos"):
            for lic_p, r, av in auto_desc:
                st.caption(f"**Pelo app** · {lic_p['municipio']} · {lic_p['objeto'][:80]} → {'; '.join(av.motivos)}")
            for lic_p, r, av in man_desc:
                d1, d2 = st.columns([6, 1])
                d1.caption(f"**{desc[lic_p['id']]['motivo']}** ({desc[lic_p['id']]['data'][8:10]}/"
                           f"{desc[lic_p['id']]['data'][5:7]}) · {lic_p['municipio']} · {lic_p['objeto'][:80]}")
                if d2.button("Restaurar", key=f"rest_{lic_p['id']}"):
                    desc.pop(lic_p["id"], None)
                    db.set_config(con, "descartes", desc)
                    st.rerun()

# ---------------- Busca ----------------
with aba_busca:
    centro = MUN.get(cfg["cidade_centro"], MUN["2916401"])
    no_raio = pncp.municipios_no_raio(MUN, centro, cfg["raio_km"])
    ufs = pncp.ufs_no_raio(MUN, no_raio)
    st.caption(f"{len(no_raio)} municípios até {cfg['raio_km']} km de {centro.nome} ({', '.join(ufs)}).")

    st.caption("O PNCP é lento (até 30 s por consulta). Com 150 km, a atualização leva de 2 a 6 minutos; "
               "depois os filtros funcionam na hora, com os dados salvos.")
    try:
        import varredura
    except ImportError:
        varredura = None
    if varredura:
        if st.button("🔄 Atualizar licitações do PNCP", type="primary", disabled=varredura.ESTADO["rodando"]):
            varredura.iniciar(cfg, MUN)

        @st.fragment(run_every=2)
        def _progresso_varredura():
            e = varredura.ESTADO
            if e["rodando"]:
                st.progress(e["progresso"], f"Atualizando em segundo plano: {e['texto']} · "
                                            f"{e['achadas']} achadas. Pode usar o app enquanto isso.")
            elif e["fim"] and st.session_state.get("varredura_vista") != e["fim"]:
                st.session_state["varredura_vista"] = e["fim"]
                st.rerun(scope="app")
            elif e["fim"]:
                (st.warning if e["erro"] else st.success)(e["erro"] or e["texto"])

        _progresso_varredura()

    ult = db.get_config(con, "ultima_atualizacao")
    if ult:
        st.caption(f"Última atualização: {data_br(ult)}.")

    import triagem
    with st.container(border=True):
        c1, c2, c3 = st.columns([2, 2, 2])
        tipo = c1.radio("Mostrar", ["Todas", "Só dispensas", "Só pregões"], horizontal=True)
        prazo_max = c2.slider("Encerra em até (dias)", 1, int(cfg["dias"]), int(cfg["dias"]))
        valor_max = c3.select_slider("Valor estimado até", [10_000, 50_000, 80_000, 150_000, 500_000, 1_000_000, 10**12],
                                     10**12, format_func=lambda v: "sem limite" if v >= 10**12 else brl(v))
        c1, c2, c3 = st.columns([2, 2, 1])
        interesses = c1.text_input("Produtos de interesse (sobem na lista)", cfg["interesses"],
                                   placeholder="ex.: limpeza, papelaria, informatica, uniforme")
        excluir = c2.text_input("Excluir objetos com estas palavras", cfg["excluir"])
        so_mun = c3.checkbox("Só prefeituras/municipais", cfg["so_municipal"])
        palavras = st.text_input("Só objetos com estas palavras (opcional)", cfg["palavras"])
        if (interesses, excluir, palavras, so_mun) != (cfg["interesses"], cfg["excluir"], cfg["palavras"],
                                                         cfg["so_municipal"]):
            cfg.update(interesses=interesses, excluir=excluir, palavras=palavras, so_municipal=so_mun)
            db.set_config(con, "cfg", cfg)
    mods = {"Todas": cfg["modalidades"], "Só dispensas": [8], "Só pregões": [6, 7]}[tipo]
    regs = [r for r in pncp.filtrar(db.licitacoes(con), so_municipal=so_mun, modalidades=mods,
                                    palavras=palavras, excluir=excluir)
            if r["distancia_km"] <= cfg["raio_km"] and (r["valor_estimado"] or 0) <= valor_max]
    regs, n_dup_b = triagem.deduplicar(regs)
    lista_int = [x.strip() for x in interesses.split(",") if x.strip()]
    linhas = []
    for r in regs:
        dias_r = triagem.dias_para_encerrar(r)
        if dias_r is not None and dias_r > prazo_max:
            continue
        nota, motivos = triagem.pontuar(r, lista_int)
        linhas.append({"Nota": nota, "Encerra em (dias)": dias_r, "Município": f"{r['municipio']}-{r['uf']}",
                       "Km": r["distancia_km"], "Modalidade": r["modalidade"], "Plataforma": triagem.plataforma(r),
                       "Valor estimado": r["valor_estimado"], "Objeto": r["objeto"][:200],
                       "Por quê": "; ".join(motivos), "Itens": "✓" if db.itens(con, r["id"]) else "",
                       "PNCP": r["link_pncp"], "id": r["id"]})
    if not linhas:
        st.info("Nenhuma licitação salva com esses filtros. Clique em Atualizar.")
    else:
        df = pd.DataFrame(linhas).sort_values(["Nota", "Encerra em (dias)"], ascending=[False, True])
        a1, a2 = st.columns([3, 2])
        a1.write(f"**{len(df)} licitações**, das melhores para as piores. Clique numa linha para abrir."
                 + (f" ({n_dup_b} republicações repetidas escondidas.)" if n_dup_b else ""))
        if a2.button("⚡ Pré-analisar as 10 melhores", help="Baixa os itens das 10 primeiras da lista para o "
                     "Painel já mostrar o custo máximo de cada uma. Não usa IA."):
            from concurrent.futures import ThreadPoolExecutor
            alvo = [x for x in df["id"].tolist()[:10] if not db.itens(con, x)]
            todas_d = {x["id"]: x for x in regs}
            cli_p = pncp.PNCP()

            def _carregar(lid):
                lp = todas_d[lid]
                return lid, cli_p.itens(lp["cnpj"], lp["ano"], lp["sequencial"])

            with st.spinner(f"Baixando itens de {len(alvo)} licitações..."):
                with ThreadPoolExecutor(4) as ex:
                    for lid, its in ex.map(_carregar, alvo):
                        if its:
                            db.salvar_itens(con, lid, its)
            st.success("Pronto. Veja o Painel.")
            st.rerun()
        sel = st.dataframe(
            df.drop(columns=["id"]), hide_index=True, width="stretch", on_select="rerun",
            selection_mode="single-row",
            column_config={"Nota": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d"),
                           "Valor estimado": st.column_config.NumberColumn(format="R$ %.0f"),
                           "Encerra em (dias)": st.column_config.NumberColumn(format="%.1f"),
                           "PNCP": st.column_config.LinkColumn(display_text="abrir")},
        )
        if sel.selection.rows:
            st.session_state["lic_id"] = df.iloc[sel.selection.rows[0]]["id"]
            st.success("Selecionada. Abra a aba **2. Analisar e cotar**.")

# ---------------- Análise ----------------
with aba_analise:
    lic_id = st.session_state.get("lic_id")
    todas = {r["id"]: r for r in db.licitacoes(con)}
    if not lic_id or lic_id not in todas:
        st.info("Selecione uma licitação na aba 1.")
        st.stop()
    lic = todas[lic_id]
    st.subheader(f"{lic['municipio']}-{lic['uf']} · {lic['modalidade']}")
    acomp = db.get_config(con, "acompanhar", [])
    marcado = st.toggle("👁 Acompanhar esta licitação (prazos, documentos novos e resultado)", lic_id in acomp,
                        key=f"acomp_{lic_id}")
    if marcado != (lic_id in acomp):
        acomp = [x for x in acomp if x != lic_id] + ([lic_id] if marcado else [])
        db.set_config(con, "acompanhar", acomp)
    st.write(lic["objeto"])
    st.caption(f"Encerra: {data_br(lic['encerramento'])} · Valor estimado: {brl(lic['valor_estimado'])} · "
               f"{lic['distancia_km']} km · {'Registro de preços' if lic['srp'] else 'Compra direta'}")
    st.markdown(f"[Abrir no PNCP]({lic['link_pncp']})"
                + (f" · [Sistema de origem](https://{lic['link_origem'].removeprefix('https://')})" if lic["link_origem"] else ""))

    itens = db.itens(con, lic_id)
    c1, c2 = st.columns(2)
    if c1.button("Carregar itens e documentos" if not itens else "Recarregar itens e documentos"):
        cli = pncp.PNCP()
        with st.spinner("Buscando itens no PNCP..."):
            itens = cli.itens(lic["cnpj"], lic["ano"], lic["sequencial"])
            db.salvar_itens(con, lic_id, itens)
            st.session_state[f"arq_{lic_id}"] = cli.arquivos(lic["cnpj"], lic["ano"], lic["sequencial"])
    arquivos = st.session_state.get(f"arq_{lic_id}") or db.get_config(con, f"arq_{lic_id}") or []
    if st.session_state.get(f"arq_{lic_id}"):
        db.set_config(con, f"arq_{lic_id}", st.session_state[f"arq_{lic_id}"])
    for a in arquivos:
        st.markdown(f"- 📄 [{a.get('titulo')}]({a.get('url')}) ({a.get('tipoDocumentoNome')})")

    leitura = db.get_config(con, f"edital_{lic_id}")
    if arquivos and st.button("🤖 Ler o edital com IA" if not leitura else "🤖 Ler o edital de novo",
                              help="Com o Haiku, custa por volta de US$ 0,01 por edital."):
        chave = cfg["api_key"] or os.environ.get("ANTHROPIC_API_KEY")
        if not chave:
            st.error("Coloque a chave da API da Anthropic em Configurações.")
        else:
            try:
                import edital
                doc = edital.escolher_edital(arquivos)
                with st.spinner(f"Lendo {doc.get('titulo')} (1 a 3 minutos)..."):
                    leitura = edital.ler_edital(edital.baixar_pdf(doc["url"]), api_key=chave, modelo=cfg["modelo"])
                db.set_config(con, f"edital_{lic_id}", leitura)
            except ImportError:
                st.error("Atualização incompleta: feche e abra o programa de novo.")
            except Exception as e:  # noqa: BLE001
                st.error(f"Não consegui ler o edital: {e}")
    if leitura:
        with st.expander("📑 Resumo do edital (lido pela IA, confira no documento)", expanded=True):
            st.write(leitura.get("resumo", ""))
            campos = [("Sessão de disputa", "data_sessao"), ("Plataforma", "plataforma"),
                      ("Prazo de entrega", "prazo_entrega"), ("Local de entrega", "local_entrega"),
                      ("Pagamento", "forma_pagamento"), ("Validade da proposta", "validade_proposta"),
                      ("ME/EPP", "exclusivo_me_epp"), ("Garantia", "garantia"),
                      ("Critério de julgamento", "criterio_julgamento"), ("Multas e sanções", "multas"),
                      ("Restrições de participação", "restricoes_participacao")]
            if leitura.get("impeditivos"):
                st.error("**🚫 Pode impedir sua participação**\n" +
                         "\n".join(f"- {r}" for r in leitura["impeditivos"]))
            st.markdown("\n".join(f"- **{rot}:** {leitura.get(k)}" for rot, k in campos if leitura.get(k)))
            if leitura.get("riscos"):
                st.markdown("**⚠️ Riscos para quem revende**\n" + "\n".join(f"- {r}" for r in leitura["riscos"]))
            if leitura.get("habilitacao"):
                st.markdown("**Documentos de habilitação**\n" + "\n".join(f"- {h}" for h in leitura["habilitacao"]))
            for rot, k in (("Qualificação técnica", "qualificacao_tecnica"),
                           ("Qualificação econômico-financeira", "qualificacao_economica")):
                if leitura.get(k):
                    st.markdown(f"**{rot}**\n" + "\n".join(f"- {h}" for h in leitura[k]))
            if leitura.get("exige_amostra"):
                st.markdown("- **Amostra:** o edital pede amostra ou prova de conceito.")
            if leitura.get("_paginas"):
                st.caption(f"Para economizar, a IA leu {leitura['_paginas']} páginas (as que tratam de itens, "
                           "habilitação, prazos, pagamento e sanções).")
            if leitura.get("pontos_atencao"):
                st.markdown("**Atenção**\n" + "\n".join(f"- {h}" for h in leitura["pontos_atencao"]))
    espec = {it["numero"]: it for it in (leitura or {}).get("itens", [])}
    if not itens:
        st.stop()

    so_material = st.checkbox("Mostrar só materiais (esconder serviços)", True)
    vis = [i for i in itens if not so_material or i.get("materialOuServico") == "M"]
    st.markdown("**Itens** (marque os que quer cotar)")
    sel_atual = {i["numeroItem"] for i in itens_escolhidos(lic_id, itens)}
    df_it = pd.DataFrame([{
        "Cotar": i["numeroItem"] in sel_atual, "Nº": i["numeroItem"], "Descrição": i["descricao"], "Qtd": i["quantidade"],
        "Un": i.get("unidadeMedida"), "Teto unit.": i.get("valorUnitarioEstimado"),
        "Total": i.get("valorTotal"), "Benefício": i.get("tipoBeneficioNome"),
        **({"Especificação do edital": (espec.get(i["numeroItem"]) or {}).get("especificacao", "")
            + (" · Amostra" if (espec.get(i["numeroItem"]) or {}).get("exige_amostra") else "")} if espec else {}),
    } for i in vis])
    df_ed = st.data_editor(df_it, hide_index=True, width="stretch", disabled=list(df_it.columns[1:]),
                           column_config={"Teto unit.": st.column_config.NumberColumn(format="R$ %.2f"),
                                          "Total": st.column_config.NumberColumn(format="R$ %.2f")},
                           key=f"ed_{lic_id}")
    escolhidos = [i for i in vis if i["numeroItem"] in set(df_ed[df_ed["Cotar"]]["Nº"])]
    nova_sel = sorted(i["numeroItem"] for i in escolhidos)
    if nova_sel != sorted(sel_atual & {i["numeroItem"] for i in vis}):
        db.set_config(con, f"sel_{lic_id}", nova_sel)
    if any(i.get("orcamentoSigiloso") for i in escolhidos):
        st.warning("Alguns itens têm orçamento sigiloso: o teto não é público e o cálculo fica incompleto.")
    if any("ME/EPP" in (i.get("tipoBeneficioNome") or "") or "exclusiva" in (i.get("tipoBeneficioNome") or "").lower()
           for i in escolhidos):
        st.info("Há itens com participação exclusiva ou cota para ME/EPP. Se sua empresa é ME/EPP, isso ajuda.")

    st.divider()
    st.markdown("### 📈 Quanto outras prefeituras pagaram")
    hist = db.get_config(con, f"hist_{lic_id}") or {}
    if st.button(f"Buscar preços vencedores de licitações passadas ({len(escolhidos)} itens)", disabled=not escolhidos):
        try:
            import historico
            from concurrent.futures import ThreadPoolExecutor, as_completed
            cli_h = pncp.PNCP()
            cache = db.get_config(con, "histcache", {})
            agora_iso = datetime.now().isoformat(timespec="minutes")
            faltam = []
            for i in escolhidos:  # reaproveita buscas dos últimos 7 dias para a mesma descrição
                chave_c = pncp.normalizar(i["descricao"])[:200]
                em_cache = cache.get(chave_c)
                if em_cache and (datetime.now() - datetime.fromisoformat(em_cache["quando"])).days < 7:
                    hist[str(i["numeroItem"])] = em_cache["dados"]
                else:
                    faltam.append(i)
            barra = st.progress(0.0, f"Consultando licitações encerradas no PNCP ({len(faltam)} itens)...")
            with ThreadPoolExecutor(3) as ex:
                futs = {ex.submit(historico.historico_item, i["descricao"], cli_h): i for i in faltam}
                for k, fut in enumerate(as_completed(futs), 1):
                    i = futs[fut]
                    try:
                        dados_h = fut.result()
                    except Exception:  # noqa: BLE001
                        continue
                    hist[str(i["numeroItem"])] = dados_h
                    cache[pncp.normalizar(i["descricao"])[:200]] = {"quando": agora_iso, "dados": dados_h}
                    barra.progress(k / max(len(faltam), 1), f"Item {k} de {len(faltam)}")
            db.set_config(con, f"hist_{lic_id}", hist)
            db.set_config(con, "histcache", dict(list(cache.items())[-500:]))
            barra.empty()
        except ImportError:
            st.error("Atualização incompleta: feche e abra o programa de novo.")
        except Exception as e:  # noqa: BLE001
            st.error(f"Falha ao consultar o histórico: {e}")
    if hist:
        linhas_h, desagios = [], []
        for i in escolhidos:
            h = hist.get(str(i["numeroItem"]))
            if not h:
                continue
            rs = h["resumo"]
            if rs.get("desagio_mediano") is not None:
                desagios.append(rs["desagio_mediano"])
            linhas_h.append({
                "Nº": i["numeroItem"], "Item": i["descricao"][:60], "Teto aqui": i.get("valorUnitarioEstimado"),
                "Vencedor (mediana)": rs.get("mediana"), "Menor": rs.get("minimo"), "Maior": rs.get("maximo"),
                "Deságio típico": pct(rs["desagio_mediano"]) if rs.get("desagio_mediano") is not None else "-",
                "Registros": rs.get("n", 0),
            })
        if linhas_h:
            st.dataframe(pd.DataFrame(linhas_h), hide_index=True, width="stretch", column_config={
                k: st.column_config.NumberColumn(format="R$ %.2f")
                for k in ["Teto aqui", "Vencedor (mediana)", "Menor", "Maior"]})
        if desagios:
            import statistics
            d = statistics.median(desagios)
            st.info(f"Nesses itens, o vencedor costuma dar **{pct(d)}** abaixo do valor estimado. "
                    f"Você usa {pct(cfg['desagio'])} nas Configurações.")
        with st.expander("Ver cada licitação encontrada"):
            for i in escolhidos:
                h = hist.get(str(i["numeroItem"]))
                if h and h["registros"]:
                    st.markdown(f"**{i['numeroItem']}. {i['descricao'][:80]}**")
                    st.markdown("\n".join(
                        f"- [{brl(r['preco_vencedor'])}]({r['link']}) por {r['unidade'] or 'un'} · {r['local']} · "
                        f"{r['data']} · {r['fornecedor'][:40]} · teto era {brl(r['preco_estimado'])} · "
                        f"_{r['descricao'][:70]}_" for r in h["registros"][:8]))
        st.caption("Preços homologados no PNCP para itens com descrição parecida. Confira se a unidade e a "
                   "especificação batem antes de usar como referência.")

    st.divider()
    st.markdown("### Fornecedores")
    itens_txt = [{"descricao": i["descricao"], "quantidade": i["quantidade"], "unidade": i.get("unidadeMedida")}
                 for i in escolhidos]
    c1, c2 = st.columns(2)
    if c1.button("🔎 Buscar fornecedores com IA", disabled=not escolhidos,
                 help="Com o Haiku, custa por volta de US$ 0,05 por busca."):
        chave = cfg["api_key"] or os.environ.get("ANTHROPIC_API_KEY")
        if not chave:
            st.error("Coloque a chave da API da Anthropic em Configurações, ou use os links de busca abaixo.")
        else:
            with st.spinner(f"Pesquisando fornecedores para os {len(itens_txt)} itens (pode levar 1 a 3 minutos)..."):
                try:
                    achados = fz.buscar_fornecedores_lotes(itens_txt, cidade=cfg["cidade_entrega"], api_key=chave,
                                                           modelo=cfg["modelo"])
                    db.salvar_fornecedores(con, lic_id, achados)
                    st.success(f"{len(achados)} fornecedores encontrados.")
                except Exception as e:  # noqa: BLE001
                    st.error(f"Falha na busca: {e}")
    with c2.expander("Links de busca manual (distribuidores)"):
        for i in escolhidos:
            links = fz.links_busca(i["descricao"])
            st.markdown(f"**{i['numeroItem']}.** " + " · ".join(f"[{k}]({v})" for k, v in links.items()))

    with st.expander("🛒 Preço no varejo on-line (Amazon, Mercado Livre, Magalu e outras)", expanded=True):
        chave = cfg["api_key"] or os.environ.get("ANTHROPIC_API_KEY")
        a1, a2 = st.columns([2, 3])
        refazer = a2.checkbox("Pesquisar de novo itens que já têm ofertas", False, key=f"refazer_{lic_id}")
        if a1.button(f"🔎 Buscar preços dos {len(escolhidos)} itens automaticamente", disabled=not escolhidos,
                     help=f"Com o Haiku, custa por volta de US$ {0.015 * len(escolhidos):.2f} "
                          f"({len(escolhidos)} itens)."):
            if not chave:
                st.error("Coloque a chave da API da Anthropic em Configurações para a busca automática.")
            else:
                with st.spinner("Pesquisando preços nas lojas (cerca de 1 minuto a cada 6 itens)..."):
                    try:
                        ja = {o["numero"] for o in db.precos(con, lic_id)}
                        faltam = [i for i in escolhidos if i["numeroItem"] not in ja] if not refazer else escolhidos
                        pedido = [{"pos": i["numeroItem"], "descricao": i["descricao"] + (
                                       " | Especificação do edital: " + espec[i["numeroItem"]]["especificacao"][:400]
                                       if i["numeroItem"] in espec else ""),
                                   "unidade": i.get("unidadeMedida")} for i in faltam]
                        achados = fz.buscar_precos_varejo(pedido, api_key=chave, modelo=cfg["modelo"]) if pedido else []
                        db.salvar_precos(con, lic_id, [dict(o, numero=o["pos"]) for o in achados],
                                         [i["numeroItem"] for i in faltam])
                        st.success(f"{len(achados)} ofertas encontradas.")
                    except Exception as e:  # noqa: BLE001
                        st.error(f"Falha na busca de preços: {e}")
        a2.caption("Clique no preço para abrir o produto. Confira sempre na loja: preço, frete e nota para CNPJ "
                   "mudam. A IA pode errar a equivalência do produto.")
        ofertas = db.precos(con, lic_id)
        por_item: dict[int, list[dict]] = {}
        for o in ofertas:
            por_item.setdefault(o["numero"], []).append(o)

        def _md(t: str) -> str:
            return str(t).replace("|", "/").replace("\n", " ").replace("[", "(").replace("]", ")")

        # memória: preços já vistos em outras licitações para itens parecidos (não custa nada)
        import historico as _h
        conhecidos = [k for k in db.precos_conhecidos(con) if k["lic_id"] != lic_id]
        memoria = {}
        for i in escolhidos:
            cand = [(_h.parecido(i["descricao"], k["descricao"]), k) for k in conhecidos]
            cand = [x for x in cand if x[0] >= 0.45]
            if cand:
                memoria[i["numeroItem"]] = min(cand, key=lambda x: (-round(x[0], 1), x[1]["preco"]))[1]
        linhas = ["| Nº | Item | Teto unit. | Ofertas (clique no preço) | Links de busca |", "|---|---|---|---|---|"]
        for i in escolhidos:
            ofs = por_item.get(i["numeroItem"], [])
            txt_ofs = "<br>".join(
                f"[**{brl(o['preco'])}**]({o['url']}) {_md(o['loja'])}"
                + (" ✅" if i.get("valorUnitarioEstimado") and o["preco"] <= i["valorUnitarioEstimado"] else " ⚠️")
                + (f" <small>{_md(o['produto'])[:60]}</small>" if o["produto"] else "")
                for o in ofs) or "-"
            buscas = " · ".join(f"[{k}]({v})" for k, v in fz.links_varejo(i["descricao"]).items())
            antes = memoria.get(i["numeroItem"])
            if antes:
                txt_ofs += ("<br>" if txt_ofs != "-" else "") + "🧠 já cotado: " + (
                    f"[{brl(antes['preco'])}]({antes['url']})" if antes["url"] else brl(antes["preco"])) + \
                    f" {_md(antes['fonte'])[:25]}"
            linhas.append(f"| {i['numeroItem']} | {_md(i['descricao'])[:70]} | {brl(i.get('valorUnitarioEstimado'))} "
                          f"| {txt_ofs} | {buscas} |")
        st.markdown("\n".join(linhas), unsafe_allow_html=True)
        st.caption("✅ abaixo do teto da prefeitura · ⚠️ acima do teto")
        if ofertas and st.button("Usar o menor preço de cada item como orçamento"):
            n = 0
            for num, ofs in por_item.items():
                o = min(ofs, key=lambda x: x["preco"])
                db.salvar_orcamento(con, lic_id, num, f"{o['loja']} (varejo)", o["preco"], 0.0, o["url"])
                n += 1
            st.success(f"{n} itens lançados em Orçamentos recebidos, com frete zero. Ajuste o frete se precisar.")

    with st.expander("Adicionar fornecedor manualmente"):
        with st.form(f"fm_{lic_id}", clear_on_submit=True):
            a, b, c, d = st.columns(4)
            nome = a.text_input("Nome")
            email = b.text_input("E-mail")
            tel = c.text_input("Telefone/WhatsApp")
            cid = d.text_input("Cidade-UF")
            if st.form_submit_button("Adicionar") and nome:
                db.salvar_fornecedores(con, lic_id, [{"nome": nome, "email": email, "telefone": tel, "cidade_uf": cid}])

    assunto, corpo = fz.texto_pedido_orcamento(
        itens_txt, empresa=cfg["empresa"] or "[sua empresa]", contato=cfg["contato"] or "[seu nome e telefone]",
        cidade_entrega=cfg["cidade_entrega"])
    with st.expander("✉️ Texto do pedido de orçamento (não menciona licitação)"):
        st.text_input("Assunto", assunto)
        st.text_area("Mensagem", corpo, height=320)

    forn_lista = db.fornecedores(con, lic_id)
    emails = [f["email"] for f in forn_lista if f.get("email")]
    with st.container(border=True):
        st.markdown(f"**📨 Pedir orçamento de todos os {len(itens_txt)} itens a todos os fornecedores**")
        a, b = st.columns(2)
        if emails:
            a.markdown(f"[✉️ Abrir um e-mail para os {len(emails)} fornecedores (cópia oculta)]"
                       f"({fz.link_email_varios(emails, assunto, corpo)})")
        else:
            a.caption("Nenhum fornecedor com e-mail ainda.")
        b.download_button("📥 Baixar planilha de cotação para anexar", data=fz.planilha_cotacao(
            itens_txt, cfg["empresa"] or "nossa empresa"), file_name="pedido_de_orcamento.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", disabled=not itens_txt)
        st.caption("Anexe a planilha no e-mail: o fornecedor preenche o preço de todos os itens e devolve, "
                   "e você importa tudo de uma vez em Orçamentos recebidos. Se a lista for muito grande e o "
                   "e-mail abrir cortado, copie o texto acima.")
        zaps = [f for f in forn_lista if f.get("telefone")]
        if zaps:
            st.markdown("WhatsApp (um por vez): " + " · ".join(
                f"[{f['nome']}]({fz.link_whatsapp(f['telefone'], corpo)})" for f in zaps))

    for f in forn_lista:
        with st.container(border=True):
            a, b = st.columns([3, 2])
            a.markdown(f"**{f.get('nome')}** · {f.get('cidade_uf') or ''}"
                       + (f" · [site]({f['site']})" if f.get("site") else ""))
            if f.get("observacao"):
                a.caption(f["observacao"])
            botoes = []
            if f.get("email"):
                botoes.append(f"[✉️ E-mail]({fz.link_email(f['email'], assunto, corpo)})")
            if f.get("telefone"):
                botoes.append(f"[💬 WhatsApp]({fz.link_whatsapp(f['telefone'], corpo)})")
            b.markdown(" · ".join(botoes) + f"  \n{f.get('email') or ''} {f.get('telefone') or ''}")
            if b.button("Remover", key=f"rm_{f['_id']}"):
                db.apagar_fornecedor(con, f["_id"])
                st.rerun()

    st.divider()
    st.markdown("### Orçamentos recebidos")
    st.caption("Lance o orçamento de um fornecedor para todos os itens de uma vez.")
    nomes_forn = [f["nome"] for f in forn_lista]
    a, b, c = st.columns([2, 1, 2])
    forn = a.selectbox("Fornecedor", nomes_forn + ["Amazon", "Mercado Livre", "Magalu", "Outro..."])
    if forn == "Outro...":
        forn = a.text_input("Nome do fornecedor")
    frete_pedido = b.number_input("Frete total do pedido (R$)", 0.0, step=10.0,
                                  help="Dividido entre os itens conforme o valor de cada um.")
    planilha = c.file_uploader("Importar planilha preenchida pelo fornecedor", type=["xlsx"],
                               key=f"up_{lic_id}_{forn}")
    importados = {}
    if planilha is not None:
        try:
            importados = fz.ler_planilha_cotacao(planilha)
            st.success(f"{len(importados)} preços lidos da planilha. Confira e clique em Salvar.")
        except Exception as e:  # noqa: BLE001
            st.error(f"Não consegui ler a planilha: {e}")
    ja = {(o["numero"]): o for o in db.orcamentos(con, lic_id) if o["fornecedor"] == forn}
    grade = pd.DataFrame([{
        "Pos": n, "Nº": i["numeroItem"], "Descrição": i["descricao"][:90], "Qtd": float(i["quantidade"] or 0),
        "Teto unit.": i.get("valorUnitarioEstimado"),
        "Custo unit. (R$)": (importados.get(n) or {}).get("preco") or (ja.get(i["numeroItem"]) or {}).get("custo_unit"),
        "Obs.": (importados.get(n) or {}).get("obs") or (ja.get(i["numeroItem"]) or {}).get("obs") or "",
    } for n, i in enumerate(escolhidos, 1)])
    grade_ed = st.data_editor(
        grade, hide_index=True, width="stretch", key=f"grade_{lic_id}_{forn}_{len(importados)}",
        disabled=["Pos", "Nº", "Descrição", "Qtd", "Teto unit."],
        column_config={"Teto unit.": st.column_config.NumberColumn(format="R$ %.2f"),
                       "Custo unit. (R$)": st.column_config.NumberColumn(format="%.2f", min_value=0.0),
                       "Pos": st.column_config.NumberColumn(help="Número do item na planilha e no e-mail")})
    if st.button("💾 Salvar orçamento de todos os itens", type="primary", disabled=not forn):
        preenchidos = grade_ed[grade_ed["Custo unit. (R$)"].fillna(0) > 0]
        rateio = fz.ratear_frete(frete_pedido, [(int(r["Nº"]), r["Qtd"] * r["Custo unit. (R$)"])
                                                for _, r in preenchidos.iterrows()])
        for _, r in preenchidos.iterrows():
            db.salvar_orcamento(con, lic_id, int(r["Nº"]), forn, float(r["Custo unit. (R$)"]),
                                rateio.get(int(r["Nº"]), 0.0), r["Obs."] or "")
        st.success(f"{len(preenchidos)} itens salvos para {forn}.")
    orcs = db.orcamentos(con, lic_id)
    if orcs:
        st.markdown("**Comparativo** (custo unitário por fornecedor; o menor de cada item entra no cálculo)")
        piv = pd.DataFrame(orcs).pivot_table(index="numero", columns="fornecedor", values="custo_unit", aggfunc="min")
        st.dataframe(piv.style.highlight_min(axis=1, color="#c8e6c9").format("R$ {:.2f}", na_rep="-"),
                     width="stretch")

    st.divider()
    st.markdown("### Viabilidade e recomendação")
    res = analisar(lic, escolhidos)
    av = avaliar_lic(lic, res, escolhidos)
    desc_a = descartes()
    with st.container(border=True):
        r1, r2 = st.columns([4, 1])
        r1.markdown(f"<div class='big'>{pill_rec(av.recomendacao, av.score)}</div>", unsafe_allow_html=True)
        r1.markdown("**Por quê:** " + " ".join(av.motivos))
        if av.falta and av.recomendacao != decisao.PARTICIPAR:
            r1.caption("Para decidir melhor: " + " ".join(av.falta))
        if lic_id in desc_a:
            r2.caption(f"Descartada: {desc_a[lic_id]['motivo']}")
            if r2.button("Restaurar", key="rest_an"):
                desc_a.pop(lic_id, None)
                db.set_config(con, "descartes", desc_a)
                st.rerun()
        else:
            motivo_d = r2.selectbox("Motivo", ["Margem baixa", "Exigência do edital", "Sem fornecedor",
                                               "Prazo curto", "Longe demais", "Outro"], key="mot_desc",
                                    label_visibility="collapsed")
            if r2.button("Descartar", key="desc_an"):
                desc_a[lic_id] = {"motivo": motivo_d, "data": datetime.now().isoformat()[:16]}
                db.set_config(con, "descartes", desc_a)
                st.rerun()
        with st.expander(f"Como o score {av.score}/100 foi calculado"):
            st.dataframe(pd.DataFrame([{
                "Critério": x.nome, "Peso": x.peso, "Pontos": round(x.pontos, 1),
                "Explicação": x.explica + (" (estimativa: falta informação)" if x.estimado else "")}
                for x in av.criterios]), hide_index=True, width="stretch")
            st.caption("PARTICIPAR: todos os itens com preço, margem boa, edital lido sem impedimentos e score "
                       "≥ 70. DESCARTAR: impedimento, margem abaixo da mínima ou score < 35. O resto: ANALISAR MELHOR.")
    if res.cotados:
        m = st.columns(5)
        m[0].metric("Receita (com deságio)", brl(res.receita))
        m[1].metric("Custo dos produtos", brl(res.custo_produtos))
        m[2].metric("Impostos, frete, entrega e despesas",
                    brl(res.impostos + res.frete + res.entrega + res.embalagem + res.custo_fixo + res.custo_capital))
        m[3].metric("Lucro estimado", brl(res.lucro))
        m[4].metric("Margem", pct(res.margem))
        with st.expander("Conta detalhada"):
            st.table(pd.DataFrame([
                ("Receita da venda", res.receita), ("Compra dos produtos", -res.custo_produtos),
                ("Frete do fornecedor", -res.frete), ("Impostos", -res.impostos),
                ("Entrega ao órgão", -res.entrega), ("Embalagem e despesas", -res.embalagem),
                ("Custo fixo da licitação", -res.custo_fixo), ("Capital de giro", -res.custo_capital),
                ("Lucro estimado", res.lucro)], columns=["Descrição", "Valor"]).assign(
                Valor=lambda d: d["Valor"].map(brl)))
        st.markdown("**Três cenários** (só itens com preço)")
        from viabilidade import CENARIOS, cenarios
        cen = cenarios(itens_calc(lic, escolhidos), params, distancia_km=lic["distancia_km"], srp=lic["srp"])
        st.dataframe(pd.DataFrame([{
            "Cenário": n, "Premissa": CENARIOS[n]["explica"], "Receita": c_.receita,
            "Custo de aquisição": c_.custo_produtos + c_.frete, "Lucro líquido": c_.lucro,
            "Margem": pct(c_.margem), "Capital necessário": c_.capital, "Situação": ROTULO[c_.status]}
            for n, c_ in cen.items()]), hide_index=True, width="stretch",
            column_config={k_: st.column_config.NumberColumn(format="R$ %.2f")
                           for k_ in ["Receita", "Custo de aquisição", "Lucro líquido", "Capital necessário"]})
        st.caption(f"Capital necessário = compra, frete, entrega, embalagem e custo fixo, pagos antes de a "
                   f"prefeitura pagar (em ~{cfg['meses']:.0f} meses).")
        for r in res.riscos:
            st.warning(r)
    else:
        st.info("Ainda sem orçamentos. Abaixo, o **custo máximo** que você pode pagar em cada item: "
                "procure fornecedores que fiquem abaixo dele.")
    st.dataframe(pd.DataFrame([{
        "Nº": r.numero, "Descrição": r.descricao[:70], "Qtd": r.quantidade, "Teto unit.": r.teto_unit,
        "Lance esperado": r.lance_unit, "Custo máximo": r.custo_max_unit, "Seu custo": r.custo_unit,
        "Lance mínimo": r.preco_minimo_unit, "Lucro": r.lucro,
        "Margem": pct(r.margem) if r.margem is not None else "-", "Situação": ROTULO[r.status], "Motivo": r.motivo,
    } for r in res.itens]), hide_index=True, width="stretch",
        column_config={k: st.column_config.NumberColumn(format="R$ %.2f")
                       for k in ["Teto unit.", "Lance esperado", "Custo máximo", "Seu custo", "Lance mínimo", "Lucro"]})
    st.caption("Custo máximo = o mais caro que você pode pagar por unidade e ainda ter a margem mínima. "
               "Lance mínimo = o menor preço que ainda paga tudo. Não dê lance abaixo dele.")
