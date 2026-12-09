"""Cálculo de lucro, custo máximo de aquisição e classificação de oportunidades."""
from __future__ import annotations

from dataclasses import dataclass, field

FATOR_ESTRADA = 1.3  # distância por estrada / distância em linha reta

VIAVEL, ARRISCADO, INVIAVEL, PENDENTE = "viável", "arriscado", "inviável", "pendente"
ROTULO = {VIAVEL: "🟢 Viável", ARRISCADO: "🟡 Arriscado", INVIAVEL: "🔴 Inviável", PENDENTE: "⚪ Falta cotar"}


@dataclass
class Parametros:
    aliquota_imposto: float = 0.06      # Simples Nacional, Anexo I (comércio): ~4% a 7,3% nas faixas iniciais
    desagio_lance: float = 0.20         # quanto abaixo do valor estimado o lance vencedor costuma ficar
    margem_minima: float = 0.10         # lucro mínimo sobre a receita para valer a pena
    custo_fixo: float = 300.0           # certidões, plataforma, garantia, etc. (por licitação)
    meses_para_receber: float = 2.0     # prefeituras pagam em 30 a 90 dias
    juros_mensal: float = 0.02          # custo do capital de giro ao mês
    embalagem_pct: float = 0.01         # embalagem e despesas operacionais, % da receita
    entrega_por_km: float = 1.50        # custo da entrega ao órgão por km rodado (ida e volta)
    margem_seguranca: float = 0.05      # margem até (mínima + segurança) é classificada como arriscada


@dataclass
class ItemCalc:
    numero: int
    descricao: str
    quantidade: float
    valor_unit_estimado: float          # teto informado pela prefeitura
    custo_unit: float | None = None     # menor orçamento recebido
    frete_total: float = 0.0            # frete do fornecedor
    fonte_varejo: bool = False          # orçamento veio de loja on-line (não confirmado com fornecedor)
    sigiloso: bool = False              # orçamento sigiloso: teto não é público


@dataclass
class ResultadoItem:
    numero: int
    descricao: str
    quantidade: float
    teto_unit: float
    lance_unit: float
    custo_max_unit: float               # quanto você pode pagar por unidade e ainda ter a margem mínima
    custo_unit: float | None
    preco_minimo_unit: float | None     # menor lance que ainda dá a margem mínima
    lucro: float | None
    margem: float | None
    status: str
    motivo: str = ""
    fonte_varejo: bool = False

    @property
    def viavel(self) -> bool:
        return self.status in (VIAVEL, ARRISCADO)


@dataclass
class Resultado:
    itens: list[ResultadoItem] = field(default_factory=list)
    receita: float = 0.0
    custo_produtos: float = 0.0
    frete: float = 0.0
    impostos: float = 0.0
    embalagem: float = 0.0
    entrega: float = 0.0
    custo_capital: float = 0.0
    custo_fixo: float = 0.0
    lucro: float = 0.0
    margem: float = 0.0
    status: str = PENDENTE
    riscos: list[str] = field(default_factory=list)
    sem_orcamento: list[int] = field(default_factory=list)

    @property
    def viavel(self) -> bool:
        return self.status in (VIAVEL, ARRISCADO)

    @property
    def cotados(self) -> list[ResultadoItem]:
        return [i for i in self.itens if i.custo_unit is not None]

    @property
    def capital(self) -> float:
        """Dinheiro que sai do bolso antes de a prefeitura pagar (só itens cotados)."""
        return round(self.custo_produtos + self.frete + self.entrega + self.embalagem + self.custo_fixo, 2)


def custo_entrega(p: Parametros, distancia_km: float) -> float:
    return round(p.entrega_por_km * distancia_km * FATOR_ESTRADA * 2, 2)


def calcular(itens: list[ItemCalc], p: Parametros, *, distancia_km: float = 0.0,
             srp: bool = False, riscos_extra: list[str] | None = None) -> Resultado:
    res = Resultado(custo_fixo=p.custo_fixo)
    fator = p.juros_mensal * p.meses_para_receber
    validos = [i for i in itens if i.quantidade > 0]
    entrega = custo_entrega(p, distancia_km)
    rateavel = p.custo_fixo + entrega
    receita_ref = sum(i.quantidade * i.valor_unit_estimado * (1 - p.desagio_lance) for i in validos)
    livre = 1 - p.aliquota_imposto - p.margem_minima - p.embalagem_pct

    for i in validos:
        lance = i.valor_unit_estimado * (1 - p.desagio_lance)
        receita = lance * i.quantidade
        fixo = rateavel * receita / receita_ref if receita_ref else 0.0
        custo_max = max((receita * livre - i.frete_total - fixo) / (i.quantidade * (1 + fator)), 0.0)

        if i.custo_unit is None:
            res.sem_orcamento.append(i.numero)
            res.itens.append(ResultadoItem(i.numero, i.descricao, i.quantidade, i.valor_unit_estimado,
                                           round(lance, 4), round(custo_max, 2), None, None, None, None, PENDENTE,
                                           "Sem orçamento ainda."))
            continue

        custo = i.custo_unit * i.quantidade
        capital = (custo + i.frete_total) * fator
        impostos = receita * p.aliquota_imposto
        embal = receita * p.embalagem_pct
        lucro = receita - custo - i.frete_total - impostos - embal - capital - fixo
        margem = lucro / receita if receita else 0.0
        denom = 1 - p.aliquota_imposto - p.margem_minima - p.embalagem_pct
        preco_min = (custo + i.frete_total + capital + fixo) / i.quantidade / denom if denom > 0 else float("inf")

        if i.custo_unit > custo_max + 1e-9 or not receita:
            status, motivo = INVIAVEL, f"Custo acima do máximo de {custo_max:.2f} por unidade."
        elif margem < p.margem_minima + p.margem_seguranca:
            status, motivo = ARRISCADO, "Margem apertada: pouca folga para o lance."
        elif i.fonte_varejo:
            status, motivo = ARRISCADO, "Preço de loja on-line: confirme estoque, quantidade e nota para CNPJ."
        elif i.sigiloso:
            status, motivo = ARRISCADO, "Orçamento sigiloso: o teto real não é público."
        else:
            status, motivo = VIAVEL, ""

        res.itens.append(ResultadoItem(i.numero, i.descricao, i.quantidade, i.valor_unit_estimado, round(lance, 4),
                                       round(custo_max, 2), i.custo_unit, round(preco_min, 4), round(lucro, 2),
                                       round(margem, 4), status, motivo, i.fonte_varejo))
        res.receita += receita
        res.custo_produtos += custo
        res.frete += i.frete_total
        res.impostos += impostos
        res.embalagem += embal
        res.custo_capital += capital

    cot = res.cotados
    if not cot:
        return res
    # na licitação inteira, o custo fixo e a entrega entram por completo (só uma viagem)
    res.entrega = entrega
    res.lucro = (res.receita - res.custo_produtos - res.frete - res.impostos - res.embalagem
                 - res.custo_capital - res.custo_fixo - res.entrega)
    res.margem = res.lucro / res.receita if res.receita else 0.0
    for k in ("receita", "custo_produtos", "frete", "impostos", "embalagem", "custo_capital", "lucro"):
        setattr(res, k, round(getattr(res, k), 2))
    res.margem = round(res.margem, 4)

    riscos = list(riscos_extra or [])
    inviaveis = [i.numero for i in cot if i.status == INVIAVEL]
    if inviaveis:
        riscos.append(f"Itens inviáveis (não cote): {', '.join(map(str, inviaveis))}.")
    if res.sem_orcamento:
        riscos.append(f"Itens sem orçamento: {', '.join(map(str, res.sem_orcamento))}.")
    if any(i.fonte_varejo for i in validos if i.custo_unit is not None):
        riscos.append("Há preços só de loja on-line: confirme com fornecedor antes da disputa.")
    if any(i.sigiloso for i in validos):
        riscos.append("Há itens com orçamento sigiloso.")
    if srp:
        riscos.append("Registro de preços: a prefeitura não é obrigada a comprar toda a quantidade.")
    if distancia_km * FATOR_ESTRADA > 300:
        riscos.append(f"Entrega longe: cerca de {distancia_km * FATOR_ESTRADA:.0f} km por estrada.")
    res.riscos = riscos

    if res.margem < p.margem_minima:
        res.status = INVIAVEL
    elif res.margem < p.margem_minima + p.margem_seguranca or riscos:
        res.status = ARRISCADO
    else:
        res.status = VIAVEL
    return res


# Três cenários: só mudam as premissas que mais variam na prática (lance e preço de compra).
CENARIOS = {
    "Conservador": {"desagio": +0.10, "custo": +0.10, "frete": +0.20,
                    "explica": "lance 10 pontos mais baixo, produtos 10% e frete 20% mais caros"},
    "Realista": {"desagio": 0.0, "custo": 0.0, "frete": 0.0, "explica": "premissas das Configurações"},
    "Otimista": {"desagio": -0.10, "custo": -0.05, "frete": 0.0,
                 "explica": "lance 10 pontos mais alto e produtos 5% mais baratos"},
}


def cenarios(itens: list[ItemCalc], p: Parametros, **kw) -> dict[str, Resultado]:
    from dataclasses import replace
    out = {}
    for nome, c in CENARIOS.items():
        p2 = replace(p, desagio_lance=min(max(p.desagio_lance + c["desagio"], 0.0), 0.9))
        its = [replace(i, custo_unit=None if i.custo_unit is None else i.custo_unit * (1 + c["custo"]),
                       frete_total=i.frete_total * (1 + c["frete"])) for i in itens]
        out[nome] = calcular(its, p2, **kw)
    return out
