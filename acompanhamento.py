"""Acompanhamento de licitações: situação, prazos, documentos novos e resultado."""
from __future__ import annotations

from datetime import datetime

import pncp


def foto(cli: pncp.PNCP, lic: dict, itens_numeros: list[int] | None = None) -> dict:
    """Estado atual da licitação no PNCP."""
    base = f"{lic['cnpj']}/compras/{lic['ano']}/{lic['sequencial']}"
    c = cli._get(f"https://pncp.gov.br/api/consulta/v1/orgaos/{base}") or {}
    docs = cli._get(f"{pncp.BASE_PNCP}/orgaos/{base}/arquivos") or []
    out = {
        "situacao": c.get("situacaoCompraNome", ""),
        "encerramento": c.get("dataEncerramentoProposta") or lic.get("encerramento"),
        "abertura": c.get("dataAberturaProposta") or lic.get("abertura"),
        "atualizado": c.get("dataAtualizacaoGlobal") or c.get("dataAtualizacao") or "",
        "tem_resultado": bool(c.get("existeResultado")),
        "documentos": sorted({f"{d.get('tipoDocumentoNome', '')}: {d.get('titulo', '')}"
                              for d in docs if d.get("statusAtivo", True)}),
        "resultados": {},
        "verificado": datetime.now().isoformat(timespec="minutes"),
    }
    if out["tem_resultado"] and itens_numeros:
        for n in itens_numeros:
            res = cli._get(f"{pncp.BASE_PNCP}/orgaos/{base}/itens/{n}/resultados") or []
            vivos = [r for r in res if not r.get("dataCancelamento")]
            if vivos:
                r = min(vivos, key=lambda x: x.get("ordemClassificacaoSrp") or 1)
                out["resultados"][str(n)] = {"fornecedor": r.get("nomeRazaoSocialFornecedor", ""),
                                             "preco": float(r.get("valorUnitarioHomologado") or 0)}
    return out


def comparar(antiga: dict | None, nova: dict) -> list[str]:
    """Novidades entre duas fotos."""
    if not antiga:
        return []
    av = []
    if antiga.get("situacao") != nova.get("situacao"):
        av.append(f"Situação mudou: {antiga.get('situacao')} → {nova.get('situacao')}.")
    if antiga.get("encerramento") != nova.get("encerramento"):
        av.append(f"Prazo de propostas mudou para {_br(nova.get('encerramento'))}.")
    novos = sorted(set(nova.get("documentos", [])) - set(antiga.get("documentos", [])))
    for d in novos:
        av.append(f"Documento novo: {d}.")
    if nova.get("tem_resultado") and not antiga.get("tem_resultado"):
        av.append("Saiu o resultado.")
    for n, r in nova.get("resultados", {}).items():
        if n not in antiga.get("resultados", {}):
            av.append(f"Item {n}: vencedor {r['fornecedor'][:40]} por R$ {r['preco']:.2f}.")
    if not av and antiga.get("atualizado") != nova.get("atualizado"):
        av.append("A licitação foi atualizada no PNCP. Confira os documentos.")
    return av


def avisos_de_prazo(f: dict, agora: datetime | None = None) -> list[str]:
    agora = agora or datetime.now()
    try:
        enc = datetime.fromisoformat((f.get("encerramento") or "")[:19])
    except ValueError:
        return []
    dias = (enc - agora).total_seconds() / 86400
    if 0 <= dias <= 3:
        return [f"Propostas encerram em {dias * 24:.0f} horas ({_br(f.get('encerramento'))})."]
    if dias < 0 and not f.get("tem_resultado"):
        return ["Prazo de propostas encerrado: acompanhe a sessão e o resultado."]
    return []


def _br(s: str | None) -> str:
    try:
        return datetime.fromisoformat((s or "")[:19]).strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return s or "-"
