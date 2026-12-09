import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fornecedores as fz  # noqa: E402
import pncp  # noqa: E402
from viabilidade import ItemCalc, Parametros, calcular  # noqa: E402

# Registro real devolvido pelo PNCP em 07/12/2026 (resumido)
REG = {
    "anoCompra": 2026, "sequencialCompra": 34, "modalidadeId": 6, "modalidadeNome": "Pregão - Eletrônico",
    "numeroControlePNCP": "14210389000104-1-000034/2026",
    "objetoCompra": "Aquisição de uniformes personalizados ",
    "orgaoEntidade": {"cnpj": "14210389000104", "esferaId": "M", "razaoSocial": "MUNICIPIO DE IBIRAPUA"},
    "unidadeOrgao": {"codigoIbge": "2912806", "municipioNome": "Ibirapuã", "ufSigla": "BA"},
    "dataEncerramentoProposta": "2026-12-31T00:00:00", "valorTotalEstimado": 567294, "srp": True,
    "linkSistemaOrigem": "sai.io.org.br/site/PublicadoPncp/156444",
}


def test_raio_itapetinga():
    mun = pncp.carregar_municipios()
    centro = mun["2916401"]
    raio = pncp.municipios_no_raio(mun, centro, 300)
    assert "2933307" in raio            # Vitória da Conquista (~90 km)
    assert "2914802" in raio            # Itabuna
    assert "2927408" not in raio        # Salvador (~400 km)
    assert pncp.ufs_no_raio(mun, raio) == ["BA", "MG"]
    assert raio["2916401"] == 0


def test_resumir_e_filtrar():
    mun = pncp.carregar_municipios()
    raio = pncp.municipios_no_raio(mun, mun["2916401"], 300)
    r = pncp.resumir(REG, raio)
    assert r is not None and r["municipio"] == "Ibirapuã"
    assert r["link_pncp"] == "https://pncp.gov.br/app/editais/14210389000104/2026/34"
    agora = datetime(2026, 12, 8)
    assert pncp.filtrar([r], palavras="UNIFORME", agora=agora)
    assert not pncp.filtrar([r], excluir="uniformes", agora=agora)
    assert not pncp.filtrar([r], modalidades=[8], agora=agora)
    assert not pncp.filtrar([r], agora=datetime(2027, 1, 2))
    fora = dict(REG, unidadeOrgao={"codigoIbge": "2927408"})
    assert pncp.resumir(fora, raio) is None


def test_viabilidade():
    p = Parametros(aliquota_imposto=0.06, desagio_lance=0.20, margem_minima=0.10, custo_fixo=0,
                   meses_para_receber=0, juros_mensal=0, embalagem_pct=0)
    itens = [ItemCalc(1, "Camisa", 100, 33.0, custo_unit=18.0, frete_total=100.0),
             ItemCalc(2, "Bermuda", 50, 37.0, custo_unit=None)]
    r = calcular(itens, p)
    # receita = 100 * 26,40 = 2640; custo 1800; frete 100; imposto 158,40
    assert r.receita == 2640.0
    assert r.lucro == round(2640 - 1800 - 100 - 158.4, 2)
    assert r.viavel and r.status == "arriscado"   # item 2 ainda sem orçamento
    assert r.sem_orcamento == [2]
    # lance mínimo: (18 + 1) / (1 - 0,06 - 0,10)
    assert abs(r.itens[0].preco_minimo_unit - 19 / 0.84) < 1e-3


def test_inviavel_quando_custo_alto():
    r = calcular([ItemCalc(1, "X", 10, 10.0, custo_unit=9.0)], Parametros())
    assert not r.viavel and r.lucro < 0


def test_pedido_sem_licitacao():
    assunto, corpo = fz.texto_pedido_orcamento(
        [{"descricao": "Camisa PV", "quantidade": 2850, "unidade": "Unidade"}],
        empresa="ACME", contato="Pedro", cidade_entrega="Itapetinga-BA")
    texto = (assunto + corpo).lower()
    for proibida in ("licita", "pregão", "pregao", "edital", "prefeitura", "órgão"):
        assert proibida not in texto
    assert "2.850" in corpo and "Itapetinga-BA" in corpo
    assert fz.link_whatsapp("(77) 99999-0000", "oi").startswith("https://wa.me/5577999990000")


def test_extrair_json():
    t = 'Aqui:\n```json\n[{"nome": "Dist A", "email": "a@a.com"}, {"x": 1}]\n```'
    assert fz.extrair_json(t) == [{"nome": "Dist A", "email": "a@a.com"}]
    assert fz.extrair_json("nada") == []


class _Resp:
    def __init__(self, j, status=200):
        import json
        self.status_code, self._j, self.content = status, j, json.dumps(j).encode()

    def json(self):
        return self._j

    def raise_for_status(self):
        pass


class _Sess:
    """Simula o PNCP: UF com 3 páginas; municípios com 1 registro cada."""
    def __init__(self, paginas_uf):
        self.headers, self.chamadas, self.paginas_uf = {}, [], paginas_uf

    def get(self, url, params=None, timeout=None):
        self.chamadas.append(dict(params))
        if "uf" in params:
            return _Resp({"data": [dict(REG, numeroControlePNCP=f"uf-{params['pagina']}")],
                          "totalPaginas": self.paginas_uf})
        return _Resp({"data": [dict(REG, numeroControlePNCP=f"m-{params['codigoMunicipioIbge']}")],
                      "totalPaginas": 1})


def test_varrer_usa_paginas_da_uf_quando_menor():
    s = _Sess(paginas_uf=3)
    cli = pncp.PNCP(pausa=0, session=s)
    regs = cli.varrer_regiao("BA", ["1", "2", "3", "4", "5"])
    assert sorted(r["numeroControlePNCP"] for r in regs) == ["uf-1", "uf-2", "uf-3"]


def test_varrer_usa_municipios_quando_menor():
    s = _Sess(paginas_uf=60)
    cli = pncp.PNCP(pausa=0, session=s)
    regs = cli.varrer_regiao("MG", ["1", "2"])
    assert sorted(r["numeroControlePNCP"] for r in regs) == ["m-1", "m-2"]


def test_planilha_ida_e_volta(tmp_path):
    import openpyxl
    itens = [{"descricao": "Camisa PV", "quantidade": 2850, "unidade": "Unidade"},
             {"descricao": "Bermuda", "quantidade": 800, "unidade": "Unidade"}]
    dados = fz.planilha_cotacao(itens, "ACME")
    arq = tmp_path / "p.xlsx"
    arq.write_bytes(dados)
    wb = openpyxl.load_workbook(arq)
    ws = wb.active
    texto = " ".join(str(c.value) for row in ws.iter_rows() for c in row if c.value).lower()
    assert "licita" not in texto and "edital" not in texto
    ws["E4"] = "19,50"   # fornecedor digita como texto
    ws["E5"] = 21.0
    ws["F5"] = "Marca Y"
    wb.save(arq)
    lidos = fz.ler_planilha_cotacao(arq)
    assert lidos[1]["preco"] == 19.5 and lidos[2]["preco"] == 21.0 and "Marca Y" in lidos[2]["obs"]


def test_email_varios_e_rateio():
    link = fz.link_email_varios(["a@x.com", "b@y.com"], "Assunto", "Corpo")
    assert link.startswith("mailto:?bcc=a@x.com,b@y.com&subject=")
    assert fz.ratear_frete(100, [(1, 300), (2, 100)]) == {1: 75.0, 2: 25.0}


def test_links_varejo():
    l = fz.links_varejo("Camisa em malha PV - 67% Poliester e 33% Viscose gola V - Pintura peito")
    assert l["Amazon"].startswith("https://www.amazon.com.br/s?k=Camisa+em+malha+PV")
    assert l["Mercado Livre"].startswith("https://lista.mercadolivre.com.br/camisa-em-malha-pv")
    assert l["Magalu"].startswith("https://www.magazineluiza.com.br/busca/camisa%20em%20malha")


def test_precos_varejo_filtra_resposta(monkeypatch):
    resposta = '''```json
[{"item": 1, "loja": "Amazon", "produto": "Camisa PV", "preco_unit": 18.9, "url": "https://www.amazon.com.br/dp/X", "obs": ""},
 {"item": 2, "loja": "Magalu", "produto": "Bermuda", "preco_unit": "abc", "url": "https://m.com/p"},
 {"item": 9, "loja": "ML", "produto": "?", "preco_unit": 5, "url": "https://x"},
 {"item": 2, "loja": "ML", "produto": "Bermuda", "preco_unit": 25, "url": "busca"}]
```'''
    monkeypatch.setattr(fz, "_chamar_claude", lambda *a, **k: resposta)
    itens = [{"pos": 10, "descricao": "Camisa"}, {"pos": 20, "descricao": "Bermuda"}]
    r = fz.buscar_precos_varejo(itens, api_key="x")
    assert r == [{"pos": 10, "loja": "Amazon", "produto": "Camisa PV", "preco": 18.9,
                  "url": "https://www.amazon.com.br/dp/X", "obs": ""}]


def test_atualizador_ponta_a_ponta(tmp_path):
    import functools
    import http.server
    import json
    import shutil
    import threading

    import atualizador as at
    servidor_dir, local = tmp_path / "srv", tmp_path / "local"
    for d in (servidor_dir, local):
        d.mkdir()
        (d / "app.py").write_text("print('v1')")
    (local / "versao.json").write_text(json.dumps(at.gerar_manifesto(local, versao=1)))
    (local / "dados").mkdir()
    (local / "dados" / "app.db").write_text("MEUS DADOS")
    # publica a versão 2
    (servidor_dir / "app.py").write_text("print('v2')")
    (servidor_dir / "pncp.py").write_text("x = 1")
    (servidor_dir / "malicioso.bat").write_text("del *")
    m = at.gerar_manifesto(servidor_dir, versao=2)
    m["arquivos"]["malicioso.bat"] = at.sha256(servidor_dir / "malicioso.bat")
    (servidor_dir / "versao.json").write_text(json.dumps(m))

    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(servidor_dir))
    h.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    try:
        assert at.atualizar(local, url, instalar_pip=False) == ["app.py", "pncp.py"]
        assert (local / "app.py").read_text() == "print('v2')"
        assert not (local / "malicioso.bat").exists()
        assert (local / "dados" / "app.db").read_text() == "MEUS DADOS"
        assert at.versao_local(local) == 2
        assert at.atualizar(local, url, instalar_pip=False) == []   # já em dia
        # arquivo corrompido no servidor: não troca nada
        m["versao"] = 3
        m["arquivos"]["app.py"] = "0" * 64
        (servidor_dir / "versao.json").write_text(json.dumps(m))
        assert at.atualizar(local, url, instalar_pip=False) == []
        assert at.versao_local(local) == 2
    finally:
        srv.shutdown()
    # sem internet
    assert at.atualizar(local, "http://127.0.0.1:9/", instalar_pip=False) == []
    shutil.rmtree(servidor_dir)


def test_exemplo_do_pedro_cadeiras():
    # 100 cadeiras vendidas a R$ 165 (teto R$ 180): compra 10.500, frete 600, imposto 825,
    # entrega 400, embalagem 175 -> lucro 4.000 e margem 24,24%
    p = Parametros(aliquota_imposto=0.05, desagio_lance=1 - 165 / 180, margem_minima=0.10, custo_fixo=400,
                   meses_para_receber=0, juros_mensal=0, embalagem_pct=175 / 16500, margem_seguranca=0.05)
    r = calcular([ItemCalc(1, "Cadeira", 100, 180.0, custo_unit=105.0, frete_total=600.0)], p)
    assert r.receita == 16500.0 and r.impostos == 825.0 and r.embalagem == 175.0
    assert r.lucro == 4000.0 and r.margem == 0.2424
    assert r.status == "viável"
    it = r.itens[0]
    assert it.custo_max_unit == 128.5
    # a R$ 140 a cadeira não vale a pena
    r2 = calcular([ItemCalc(1, "Cadeira", 100, 180.0, custo_unit=140.0, frete_total=600.0)], p)
    assert r2.itens[0].status == "inviável" and r2.status == "inviável"


def test_custo_maximo_sem_orcamento_e_riscos():
    p = Parametros(custo_fixo=0, embalagem_pct=0, juros_mensal=0)
    r = calcular([ItemCalc(1, "X", 10, 100.0)], p)
    assert r.status == "pendente" and r.itens[0].custo_max_unit == round(80 * (1 - 0.06 - 0.10), 2)
    r = calcular([ItemCalc(1, "X", 1000, 100.0, custo_unit=30.0, fonte_varejo=True)], p, srp=True, distancia_km=280)
    assert r.status == "arriscado" and r.itens[0].status == "arriscado"
    assert any("Registro de preços" in x for x in r.riscos) and any("longe" in x for x in r.riscos)
    assert r.entrega == round(1.5 * 280 * 1.3 * 2, 2)


def test_edital_pdf_e_zip():
    import io
    import zipfile

    import edital
    pdf = b"%PDF-1.4 conteudo"
    assert edital.extrair_pdf(pdf) == pdf
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("anexo.pdf", b"%PDF pequeno")
        z.writestr("edital.pdf", b"%PDF " + b"x" * 100)
        z.writestr("leia.txt", b"oi")
    assert edital.extrair_pdf(buf.getvalue()).startswith(b"%PDF x")
    import pytest
    with pytest.raises(ValueError):
        edital.extrair_pdf(b"\xd0\xcf\x11\xe0 doc antigo")
    arqs = [{"titulo": "Termo", "tipoDocumentoNome": "Termo de Referência", "statusAtivo": True},
            {"titulo": "Edital PE", "tipoDocumentoNome": "Edital", "statusAtivo": True}]
    assert edital.escolher_edital(arqs)["titulo"] == "Edital PE"


def test_historico_com_pncp_simulado():
    import historico

    class S:
        headers = {}

        def get(self, url, params=None, timeout=None):
            if url.endswith("/search/"):
                return _Resp({"items": [
                    {"tem_resultado": True, "item_url": "/compras/111/2026/5", "municipio_nome": "Jequié", "uf": "BA"},
                    {"tem_resultado": False, "item_url": "/compras/222/2026/6"}]})
            if url.endswith("/itens"):
                return _Resp([
                    {"numeroItem": 1, "descricao": "CADEIRA DE ESCRITORIO giratoria com bracos", "temResultado": True,
                     "valorUnitarioEstimado": 200.0, "quantidade": 10, "unidadeMedida": "UN"},
                    {"numeroItem": 2, "descricao": "Papel A4 resma", "temResultado": True,
                     "valorUnitarioEstimado": 30.0, "quantidade": 10, "unidadeMedida": "UN"}])
            if url.endswith("/itens/1/resultados"):
                return _Resp([{"valorUnitarioHomologado": 150.0, "quantidadeHomologada": 10,
                               "nomeRazaoSocialFornecedor": "Moveis X", "dataResultado": "2026-11-01"}])
            raise AssertionError(url)

    h = historico.historico_item("Cadeira de escritório giratória com braços", pncp.PNCP(pausa=0, session=S()))
    assert len(h["registros"]) == 1
    r = h["registros"][0]
    assert r["preco_vencedor"] == 150.0 and r["local"] == "Jequié-BA"
    assert h["resumo"]["mediana"] == 150.0 and h["resumo"]["desagio_mediano"] == 0.25


def test_acompanhamento():
    import acompanhamento as ac
    lic = {"cnpj": "1", "ano": 2026, "sequencial": 5, "encerramento": "2026-12-10T09:00:00"}

    class S:
        headers = {}

        def __init__(self, resultado):
            self.resultado = resultado

        def get(self, url, params=None, timeout=None):
            if url.endswith("/compras/2026/5"):
                return _Resp({"situacaoCompraNome": "Homologada" if self.resultado else "Divulgada no PNCP",
                              "dataEncerramentoProposta": "2026-12-10T09:00:00", "existeResultado": self.resultado,
                              "dataAtualizacaoGlobal": "x" if self.resultado else "y"})
            if url.endswith("/arquivos"):
                docs = [{"tipoDocumentoNome": "Edital", "titulo": "Edital.pdf"}]
                if self.resultado:
                    docs.append({"tipoDocumentoNome": "Esclarecimento", "titulo": "Resposta 1.pdf"})
                return _Resp(docs)
            if url.endswith("/itens/1/resultados"):
                return _Resp([{"nomeRazaoSocialFornecedor": "Loja Z", "valorUnitarioHomologado": 99.5}])
            raise AssertionError(url)

    f1 = ac.foto(pncp.PNCP(pausa=0, session=S(False)), lic, [1])
    f2 = ac.foto(pncp.PNCP(pausa=0, session=S(True)), lic, [1])
    av = ac.comparar(f1, f2)
    assert any("Situação mudou" in a for a in av)
    assert any("Esclarecimento" in a for a in av)
    assert any("Loja Z" in a and "99.50" in a for a in av)
    assert ac.comparar(None, f2) == []
    assert ac.avisos_de_prazo(f1, datetime(2026, 12, 9, 9)) == ["Propostas encerram em 24 horas (10/12/2026 09:00)."]


def test_custos_e_limite(tmp_path, monkeypatch):
    from types import SimpleNamespace as NS

    import custos
    monkeypatch.setattr(custos, "ARQ", tmp_path / "g.json")
    resp = NS(usage=NS(input_tokens=50_000, output_tokens=2_000, cache_creation_input_tokens=0,
                       cache_read_input_tokens=0, server_tool_use=NS(web_search_requests=3)))
    v = custos.custo_da_resposta(resp, "claude-haiku-5-5")
    assert abs(v - (50_000 * 0.10 / 1e6 + 2_000 * 0.50 / 1e6 + 0.03)) < 1e-9
    assert custos.custo_da_resposta(resp, "claude-opus-5-5") > 0.2
    monkeypatch.setattr(custos, "LIMITE_MENSAL", 0.05)
    custos.registrar(resp, "claude-haiku-5-5", "teste")
    custos.verificar_limite()
    custos.registrar(resp, "claude-haiku-5-5", "teste")
    import pytest
    with pytest.raises(custos.ErroIA):
        custos.verificar_limite()
    assert "sem créditos" in str(custos.traduzir_erro(RuntimeError("Your credit balance is too low")))


def test_edital_le_texto_e_registra_gasto(tmp_path, monkeypatch):
    from types import SimpleNamespace as NS

    import custos
    import edital
    monkeypatch.setattr(custos, "ARQ", tmp_path / "g.json")
    monkeypatch.setattr(custos, "LIMITE_MENSAL", 2.0)
    monkeypatch.setattr(edital, "paginas_do_pdf", lambda pdf: ["Edital de pregão. " * 500] * 12)
    pedido = {}

    class Msgs:
        def parse(self, **kw):
            pedido.update(kw)
            saida = edital.LeituraEdital(resumo="Uniformes", data_sessao="", plataforma="", prazo_entrega="15 dias",
                                         local_entrega="", forma_pagamento="", validade_proposta="",
                                         exclusivo_me_epp="", garantia="", habilitacao=[], itens=[], riscos=["x"],
                                         pontos_atencao=[], qualificacao_tecnica=[], qualificacao_economica=[],
                                         exige_amostra=False, criterio_julgamento="", multas="",
                                         restricoes_participacao="", impeditivos=[])
            return NS(stop_reason="end_turn", parsed_output=saida,
                      usage=NS(input_tokens=3000, output_tokens=500, server_tool_use=None))

    monkeypatch.setattr(custos, "cliente", lambda k: NS(beta=NS(messages=Msgs())))
    r = edital.ler_edital(b"%PDF fake", api_key="k", modelo="claude-haiku-5-5")
    assert r["prazo_entrega"] == "15 dias"
    assert pedido["messages"][0]["content"][0]["type"] == "text"     # mandou texto, não o PDF
    assert "fallbacks" not in pedido
    assert 0 < custos.gasto_mes() < 0.01
    assert custos.gasto_por_tarefa()["edital"] > 0
    assert "[página" in pedido["messages"][0]["content"][0]["text"] and r["_paginas"].endswith("de 12")


def test_triagem():
    import triagem
    agora = datetime(2026, 12, 8)
    base = {"modalidade_id": 6, "distancia_km": 40, "valor_estimado": 50_000, "objeto": "Aquisição de material de limpeza",
            "encerramento": "2026-12-15T09:00:00", "link_origem": "https://www.bll.org.br/x", "sistema": ""}
    n1, m1 = triagem.pontuar(base, ["limpeza"], agora)
    n2, _ = triagem.pontuar(dict(base, objeto="Contratação de empresa para prestação de serviço de limpeza"), [], agora)
    n3, m3 = triagem.pontuar(dict(base, modalidade_id=8), ["limpeza"], agora)
    n4, m4 = triagem.pontuar(dict(base, encerramento="2026-12-08T10:00:00"), [], agora)
    assert n3 >= n1 > n2 and n4 < n1
    assert "combina com seus produtos" in m1[0] and any("dispensa" in m for m in m3)
    assert any("menos de 1 dia" in m for m in m4)
    assert triagem.plataforma(base) == "BLL"
    assert triagem.plataforma({"link_origem": "", "sistema": "Licitanet Licitações Eletrônicas LTDA"}) == "Licitanet"
    assert triagem.dias_para_encerrar(base, agora) == 7.4


def test_varredura_em_segundo_plano(tmp_path, monkeypatch):
    import time

    import db
    import varredura
    monkeypatch.setattr(db, "ARQ", tmp_path / "app.db")
    perto = dict(REG, unidadeOrgao={"codigoIbge": "2933307", "municipioNome": "Vitória da Conquista", "ufSigla": "BA"})
    original = pncp.PNCP

    class Fake(original):
        def __init__(self, *a, **k):
            super().__init__(pausa=0, session=_Sess(paginas_uf=1))

        def varrer_regiao(self, uf, cods, dias=60, progresso=None):
            if progresso:
                progresso(1, 1)
            return [perto] if uf == "BA" else []

    monkeypatch.setattr(pncp, "PNCP", Fake)
    cfg = {"cidade_centro": "2916401", "raio_km": 150, "dias": 30}
    assert varredura.iniciar(cfg, pncp.carregar_municipios())
    assert not varredura.iniciar(cfg, pncp.carregar_municipios())  # já rodando
    for _ in range(100):
        if not varredura.ESTADO["rodando"]:
            break
        time.sleep(0.05)
    assert varredura.ESTADO["achadas"] == 1 and not varredura.ESTADO["erro"]
    c = db.conectar(tmp_path / "app.db")
    assert len(db.licitacoes(c)) == 1 and db.get_config(c, "ultima_atualizacao")


# ---------- plataforma inteligente ----------
from datetime import datetime as _dt, timedelta as _td

import decisao
from viabilidade import ItemCalc as _IC, Parametros as _P, calcular as _calc, cenarios as _cen


def _lic(dias=10):
    return {"id": "x", "encerramento": (_dt(2026, 12, 1) + _td(days=dias)).isoformat()}


def _leitura(**kw):
    base = {"riscos": [], "impeditivos": [], "habilitacao": ["a", "b"], "qualificacao_tecnica": [],
            "qualificacao_economica": [], "exige_amostra": False, "itens": [], "exclusivo_me_epp": ""}
    base.update(kw)
    return base


def test_participar_quando_tudo_bom():
    res = _calc([_IC(1, "cadeira", 100, 100.0, custo_unit=50.0)], _P())
    av = decisao.avaliar(res, _lic(), _leitura(), agora=_dt(2026, 12, 1))
    assert av.recomendacao == decisao.PARTICIPAR and av.score >= 70
    assert sum(c.peso for c in av.criterios) == 100


def test_sem_edital_nunca_participar_e_sem_orcamento_nao_inventa_lucro():
    res = _calc([_IC(1, "cadeira", 100, 100.0, custo_unit=50.0)], _P())
    av = decisao.avaliar(res, _lic(), None, agora=_dt(2026, 12, 1))
    assert av.recomendacao == decisao.ANALISAR
    res2 = _calc([_IC(1, "cadeira", 100, 100.0)], _P())
    av2 = decisao.avaliar(res2, _lic(), None, agora=_dt(2026, 12, 1))
    luc = [c for c in av2.criterios if c.nome == "Lucratividade"][0]
    assert luc.pontos == 0 and luc.estimado and av2.recomendacao == decisao.ANALISAR


def test_descartar_por_impedimento_e_por_margem():
    res = _calc([_IC(1, "cadeira", 100, 100.0, custo_unit=50.0)], _P())
    av = decisao.avaliar(res, _lic(), _leitura(impeditivos=["capital social de R$ 1 milhão"]), agora=_dt(2026, 12, 1))
    assert av.recomendacao == decisao.DESCARTAR
    av = decisao.avaliar(res, _lic(), _leitura(), me_epp=False, exclusiva_me_epp=True, agora=_dt(2026, 12, 1))
    assert av.recomendacao == decisao.DESCARTAR
    ruim = _calc([_IC(1, "cadeira", 100, 100.0, custo_unit=95.0)], _P())
    assert decisao.avaliar(ruim, _lic(), _leitura(), agora=_dt(2026, 12, 1)).recomendacao == decisao.DESCARTAR
    assert decisao.avaliar(res, _lic(-1), _leitura(), agora=_dt(2026, 12, 1)).recomendacao == decisao.DESCARTAR


def test_cenarios_ordenados_e_capital():
    c = _cen([_IC(1, "cadeira", 100, 100.0, custo_unit=50.0, frete_total=100)], _P())
    assert c["Conservador"].lucro < c["Realista"].lucro < c["Otimista"].lucro
    assert c["Realista"].capital >= 5000 + 100


def test_condensar_edital_grande_mantem_paginas_importantes():
    import edital
    pgs = ["capa"] * 3 + ["texto irrelevante " * 400] * 50 + ["habilitação atestado multa prazo de entrega " * 20]
    texto, usadas = edital.condensar(pgs, alvo=20_000)
    assert "habilitação atestado" in texto and usadas < len(pgs) and len(texto) <= 21_000
    pequeno, n = edital.condensar(["a", "b"])
    assert n == 2


def test_deduplicar_republicacao():
    import triagem
    a = {"id": "1", "cnpj": "1", "ano": 2026, "sequencial": 5, "objeto": "Aquisição de papel", "valor_estimado": 1000}
    b = dict(a, id="2", sequencial=9)
    c_ = dict(a, id="3", objeto="Outra coisa")
    out, n = triagem.deduplicar([a, b, c_])
    assert n == 1 and {x["id"] for x in out} == {"2", "3"}
