"""Oportunidades B2B do Mercado Eletrônico (ME): cotações de empresas privadas.

O ME não publica uma lista aberta de cotações. O fornecedor só vê as cotações para as quais
foi convidado, dentro do portal do ME (com login), e a API do ME exige credenciais criadas no
portal. Por isso as oportunidades entram aqui de dois jeitos, sem IA e sem custo:
  1. digitadas à mão;
  2. importadas da planilha Excel/CSV que o portal do ME exporta (aba ME_RfqItems) ou do
     modelo de planilha do próprio app.

O lucro usa o mesmo cálculo das licitações (viabilidade.calcular). O score usa as mesmas
faixas de recomendação (PARTICIPAR / ANALISAR MELHOR / DESCARTAR), com critérios de B2B.
"""
from __future__ import annotations

import io
import re
import unicodedata
import uuid
from dataclasses import replace
from datetime import datetime

from decisao import ANALISAR, DESCARTAR, PARTICIPAR, Avaliacao, Criterio
from viabilidade import INVIAVEL, ItemCalc, Parametros, Resultado, calcular

PORTAL = "https://www.me.com.br/"

# Premissas próprias do B2B (empresas privadas negociam e pagam diferente de prefeituras)
B2B_PADRAO = {
    "desconto": 0.05,      # quanto abaixo do preço de referência você espera precisar vender
    "custo_fixo": 50.0,    # custo por cotação (sem certidões nem plataforma de pregão)
    "prazo_pag": 45,       # dias até a empresa pagar (28/30/45/60 são comuns)
}

PESOS = {
    "Lucratividade": 35,
    "Preços encontrados": 25,
    "Capital necessário": 15,
    "Prazo da cotação": 10,
    "Prazo de pagamento": 10,
    "Preço de referência": 5,
}

# Nomes de coluna aceitos na importação (sem acento, minúsculos). Inclui os da planilha do ME.
COLUNAS = {
    "cotacao": ["quotation id", "id da cotacao", "cotacao", "numero da cotacao", "n cotacao", "rfq"],
    "numero": ["item line in quotation", "linha", "item", "n item", "numero do item", "line"],
    "descricao": ["description - item name", "description", "descricao", "item name", "produto", "nome do item"],
    "complemento": ["complement", "complemento", "description - complement"],
    "unidade": ["um", "unidade", "unit", "unid"],
    "quantidade": ["quant.", "quant", "quantidade", "qtd", "qtde", "quantity"],
    "preco_estimado": ["estimated unit price", "preco estimado", "preco unitario estimado", "valor estimado",
                       "preco de referencia", "preco referencia"],
    "ultimo_preco": ["last buy gross unit price", "ultimo preco", "preco ultima compra", "ultima compra"],
    "empresa": ["company name", "empresa", "comprador", "cliente"],
    "local": ["center name", "local de entrega", "centro", "filial", "cidade"],
    "data": ["expected date", "data de entrega", "entrega"],
    "cancelado": ["canceled?", "cancelado", "cancelado?"],
    "custo_unit": ["meu custo", "custo unitario", "custo", "preco fornecedor"],
}


def _norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower().strip()
    s = re.sub(r"\(.*?\)", "", s)          # tira "(R$)" etc.
    s = s.replace("º", "").replace("°", "")
    return re.sub(r"\s+", " ", s).strip()


def num(v) -> float | None:
    """Número brasileiro ou americano: '1.234,56', '1234.56', 'R$ 10,00'."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return None if v != v else float(v)
    s = re.sub(r"[^\d,.\-]", "", str(v))
    if not s:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):   # "1.000" ou "1.234.567": ponto de milhar
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def _mapa_colunas(cols) -> dict[str, str]:
    norm = {_norm(c): c for c in cols}
    out = {}
    for campo, nomes in COLUNAS.items():
        for n in nomes:
            if _norm(n) in norm:
                out[campo] = norm[_norm(n)]
                break
    return out


def _ler_tabela(arquivo, nome: str):
    import pandas as pd
    if nome.lower().endswith(".csv"):
        dados = arquivo.read() if hasattr(arquivo, "read") else open(arquivo, "rb").read()
        txt = dados.decode("utf-8-sig", errors="replace")
        sep = ";" if txt.split("\n", 1)[0].count(";") >= txt.split("\n", 1)[0].count(",") else ","
        return pd.read_csv(io.StringIO(txt), sep=sep, dtype=str)
    planilhas = pd.read_excel(arquivo, sheet_name=None, header=None, dtype=object)
    # prefere a aba de itens do ME; senão, a primeira que tiver uma coluna de descrição
    ordem = sorted(planilhas, key=lambda n: 0 if "rfqitems" in _norm(n).replace("_", "") else 1)
    for aba in ordem:
        df = planilhas[aba]
        for i in range(min(len(df), 15)):
            mapa = _mapa_colunas(df.iloc[i].tolist())
            if "descricao" in mapa and "quantidade" in mapa:
                df2 = df.iloc[i + 1:].copy()
                df2.columns = [str(c) for c in df.iloc[i].tolist()]
                return df2
    raise ValueError("Não achei as colunas de descrição e quantidade na planilha.")


def importar(arquivo, nome: str) -> list[dict]:
    """Lê a planilha e devolve uma oportunidade por número de cotação, com os itens."""
    df = _ler_tabela(arquivo, nome)
    m = _mapa_colunas(df.columns)
    if "descricao" not in m or "quantidade" not in m:
        raise ValueError("A planilha precisa ter as colunas Descrição e Quantidade.")

    def val(r, campo):
        c = m.get(campo)
        v = r.get(c) if c else None
        return None if v is None or (isinstance(v, float) and v != v) or str(v).strip() in ("", "nan") else v

    grupos: dict[str, dict] = {}
    for _, r in df.iterrows():
        desc = val(r, "descricao")
        qtd = num(val(r, "quantidade"))
        if not desc or not qtd:
            continue
        if str(val(r, "cancelado") or "").strip().lower() in ("true", "sim", "s", "yes", "1", "x"):
            continue
        cot = str(val(r, "cotacao") or "sem número").strip().removesuffix(".0")
        op = grupos.setdefault(cot, nova_oportunidade(
            cotacao=cot if cot != "sem número" else "", comprador=str(val(r, "empresa") or ""),
            local=str(val(r, "local") or ""), titulo=""))
        comp = val(r, "complemento")
        est, ult = num(val(r, "preco_estimado")), num(val(r, "ultimo_preco"))
        op["itens"].append({
            "numero": int(num(val(r, "numero")) or len(op["itens"]) + 1),
            "descricao": str(desc).strip() + (f" - {comp}" if comp else ""),
            "unidade": str(val(r, "unidade") or "un"),
            "quantidade": qtd,
            "preco_ref": est or ult,
            "ref_origem": "estimado pelo comprador" if est else "última compra" if ult else "",
            "custo_unit": num(val(r, "custo_unit")),
            "frete_total": 0.0,
            "fornecedor": "",
        })
    ops = [o for o in grupos.values() if o["itens"]]
    for o in ops:
        o["titulo"] = o["itens"][0]["descricao"][:60] + (f" e mais {len(o['itens']) - 1}" if len(o["itens"]) > 1 else "")
    return ops


def nova_oportunidade(**kw) -> dict:
    agora = datetime.now()
    op = {"id": f"me-{uuid.uuid4().hex[:10]}", "cotacao": "", "comprador": "", "titulo": "", "local": "",
          "encerramento": "", "prazo_pag": B2B_PADRAO["prazo_pag"], "distancia_km": 0.0, "link": "",
          "obs": "", "situacao": "Aberta", "criado": agora.isoformat(timespec="seconds"), "itens": []}
    op.update({k: v for k, v in kw.items() if v is not None})
    return op


def planilha_modelo() -> bytes:
    """Modelo para digitar as cotações no Excel e importar de uma vez."""
    import pandas as pd
    df = pd.DataFrame([
        {"Cotação": "123456", "Empresa": "Empresa compradora", "Item": 1, "Descrição": "Luva nitrílica tamanho M",
         "Unidade": "CX", "Quantidade": 50, "Preço estimado (R$)": 32.90, "Último preço (R$)": None,
         "Meu custo (R$)": 21.50},
    ])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        df.to_excel(xw, index=False, sheet_name="Cotações ME")
        for col, larg in zip("ABCDEFGHI", (12, 26, 6, 50, 9, 11, 18, 16, 14)):
            xw.sheets["Cotações ME"].column_dimensions[col].width = larg
    return buf.getvalue()


def parametros_b2b(p: Parametros, op: dict, b2b: dict) -> Parametros:
    return replace(p, desagio_lance=float(b2b.get("desconto", B2B_PADRAO["desconto"])),
                   custo_fixo=float(b2b.get("custo_fixo", B2B_PADRAO["custo_fixo"])),
                   meses_para_receber=float(op.get("prazo_pag") or 0) / 30)


def itens_calc(op: dict) -> list[ItemCalc]:
    return [ItemCalc(numero=int(i["numero"]), descricao=i["descricao"], quantidade=float(i["quantidade"] or 0),
                     valor_unit_estimado=float(i.get("preco_ref") or 0),
                     custo_unit=None if i.get("custo_unit") in (None, "") else float(i["custo_unit"]),
                     frete_total=float(i.get("frete_total") or 0),
                     fonte_varejo="(varejo)" in (i.get("fornecedor") or ""))
            for i in op["itens"]]


def calcular_op(op: dict, p: Parametros, b2b: dict) -> Resultado:
    sem_ref = [i["numero"] for i in op["itens"] if not i.get("preco_ref")]
    riscos = [f"Itens sem preço de referência (informe quanto pretende cobrar): {', '.join(map(str, sem_ref))}."] \
        if sem_ref else []
    return calcular(itens_calc(op), parametros_b2b(p, op, b2b), distancia_km=float(op.get("distancia_km") or 0),
                    riscos_extra=riscos)


def _dias(op: dict, agora: datetime) -> float | None:
    try:
        return (datetime.fromisoformat((op.get("encerramento") or "")[:19]) - agora).total_seconds() / 86400
    except ValueError:
        return None


def avaliar(res: Resultado, op: dict, *, capital_disponivel: float = 0.0, margem_minima: float = 0.10,
            margem_seguranca: float = 0.05, agora: datetime | None = None) -> Avaliacao:
    """Score de 0 a 100 por regras simples, sem IA, como nas licitações."""
    agora = agora or datetime.now()
    c: list[Criterio] = []
    impeditivos: list[str] = []
    falta: list[str] = []
    n = len(res.itens)
    cot = res.cotados

    p = PESOS["Lucratividade"]
    if not cot:
        c.append(Criterio("Lucratividade", p, 0, "Sem custo dos produtos: não dá para saber o lucro.", True))
    else:
        frac = max(0.0, min(1.0, res.margem / max(margem_minima * 2.5, 0.01)))
        c.append(Criterio("Lucratividade", p, round(p * frac, 1),
                          f"Margem de {res.margem * 100:.1f}% e lucro de R$ {res.lucro:,.0f}.".replace(",", ".")))

    p = PESOS["Preços encontrados"]
    if n:
        varejo = sum(1 for i in cot if i.fonte_varejo)
        frac = (len(cot) - varejo + 0.7 * varejo) / n
        c.append(Criterio("Preços encontrados", p, round(p * frac, 1), f"{len(cot)} de {n} itens com seu custo."))
        if len(cot) < n:
            falta.append(f"Cotar o custo de {n - len(cot)} itens com fornecedores.")
    else:
        c.append(Criterio("Preços encontrados", p, 0, "Nenhum item cadastrado.", True))
        falta.append("Cadastrar os itens da cotação.")

    p = PESOS["Capital necessário"]
    cap = res.capital if cot else 0.0
    if not cot:
        c.append(Criterio("Capital necessário", p, p / 2, "Capital ainda desconhecido.", True))
    elif capital_disponivel > 0:
        frac = 1.0 if cap <= capital_disponivel * 0.5 else 0.5 if cap <= capital_disponivel else 0.0
        c.append(Criterio("Capital necessário", p, p * frac, f"Precisa de R$ {cap:,.0f}.".replace(",", ".")))
        if cap > capital_disponivel:
            impeditivos.append(f"Precisa de R$ {cap:,.0f} em caixa, mais do que você tem.".replace(",", "."))
    else:
        frac = 1.0 if cap <= 20_000 else 0.6 if cap <= 80_000 else 0.2
        c.append(Criterio("Capital necessário", p, p * frac, f"Precisa de R$ {cap:,.0f}.".replace(",", ".")))

    p = PESOS["Prazo da cotação"]
    d = _dias(op, agora)
    if d is None:
        c.append(Criterio("Prazo da cotação", p, p / 2, "Prazo de resposta não informado.", True))
        falta.append("Informar até quando a cotação aceita resposta.")
    elif d < 0:
        c.append(Criterio("Prazo da cotação", p, 0, "Prazo de resposta já acabou."))
        impeditivos.append("O prazo para responder a cotação já acabou.")
    else:
        c.append(Criterio("Prazo da cotação", p, p * (1.0 if d >= 2 else 0.6 if d >= 0.5 else 0.3),
                          f"Faltam {d:.1f} dias para responder."))

    p = PESOS["Prazo de pagamento"]
    dp = float(op.get("prazo_pag") or 0)
    c.append(Criterio("Prazo de pagamento", p, p * (1.0 if dp <= 30 else 0.7 if dp <= 60 else 0.3 if dp <= 90 else 0),
                      f"Recebe em {dp:.0f} dias."))

    p = PESOS["Preço de referência"]
    com_ref = sum(1 for i in op["itens"] if i.get("preco_ref"))
    c.append(Criterio("Preço de referência", p, p * (com_ref / n if n else 0),
                      f"{com_ref} de {n} itens com preço estimado ou da última compra do comprador."))

    score = int(round(sum(x.pontos for x in c)))
    if impeditivos:
        rec, motivos = DESCARTAR, impeditivos
    elif com_ref < n:
        rec, motivos = ANALISAR, [f"Informe o preço de venda de {n - com_ref} itens sem preço de referência."]
    elif cot and res.status == INVIAVEL:
        rec, motivos = DESCARTAR, [f"Margem de {res.margem * 100:.1f}%, abaixo da mínima."]
    elif (cot and len(cot) == n and com_ref == n and score >= 70 and not falta
          and res.margem >= margem_minima + margem_seguranca and all(i.status != INVIAVEL for i in cot)):
        rec, motivos = PARTICIPAR, ["Todos os itens com custo, margem boa e prazo em dia."]
    elif score < 35 and cot:
        rec, motivos = DESCARTAR, ["Nota baixa em vários critérios."]
    else:
        rec, motivos = ANALISAR, []
        if cot and res.margem < margem_minima + margem_seguranca:
            motivos.append(f"Margem de {res.margem * 100:.1f}%: pouca folga.")
        motivos += falta[:] or res.riscos[:2] or ["Riscos a conferir."]
    return Avaliacao(score, rec, c, motivos, falta)


def _brl(v: float) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def texto_resposta(op: dict, res: Resultado) -> str:
    """Resumo dos preços mínimos por item para digitar no portal do ME."""
    linhas = [f"Cotação {op.get('cotacao') or '-'} · {op.get('comprador') or ''}".strip(" ·")]
    for i in res.itens:
        if i.preco_minimo_unit is not None:
            linhas.append(f"Item {i.numero}: {i.descricao[:60]} · mínimo {_brl(i.preco_minimo_unit)} · "
                          f"sugerido {_brl(max(i.lance_unit, i.preco_minimo_unit))}")
    return "\n".join(linhas)
