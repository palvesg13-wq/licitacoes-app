"""Score de 0 a 100 e recomendação final: PARTICIPAR, ANALISAR MELHOR ou DESCARTAR.

Tudo por regras simples (sem IA): cada critério tem um peso visível e uma explicação.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from viabilidade import INVIAVEL, Resultado

PARTICIPAR, ANALISAR, DESCARTAR = "PARTICIPAR", "ANALISAR MELHOR", "DESCARTAR"
COR = {PARTICIPAR: ("#DCFCE7", "#166534"), ANALISAR: ("#FEF3C7", "#92400E"), DESCARTAR: ("#FEE2E2", "#991B1B")}

PESOS = {
    "Lucratividade": 30,
    "Preços encontrados": 20,
    "Riscos do edital": 15,
    "Capital necessário": 10,
    "Prazo": 10,
    "Documentação": 10,
    "Perfil da empresa": 5,
}


@dataclass
class Criterio:
    nome: str
    peso: int
    pontos: float
    explica: str
    estimado: bool = False   # True quando falta informação e a nota é provisória


@dataclass
class Avaliacao:
    score: int
    recomendacao: str
    criterios: list[Criterio] = field(default_factory=list)
    motivos: list[str] = field(default_factory=list)   # por que essa recomendação
    falta: list[str] = field(default_factory=list)     # o que fazer para decidir melhor


def _dias(lic: dict, agora: datetime) -> float | None:
    try:
        return (datetime.fromisoformat((lic.get("encerramento") or "")[:19]) - agora).total_seconds() / 86400
    except ValueError:
        return None


def avaliar(res: Resultado, lic: dict, leitura: dict | None = None, *, me_epp: bool = True,
            capital_disponivel: float = 0.0, margem_minima: float = 0.10,
            exclusiva_me_epp: bool = False, margem_seguranca: float = 0.05,
            agora: datetime | None = None) -> Avaliacao:
    agora = agora or datetime.now()
    leitura = leitura or {}
    c: list[Criterio] = []
    impeditivos: list[str] = []
    falta: list[str] = []
    n_itens = len(res.itens)
    cot = res.cotados

    # 1. Lucratividade: margem dos itens cotados. Sem orçamento, não inventa: nota zero.
    p = PESOS["Lucratividade"]
    if not cot:
        c.append(Criterio("Lucratividade", p, 0, "Sem orçamento: não dá para saber o lucro.", True))
    else:
        frac = max(0.0, min(1.0, res.margem / max(margem_minima * 2.5, 0.01)))
        c.append(Criterio("Lucratividade", p, round(p * frac, 1),
                          f"Margem de {res.margem * 100:.1f}% e lucro de R$ {res.lucro:,.0f} "
                          f"(nota máxima a partir de {margem_minima * 250:.0f}%).".replace(",", ".")))

    # 2. Preços encontrados: quantos itens têm custo; preço de loja vale 70%.
    p = PESOS["Preços encontrados"]
    if n_itens:
        varejo = sum(1 for i in cot if i.fonte_varejo)
        firmes = len(cot) - varejo
        frac = (firmes + 0.7 * varejo) / n_itens
        txt = f"{len(cot)} de {n_itens} itens com preço"
        if varejo:
            txt += f" ({varejo} só de loja on-line)"
        c.append(Criterio("Preços encontrados", p, round(p * frac, 1), txt + "."))
        if len(cot) < n_itens:
            falta.append(f"Cotar {n_itens - len(cot)} itens sem preço.")
        if varejo:
            falta.append("Confirmar com fornecedor os preços de loja on-line.")
    else:
        c.append(Criterio("Preços encontrados", p, 0, "Itens ainda não baixados.", True))
        falta.append("Carregar os itens da licitação.")

    # 3. Riscos do edital (lido pela IA). Sem leitura: meia nota, marcada como estimativa.
    p = PESOS["Riscos do edital"]
    if leitura:
        riscos = leitura.get("riscos") or []
        imp = leitura.get("impeditivos") or []
        impeditivos += [f"Edital: {x}" for x in imp]
        pts = max(0.0, p - 3 * len(riscos) - 6 * len(imp))
        c.append(Criterio("Riscos do edital", p, pts,
                          f"{len(riscos)} riscos e {len(imp)} possíveis impedimentos apontados na leitura."))
    else:
        c.append(Criterio("Riscos do edital", p, p / 2, "Edital ainda não lido: nota provisória.", True))
        falta.append("Ler o edital (botão 🤖) para ver exigências e riscos.")

    # 4. Capital necessário: comparado ao que você informou ter, ou a faixas padrão.
    p = PESOS["Capital necessário"]
    cap = res.capital if cot else 0.0
    if not cot:
        c.append(Criterio("Capital necessário", p, p / 2, "Sem orçamento: capital ainda desconhecido.", True))
    elif capital_disponivel > 0:
        frac = 1.0 if cap <= capital_disponivel * 0.5 else 0.5 if cap <= capital_disponivel else 0.0
        c.append(Criterio("Capital necessário", p, p * frac,
                          f"Precisa de R$ {cap:,.0f}; você informou R$ {capital_disponivel:,.0f}.".replace(",", ".")))
        if cap > capital_disponivel:
            impeditivos.append(f"Precisa de R$ {cap:,.0f} em caixa, mais do que você tem disponível."
                               .replace(",", "."))
    else:
        frac = 1.0 if cap <= 20_000 else 0.6 if cap <= 80_000 else 0.2
        c.append(Criterio("Capital necessário", p, p * frac,
                          f"Precisa de R$ {cap:,.0f} até receber (informe seu capital em Configurações)."
                          .replace(",", ".")))

    # 5. Prazo até encerrar as propostas.
    p = PESOS["Prazo"]
    d = _dias(lic, agora)
    if d is None:
        c.append(Criterio("Prazo", p, p / 2, "Data de encerramento não informada.", True))
    elif d < 0:
        c.append(Criterio("Prazo", p, 0, "Propostas já encerradas."))
        impeditivos.append("O prazo de propostas já acabou.")
    else:
        frac = 1.0 if d >= 5 else 0.6 if d >= 2 else 0.2
        c.append(Criterio("Prazo", p, p * frac, f"Faltam {d:.1f} dias para encerrar."))

    # 6. Documentação: quantos documentos e exigências técnicas/financeiras pesadas.
    p = PESOS["Documentação"]
    if leitura:
        docs = len(leitura.get("habilitacao") or [])
        tec = leitura.get("qualificacao_tecnica") or []
        eco = leitura.get("qualificacao_economica") or []
        amostra = bool(leitura.get("exige_amostra")) or any(i.get("exige_amostra") for i in leitura.get("itens", []))
        pts = p - max(0, docs - 8) * 0.5 - (3 if tec else 0) - (3 if eco else 0) - (2 if amostra else 0)
        partes = [f"{docs} documentos"] + (["atestado técnico"] if tec else []) + \
                 (["exigência financeira"] if eco else []) + (["amostra"] if amostra else [])
        c.append(Criterio("Documentação", p, max(0.0, pts), "Pede " + ", ".join(partes) + "."))
    else:
        c.append(Criterio("Documentação", p, p / 2, "Edital ainda não lido: nota provisória.", True))

    # 7. Perfil: exclusividade ME/EPP.
    p = PESOS["Perfil da empresa"]
    excl = (leitura.get("exclusivo_me_epp") or "").lower()
    exclusiva = exclusiva_me_epp or ("exclusiv" in excl and not excl.startswith(("não", "nao")))
    if exclusiva and not me_epp:
        c.append(Criterio("Perfil da empresa", p, 0, "Exclusiva para ME/EPP e sua empresa não é."))
        impeditivos.append("Licitação exclusiva para ME/EPP.")
    elif exclusiva:
        c.append(Criterio("Perfil da empresa", p, p, "Exclusiva para ME/EPP: menos concorrentes grandes."))
    else:
        c.append(Criterio("Perfil da empresa", p, p * 0.8, "Sem restrição de porte identificada."))

    score = int(round(sum(x.pontos for x in c)))
    motivos: list[str] = []
    if impeditivos:
        rec, motivos = DESCARTAR, impeditivos
    elif cot and res.status == INVIAVEL:
        rec, motivos = DESCARTAR, [f"Margem de {res.margem * 100:.1f}%, abaixo da mínima."]
    elif (cot and len(cot) == n_itens and leitura and score >= 70 and not falta
          and res.margem >= margem_minima + margem_seguranca
          and all(i.status != INVIAVEL for i in cot)):
        rec, motivos = PARTICIPAR, ["Todos os itens com preço, margem boa e edital sem impedimentos."]
    elif score < 35 and cot:
        rec, motivos = DESCARTAR, ["Nota baixa em vários critérios."]
    else:
        rec = ANALISAR
        if cot and res.margem < margem_minima + margem_seguranca:
            motivos.append(f"Margem de {res.margem * 100:.1f}%: pouca folga.")
        motivos += falta[:] or [r for r in res.riscos[:2]] or ["Riscos a conferir."]
    return Avaliacao(score, rec, c, motivos, falta)
