"""Histórico de preços: quanto outras prefeituras pagaram (preço homologado) por itens parecidos.

Usa a busca do PNCP (licitações encerradas com resultado) e os resultados de cada item.
"""
from __future__ import annotations

import re
import statistics
from concurrent.futures import ThreadPoolExecutor

import pncp

BUSCA = "https://pncp.gov.br/api/search/"
PARADAS = {"de", "da", "do", "das", "dos", "com", "para", "em", "e", "a", "o", "tipo", "cor", "unidade", "un",
           "medindo", "material", "aproximadamente", "minimo", "maximo", "cm", "mm", "kg", "ml"}


def palavras(texto: str, n: int = 8) -> list[str]:
    toks = re.findall(r"[a-z0-9]+", pncp.normalizar(texto))
    return [t for t in toks if len(t) > 2 and t not in PARADAS][:n]


def parecido(a: str, b: str) -> float:
    pa, pb = set(palavras(a)), set(palavras(b))
    if not pa or not pb:
        return 0.0
    return len(pa & pb) / len(pa | pb)


def _buscar_compras(cli: pncp.PNCP, termo: str, n: int) -> list[dict]:
    j = cli._get(BUSCA, {"q": termo, "tipos_documento": "edital", "ordenacao": "-data", "pagina": 1,
                         "tam_pagina": n * 2, "status": "encerradas"}) or {}
    return [c for c in j.get("items", []) if c.get("tem_resultado") and c.get("item_url")][:n]


def _itens_da_compra(cli: pncp.PNCP, compra: dict, descricao: str, por_compra: int) -> list[dict]:
    _, _, cnpj, ano, seq = compra["item_url"].split("/")[:5]
    itens, pagina = [], 1
    while pagina <= 4:
        lote = cli._get(f"{pncp.BASE_PNCP}/orgaos/{cnpj}/compras/{ano}/{seq}/itens",
                        {"pagina": pagina, "tamanhoPagina": pncp.PAGINA_MAX}) or []
        itens += lote
        if len(lote) < pncp.PAGINA_MAX:
            break
        pagina += 1
    candidatos = sorted(((parecido(descricao, i.get("descricao", "")), i) for i in itens if i.get("temResultado")),
                        key=lambda x: -x[0])
    out = []
    for nota, it in candidatos[:por_compra]:
        if nota < 0.25:
            break
        res = cli._get(f"{pncp.BASE_PNCP}/orgaos/{cnpj}/compras/{ano}/{seq}/itens/{it['numeroItem']}/resultados") or []
        for r in res:
            if r.get("dataCancelamento") or not r.get("valorUnitarioHomologado"):
                continue
            out.append({
                "descricao": it.get("descricao", ""), "semelhanca": round(nota, 2),
                "preco_vencedor": float(r["valorUnitarioHomologado"]),
                "preco_estimado": float(it.get("valorUnitarioEstimado") or 0),
                "quantidade": float(r.get("quantidadeHomologada") or it.get("quantidade") or 0),
                "unidade": it.get("unidadeMedida", ""), "fornecedor": r.get("nomeRazaoSocialFornecedor", ""),
                "data": r.get("dataResultado", ""),
                "local": f"{compra.get('municipio_nome', '')}-{compra.get('uf', '')}",
                "link": f"https://pncp.gov.br/app/editais/{cnpj}/{ano}/{seq}",
            })
            break  # um vencedor por item basta
    return out


def resumo(registros: list[dict]) -> dict:
    precos = [r["preco_vencedor"] for r in registros]
    desagios = [1 - r["preco_vencedor"] / r["preco_estimado"] for r in registros
                if r["preco_estimado"] > 0 and 0 < r["preco_vencedor"] <= r["preco_estimado"] * 1.5]
    return {
        "n": len(precos),
        "mediana": round(statistics.median(precos), 2) if precos else None,
        "minimo": round(min(precos), 2) if precos else None,
        "maximo": round(max(precos), 2) if precos else None,
        "desagio_mediano": round(statistics.median(desagios), 4) if desagios else None,
    }


def historico_item(descricao: str, cli: pncp.PNCP | None = None, compras: int = 6, por_compra: int = 2) -> dict:
    cli = cli or pncp.PNCP()
    termo = " ".join(palavras(descricao, 4))
    if not termo:
        return {"registros": [], "resumo": resumo([])}
    lista = _buscar_compras(cli, termo, compras)
    with ThreadPoolExecutor(4) as ex:
        regs = [r for lote in ex.map(lambda c: _itens_da_compra(cli, c, descricao, por_compra), lista) for r in lote]
    regs.sort(key=lambda r: (-r["semelhanca"], r["data"]), reverse=False)
    return {"registros": regs, "resumo": resumo(regs)}
