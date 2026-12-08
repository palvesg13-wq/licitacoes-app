"""Cálculo de lucro e viabilidade de uma licitação para quem revende."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Parametros:
    aliquota_imposto: float = 0.06      # Simples Nacional, Anexo I (comércio) faixa inicial ~4% a 7,3%
    desagio_lance: float = 0.20         # quanto abaixo do valor estimado o lance vencedor costuma ficar
    margem_minima: float = 0.10         # lucro mínimo sobre a receita para valer a pena
    custo_fixo: float = 300.0           # certidões, plataforma, deslocamento, garantia, etc.
    meses_para_receber: float = 2.0     # prefeituras pagam em 30 a 90 dias
    juros_mensal: float = 0.02          # custo do capital de giro ao mês


@dataclass
class ItemCalc:
    numero: int
    descricao: str
    quantidade: float
    valor_unit_estimado: float          # teto informado pela prefeitura
    custo_unit: float | None = None     # menor orçamento recebido do fornecedor
    frete_total: float = 0.0            # frete do fornecedor até a entrega na prefeitura


@dataclass
class ResultadoItem:
    numero: int
    descricao: str
    quantidade: float
    teto_unit: float
    lance_unit: float
    custo_unit: float
    preco_minimo_unit: float            # menor lance que ainda dá a margem mínima
    lucro: float
    margem: float
    viavel: bool


@dataclass
class Resultado:
    itens: list[ResultadoItem] = field(default_factory=list)
    receita: float = 0.0
    custo_produtos: float = 0.0
    frete: float = 0.0
    impostos: float = 0.0
    custo_capital: float = 0.0
    custo_fixo: float = 0.0
    lucro: float = 0.0
    margem: float = 0.0
    viavel: bool = False
    sem_orcamento: list[int] = field(default_factory=list)


def calcular(itens: list[ItemCalc], p: Parametros) -> Resultado:
    res = Resultado(custo_fixo=p.custo_fixo)
    fator_capital = p.juros_mensal * p.meses_para_receber
    cotados = [i for i in itens if i.custo_unit is not None and i.quantidade > 0]
    res.sem_orcamento = [i.numero for i in itens if i.custo_unit is None]
    if not cotados:
        return res

    receita_total_lance = sum(i.quantidade * i.valor_unit_estimado * (1 - p.desagio_lance) for i in cotados)
    for i in cotados:
        lance = i.valor_unit_estimado * (1 - p.desagio_lance)
        receita = lance * i.quantidade
        custo = i.custo_unit * i.quantidade
        capital = (custo + i.frete_total) * fator_capital
        impostos = receita * p.aliquota_imposto
        # rateia o custo fixo pela receita de cada item
        fixo = p.custo_fixo * (receita / receita_total_lance) if receita_total_lance else 0.0
        lucro = receita - custo - i.frete_total - impostos - capital - fixo

        custo_unit_total = (custo + i.frete_total + capital + fixo) / i.quantidade
        denom = 1 - p.aliquota_imposto - p.margem_minima
        preco_min = custo_unit_total / denom if denom > 0 else float("inf")

        res.itens.append(ResultadoItem(
            numero=i.numero, descricao=i.descricao, quantidade=i.quantidade,
            teto_unit=i.valor_unit_estimado, lance_unit=round(lance, 4), custo_unit=i.custo_unit,
            preco_minimo_unit=round(preco_min, 4), lucro=round(lucro, 2),
            margem=round(lucro / receita, 4) if receita else 0.0,
            viavel=preco_min <= i.valor_unit_estimado and lucro / receita >= p.margem_minima if receita else False,
        ))
        res.receita += receita
        res.custo_produtos += custo
        res.frete += i.frete_total
        res.impostos += impostos
        res.custo_capital += capital

    res.lucro = res.receita - res.custo_produtos - res.frete - res.impostos - res.custo_capital - res.custo_fixo
    res.margem = res.lucro / res.receita if res.receita else 0.0
    res.viavel = res.margem >= p.margem_minima
    for k in ("receita", "custo_produtos", "frete", "impostos", "custo_capital", "lucro"):
        setattr(res, k, round(getattr(res, k), 2))
    res.margem = round(res.margem, 4)
    return res
