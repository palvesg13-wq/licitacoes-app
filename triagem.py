"""Triagem rápida das licitações (antes de abrir os itens): pontuação, prazo e plataforma."""
from __future__ import annotations

from datetime import datetime

import pncp

PLATAFORMAS = {
    "compras.gov.br": "Compras.gov.br", "comprasnet": "Compras.gov.br", "cnetmobile": "Compras.gov.br",
    "bll.org.br": "BLL", "bllcompras": "BLL", "licitanet": "Licitanet", "portaldecompraspublicas": "Portal de Compras Públicas",
    "bnc.org.br": "BNC", "bnccompras": "BNC", "licitardigital": "Licitar Digital", "licitacoes-e": "Licitações-e (BB)",
    "bbmnet": "BBMNET", "comprasbr": "ComprasBR", "ecustomize": "E-Customize", "sai.io": "SAI/IMAP",
    "betha": "Betha", "ipm": "IPM", "fiorilli": "Fiorilli", "portaldoprefeito": "Portal do Prefeito",
}
LIMITE_DISPENSA_2026 = 65_492.11   # Decreto 12.807/2025, art. 75, II
LIMITE_EXCLUSIVA_MEEPP = 80_000.00  # LC 123/2006, art. 48, I (por item)
SERVICO = ("servico", "prestacao", "contratacao de empresa", "locacao", "obra", "engenharia", "manutencao",
           "consultoria", "assessoria", "transporte", "evento", "show", "credenciamento", "leilao")
COMPRA = ("aquisicao", "fornecimento", "compra", "material", "materiais", "equipamento", "generos")


def plataforma(r: dict) -> str:
    link = (r.get("link_origem") or "").lower()
    for chave, nome in PLATAFORMAS.items():
        if chave in link:
            return nome
    sistema = (r.get("sistema") or "").lower()
    for chave, nome in PLATAFORMAS.items():
        if chave.split(".")[0] in sistema.replace(" ", ""):
            return nome
    return (r.get("sistema") or "").split(" ")[0][:20] or "-"


def dias_para_encerrar(r: dict, agora: datetime | None = None) -> float | None:
    try:
        enc = datetime.fromisoformat((r.get("encerramento") or "")[:19])
    except ValueError:
        return None
    return round(((enc - (agora or datetime.now())).total_seconds()) / 86400, 1)


def pontuar(r: dict, interesses: list[str] | None = None, agora: datetime | None = None) -> tuple[int, list[str]]:
    """Nota de 0 a 100 e os motivos, para ordenar a lista do que vale olhar primeiro."""
    p, motivos = 40, []
    obj = pncp.normalizar(r.get("objeto", ""))
    mod = r.get("modalidade_id")
    if mod == 8:
        p += 20
        motivos.append("dispensa: rápida e com menos concorrência")
    elif mod == 6:
        p += 10
    elif mod in (5, 7):
        p -= 10
        motivos.append("presencial: precisa ir à sessão")
    km = r.get("distancia_km") or 0
    p += 15 if km <= 50 else 10 if km <= 100 else 5 if km <= 150 else 0
    v = r.get("valor_estimado") or 0
    if 3_000 <= v <= 150_000:
        p += 15
    elif 150_000 < v <= 500_000:
        p += 8
    elif v > 1_000_000:
        p -= 10
        motivos.append("valor alto: habilitação e garantia pesadas")
    elif 0 < v < 3_000:
        p += 2
    if 0 < v <= LIMITE_EXCLUSIVA_MEEPP:
        motivos.append("até R$ 80 mil: costuma ser exclusiva ME/EPP")
    d = dias_para_encerrar(r, agora)
    if d is not None:
        if d < 1:
            p -= 30
            motivos.append("encerra em menos de 1 dia")
        elif d < 3:
            motivos.append(f"corra: encerra em {d:.0f} dias")
        elif d <= 15:
            p += 10
        else:
            p += 5
    if any(s in obj for s in SERVICO):
        p -= 15
        motivos.append("parece serviço, não produto")
    elif any(c in obj for c in COMPRA):
        p += 5
    if interesses and any(pncp.normalizar(i) in obj for i in interesses if i.strip()):
        p += 20
        motivos.insert(0, "combina com seus produtos de interesse")
    return max(0, min(100, p)), motivos


def deduplicar(regs: list[dict]) -> tuple[list[dict], int]:
    """Tira republicações: mesmo órgão, mesmo objeto e mesmo valor. Fica a publicação mais nova."""
    vistos: dict[tuple, dict] = {}
    for r in regs:
        chave = (r.get("cnpj"), pncp.normalizar(r.get("objeto", ""))[:200], round(float(r.get("valor_estimado") or 0)))
        atual = vistos.get(chave)
        if atual is None or (r.get("ano") or 0, r.get("sequencial") or 0) > (atual.get("ano") or 0,
                                                                              atual.get("sequencial") or 0):
            vistos[chave] = r
    unicos = list(vistos.values())
    ordem = {id(r): n for n, r in enumerate(regs)}
    unicos.sort(key=lambda r: ordem[id(r)])
    return unicos, len(regs) - len(unicos)
