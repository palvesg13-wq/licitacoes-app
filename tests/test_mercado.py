import io
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import mercado as me  # noqa: E402
from decisao import ANALISAR, DESCARTAR, PARTICIPAR  # noqa: E402
from viabilidade import Parametros  # noqa: E402

AGORA = datetime(2026, 12, 9, 12)


def _planilha_me() -> io.BytesIO:
    """Imita a planilha que o portal do ME exporta (aba ME_RfqItems, nomes em inglês)."""
    itens = pd.DataFrame([
        {"Quotation Id": 987654, "Item Line in Quotation": 1, "Description - Item Name": "Luva nitrílica M",
         "Description - Complement": "caixa com 100", "UM": "CX", "Quant.": 40, "Estimated Unit Price": 35.0,
         "Last Buy Gross Unit Price": 33.0, "Company Name": "Frigorífico X", "Center Name": "Itapetinga-BA",
         "Canceled?": "False"},
        {"Quotation Id": 987654, "Item Line in Quotation": 2, "Description - Item Name": "Touca descartável",
         "Description - Complement": None, "UM": "PCT", "Quant.": "1.000", "Estimated Unit Price": None,
         "Last Buy Gross Unit Price": "12,50", "Company Name": "Frigorífico X", "Center Name": "Itapetinga-BA",
         "Canceled?": "False"},
        {"Quotation Id": 987654, "Item Line in Quotation": 3, "Description - Item Name": "Item cancelado",
         "UM": "UN", "Quant.": 5, "Canceled?": "True"},
        {"Quotation Id": 111, "Item Line in Quotation": 1, "Description - Item Name": "Bota PVC",
         "UM": "PAR", "Quant.": 10, "Estimated Unit Price": 60, "Company Name": "Laticínio Y", "Canceled?": "False"},
    ])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        pd.DataFrame([{"Quotation Id": 987654, "Title": "EPI"}]).to_excel(xw, index=False, sheet_name="ME_RfqHeader")
        itens.to_excel(xw, index=False, sheet_name="ME_RfqItems")
    buf.seek(0)
    return buf


def test_importa_planilha_do_me():
    ops = me.importar(_planilha_me(), "cotacao.xlsx")
    assert len(ops) == 2
    op = next(o for o in ops if o["cotacao"] == "987654")
    assert op["comprador"] == "Frigorífico X" and op["local"] == "Itapetinga-BA"
    assert [i["numero"] for i in op["itens"]] == [1, 2]          # cancelado fica de fora
    assert op["itens"][0]["descricao"] == "Luva nitrílica M - caixa com 100"
    assert op["itens"][0]["preco_ref"] == 35.0 and op["itens"][0]["ref_origem"] == "estimado pelo comprador"
    assert op["itens"][1]["quantidade"] == 1000                 # "1.000" brasileiro
    assert op["itens"][1]["preco_ref"] == 12.5 and op["itens"][1]["ref_origem"] == "última compra"


def test_importa_modelo_e_csv():
    ops = me.importar(io.BytesIO(me.planilha_modelo()), "modelo.xlsx")
    assert len(ops) == 1 and ops[0]["itens"][0]["custo_unit"] == 21.5
    csv = "Cotação;Empresa;Descrição;Quantidade;Preço estimado (R$);Meu custo (R$)\n9;ACME;Papel A4;20;25,90;18\n"
    ops = me.importar(io.BytesIO(csv.encode("utf-8")), "x.csv")
    assert ops[0]["comprador"] == "ACME" and ops[0]["itens"][0]["preco_ref"] == 25.9


def _op(**kw):
    op = me.nova_oportunidade(cotacao="1", comprador="ACME", encerramento="2026-12-12T17:00:00", prazo_pag=30)
    op["itens"] = [{"numero": 1, "descricao": "Papel A4", "unidade": "CX", "quantidade": 100, "preco_ref": 30.0,
                    "custo_unit": 18.0, "frete_total": 50.0, "fornecedor": "Dist. Z"}]
    op.update(kw)
    return op


def test_lucro_e_participar():
    op = _op()
    res = me.calcular_op(op, Parametros(), me.B2B_PADRAO)
    assert res.receita == 2850.0                                 # 30 com 5% de desconto x 100
    assert res.lucro > 0 and res.margem > 0.15
    av = me.avaliar(res, op, agora=AGORA)
    assert av.recomendacao == PARTICIPAR and av.score >= 70
    assert "mínimo" in me.texto_resposta(op, res)


def test_sem_preco_de_referencia_pede_analise():
    op = _op()
    op["itens"][0]["preco_ref"] = None
    av = me.avaliar(me.calcular_op(op, Parametros(), me.B2B_PADRAO), op, agora=AGORA)
    assert av.recomendacao == ANALISAR


def test_prazo_vencido_e_custo_alto_descartam():
    op = _op(encerramento="2026-12-01T10:00:00")
    assert me.avaliar(me.calcular_op(op, Parametros(), me.B2B_PADRAO), op, agora=AGORA).recomendacao == DESCARTAR
    op = _op()
    op["itens"][0]["custo_unit"] = 29.0
    assert me.avaliar(me.calcular_op(op, Parametros(), me.B2B_PADRAO), op, agora=AGORA).recomendacao == DESCARTAR
