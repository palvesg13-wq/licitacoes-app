"""Busca de fornecedores e texto do pedido de orçamento (sem citar licitação)."""
from __future__ import annotations

import json
import re
import urllib.parse

import anthropic

MODELO = "claude-haiku-5-5"


def _fmt_qtd(q: float) -> str:
    return f"{q:,.0f}".replace(",", ".") if float(q).is_integer() else f"{q:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def texto_pedido_orcamento(itens: list[dict], *, empresa: str, contato: str, cidade_entrega: str,
                           prazo_resposta_dias: int = 3) -> tuple[str, str]:
    """Assunto e corpo de um pedido de orçamento comercial comum.

    itens: [{"descricao", "quantidade", "unidade"}]. Não menciona licitação, órgão nem edital.
    """
    linhas = [f"{n}. {i['descricao']} | Qtd: {_fmt_qtd(i['quantidade'])} {i.get('unidade') or 'un'}"
              for n, i in enumerate(itens, 1)]
    assunto = f"Pedido de orçamento - {empresa}"
    corpo = (
        "Olá, tudo bem?\n\n"
        f"Sou da {empresa} e estou cotando os itens abaixo para compra:\n\n"
        + "\n".join(linhas)
        + "\n\nPor favor, informe para cada item:\n"
        "- preço unitário e total;\n"
        f"- frete até {cidade_entrega} (CIF ou FOB);\n"
        "- prazo de entrega;\n"
        "- condição de pagamento;\n"
        "- validade da proposta (de preferência 60 dias);\n"
        "- marca/modelo ofertado.\n\n"
        "A nota fiscal será emitida para CNPJ. "
        f"Se possível, envie o orçamento em até {prazo_resposta_dias} dias úteis.\n\n"
        f"Obrigado,\n{contato}\n{empresa}"
    )
    return assunto, corpo


def link_email(destino: str, assunto: str, corpo: str) -> str:
    q = urllib.parse.urlencode({"subject": assunto, "body": corpo}, quote_via=urllib.parse.quote)
    return f"mailto:{destino}?{q}"


def link_whatsapp(telefone: str, corpo: str) -> str:
    num = re.sub(r"\D", "", telefone or "")
    if num and not num.startswith("55"):
        num = "55" + num
    return f"https://wa.me/{num}?text={urllib.parse.quote(corpo)}"


def links_busca(descricao: str, regiao: str = "Bahia") -> dict[str, str]:
    termo = termo_curto(descricao)
    q = urllib.parse.quote_plus
    return {
        "Google (distribuidores)": f"https://www.google.com/search?q={q(f'{termo} distribuidor atacado {regiao}')}",
        "Google Maps": f"https://www.google.com/maps/search/{q(f'distribuidor {termo[:40]} {regiao}')}",
        "Google (fabricantes)": f"https://www.google.com/search?q={q(f'{termo} fabricante venda para empresas CNPJ')}",
    }


PROMPT_FORNECEDORES = """Você ajuda uma pequena empresa revendedora da região de {cidade} a encontrar fornecedores (fabricantes, distribuidores ou atacadistas) no Brasil para os itens abaixo.

Itens:
{itens}

Pesquise na web e traga até {n} fornecedores reais, que vendam para empresas (CNPJ), de preferência na Bahia, Minas Gerais, Espírito Santo ou São Paulo, ou que entreguem na Bahia. Prefira quem tem contato público (e-mail, telefone ou WhatsApp). Não invente contatos: se não achar, deixe o campo vazio.

Responda só com um bloco ```json contendo uma lista de objetos com as chaves:
"nome", "cidade_uf", "site", "email", "telefone", "itens_atendidos" (lista com os números dos itens), "observacao".
"""


def buscar_fornecedores_ia(itens: list[dict], *, cidade: str, api_key: str | None = None,
                           n: int = 8, max_buscas: int = 4, modelo: str = MODELO) -> list[dict]:
    """Usa Claude com busca na web. Precisa de chave da API da Anthropic."""
    lista = "\n".join(f"{k}. {i['descricao']} ({_fmt_qtd(i['quantidade'])} {i.get('unidade') or 'un'})"
                      for k, i in enumerate(itens, 1))
    tools = [{"type": "web_search_20260318", "name": "web_search", "max_uses": max_buscas}]
    texto = _chamar_claude(PROMPT_FORNECEDORES.format(cidade=cidade, itens=lista, n=n), api_key=api_key,
                           modelo=modelo, tools=tools, tarefa="fornecedores")
    return extrair_json(texto)


def extrair_json(texto: str, chave: str = "nome") -> list[dict]:
    m = re.search(r"```json\s*(.*?)```", texto, re.S)
    bruto = m.group(1) if m else texto[texto.find("["): texto.rfind("]") + 1]
    try:
        dados = json.loads(bruto)
    except (json.JSONDecodeError, ValueError):
        return []
    return [d for d in dados if isinstance(d, dict) and d.get(chave)]


def link_email_varios(emails: list[str], assunto: str, corpo: str) -> str:
    """Um e-mail para todos os fornecedores, em cópia oculta (um não vê o outro)."""
    q = urllib.parse.urlencode({"bcc": ",".join(emails), "subject": assunto, "body": corpo},
                               quote_via=urllib.parse.quote, safe="@,")
    return f"mailto:?{q}"


COLUNAS_PLANILHA = ["Item", "Descrição", "Quantidade", "Unidade", "Preço unitário (R$)", "Marca/modelo", "Prazo de entrega"]


def planilha_cotacao(itens: list[dict], empresa: str) -> bytes:
    """Planilha Excel para o fornecedor preencher os preços de todos os itens. Não cita licitação."""
    import io

    import pandas as pd
    df = pd.DataFrame([{
        "Item": n, "Descrição": i["descricao"], "Quantidade": i["quantidade"], "Unidade": i.get("unidade") or "un",
        "Preço unitário (R$)": None, "Marca/modelo": "", "Prazo de entrega": "",
    } for n, i in enumerate(itens, 1)], columns=COLUNAS_PLANILHA)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        df.to_excel(xw, index=False, sheet_name="Cotação", startrow=2)
        ws = xw.sheets["Cotação"]
        ws["A1"] = f"Pedido de orçamento - {empresa}. Preencha o preço unitário de cada item e informe o frete no e-mail."
        for col, larg in zip("ABCDEFG", (6, 70, 12, 10, 18, 22, 18)):
            ws.column_dimensions[col].width = larg
    return buf.getvalue()


def ler_planilha_cotacao(arquivo) -> dict[int, dict]:
    """Lê a planilha devolvida pelo fornecedor: posição do item -> {preco, obs}."""
    import pandas as pd
    df = pd.read_excel(arquivo, header=None)
    linha_cab = next(i for i, row in df.iterrows() if str(row.iloc[0]).strip() == "Item")
    df.columns = [str(c).strip() for c in df.iloc[linha_cab]]
    df = df.iloc[linha_cab + 1:]
    out = {}
    for _, r in df.iterrows():
        preco = _num(r.get("Preço unitário (R$)"))
        try:
            pos = int(r["Item"])
        except (TypeError, ValueError):
            continue
        if preco and preco > 0:
            obs = " / ".join(str(r.get(c)) for c in ("Marca/modelo", "Prazo de entrega")
                             if r.get(c) is not None and str(r.get(c)) not in ("", "nan"))
            out[pos] = {"preco": preco, "obs": obs}
    return out


def _num(v) -> float | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return None if v != v else float(v)  # NaN
    s = re.sub(r"[^\d,.\-]", "", str(v))
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def ratear_frete(frete_total: float, itens: list[tuple[int, float]]) -> dict[int, float]:
    """Divide o frete do pedido entre os itens proporcionalmente ao valor (numero, valor)."""
    soma = sum(v for _, v in itens)
    if not soma:
        return {n: frete_total / len(itens) for n, _ in itens} if itens else {}
    return {n: round(frete_total * v / soma, 2) for n, v in itens}


def buscar_fornecedores_lotes(itens: list[dict], *, cidade: str, api_key: str | None = None,
                              lote: int = 25, modelo: str = MODELO) -> list[dict]:
    """Busca para todos os itens, em lotes paralelos de até 25, sem repetir fornecedores."""
    from concurrent.futures import ThreadPoolExecutor
    lotes = [itens[k:k + lote] for k in range(0, len(itens), lote)]
    with ThreadPoolExecutor(min(2, len(lotes) or 1)) as ex:
        res = list(ex.map(lambda l: buscar_fornecedores_ia(l, cidade=cidade, api_key=api_key, modelo=modelo), lotes))
    vistos, out = set(), []
    for k, achados in enumerate(res):
        for f in achados:
            chave = re.sub(r"\W", "", (f.get("nome") or "").lower())
            if chave in vistos:
                continue
            vistos.add(chave)
            f["itens_atendidos"] = [n + k * lote for n in (f.get("itens_atendidos") or []) if isinstance(n, int)]
            out.append(f)
    return out


def termo_curto(descricao: str, palavras: int = 7) -> str:
    """Termo de busca para lojas: o nome do produto (antes dos detalhes) + medidas importantes."""
    import unicodedata
    base = re.split(r"\s[-–—]\s|[,;:(]|\. ", descricao, maxsplit=1)[0]
    base = re.sub(r"[^\w\s%/]", " ", base)
    ruido = {"aquisicao", "fornecimento", "de", "tipo", "item", "produto", "material", "com", "para", "em"}
    nome = []
    for w in base.split():
        n = "".join(ch for ch in unicodedata.normalize("NFKD", w.lower()) if not unicodedata.combining(ch))
        if n in ruido and not nome:
            continue
        nome.append(w)
    nome = nome[:palavras] or descricao.split()[:palavras]
    medidas = re.findall(r"\b\d+(?:[.,]\d+)?\s?(?:ml|l|lt|litros?|g|kg|gr|mm|cm|m|w|v|gb|tb|pol|polegadas)\b|\bA[345]\b",
                         descricao, flags=re.I)
    junto = "".join(nome).lower()
    extra = []
    for m in medidas:
        m = m.replace(" ", "")
        if m.lower() not in junto and m.lower() not in "".join(extra).lower():
            extra.append(m)
    extra = extra[:2]
    return " ".join(nome + extra)


def links_varejo(descricao: str) -> dict[str, str]:
    """Links de busca em lojas on-line, para preço de referência (sem chave de API)."""
    t = termo_curto(descricao)
    q = urllib.parse.quote_plus
    return {
        "Google Shopping": f"https://www.google.com/search?tbm=shop&q={q(t)}",
        "Amazon": f"https://www.amazon.com.br/s?k={q(t)}",
        "Mercado Livre": f"https://lista.mercadolivre.com.br/{urllib.parse.quote(t.lower().replace(' ', '-'))}",
        "Magalu": f"https://www.magazineluiza.com.br/busca/{urllib.parse.quote(t.lower())}/",
    }


MODELOS = {
    "claude-haiku-5-5": "Haiku 5.5 (recomendado: o mais barato)",
    "claude-sonnet-5-5": "Sonnet 5.5 (cerca de 20x o custo do Haiku)",
    "claude-opus-5-5": "Opus 5.5 (o mais caro: cerca de 40x o Haiku)",
}

PROMPT_PRECOS = """Você pesquisa preços de varejo on-line no Brasil para uma pequena empresa revendedora.

Para cada item abaixo, ache até {n} ofertas reais de um produto equivalente em lojas on-line brasileiras
(Amazon.com.br, Mercado Livre, Magalu, Americanas, Casas Bahia, KaBuM!, Leroy Merlin, atacadistas on-line e similares).

Itens:
{itens}

Regras:
- Faça no máximo uma busca na web por item. Use só preços que aparecem nos resultados da busca.
- "url" deve ser o link direto da página do produto, não de uma página de busca.
- "preco_unit" é o preço em reais por 1 unidade da unidade pedida no item. Se a oferta for um pacote ou caixa, divida e explique em "obs".
- Não invente preço nem link. Se não achar nada confiável para um item, não traga oferta para ele.

Responda só com um bloco ```json contendo uma lista de objetos com as chaves:
"item" (número do item na lista acima), "loja", "produto", "preco_unit" (número), "url", "obs".
"""


def _chamar_claude(prompt: str, *, api_key: str | None, modelo: str, tools: list[dict], tarefa: str = "IA") -> str:
    import custos
    custos.verificar_limite()
    client = custos.cliente(api_key)
    messages = [{"role": "user", "content": prompt}]
    extra = {}
    if modelo in ("claude-opus-5-5", "claude-sonnet-5-5"):
        extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
    resp = None
    try:
        for _ in range(2):  # retoma no máximo uma vez um turno pausado pela busca
            resp = client.beta.messages.create(
                model=modelo, max_tokens=8000, output_config={"effort": "low"},
                tools=tools, messages=messages, **extra,
            )
            custos.registrar(resp, modelo, tarefa)
            if resp.stop_reason != "pause_turn":
                break
            messages = messages + [{"role": "assistant", "content": resp.content}]
    except Exception as e:  # noqa: BLE001
        raise custos.traduzir_erro(e) from e
    if resp.stop_reason == "refusal":
        raise custos.ErroIA("A IA recusou a busca. Tente descrever os itens de outra forma.")
    texto = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
    if resp.stop_reason in ("max_tokens", "pause_turn") and "```json" not in texto:
        raise custos.ErroIA("A resposta da IA veio incompleta. Tente com menos itens marcados.")
    return texto


def buscar_precos_varejo(itens: list[dict], *, api_key: str | None = None, modelo: str = MODELO,
                         lote: int = 5, ofertas: int = 3) -> list[dict]:
    """Preços de varejo on-line por item, com link do produto. itens: [{"pos","descricao","unidade"}]."""
    from concurrent.futures import ThreadPoolExecutor
    # uma busca por item, sem abrir páginas inteiras (é o que mais gasta)
    tools = [{"type": "web_search_20260318", "name": "web_search", "max_uses": lote + 1}]

    def um_lote(grupo: list[dict]) -> list[dict]:
        lista = "\n".join(f"{k}. {i['descricao']} (unidade: {i.get('unidade') or 'un'})"
                          for k, i in enumerate(grupo, 1))
        texto = _chamar_claude(PROMPT_PRECOS.format(itens=lista, n=ofertas), api_key=api_key,
                               modelo=modelo, tools=tools, tarefa="preços")
        out = []
        for o in extrair_json(texto, chave="loja"):
            try:
                k = int(o.get("item"))
                preco = float(o.get("preco_unit"))
            except (TypeError, ValueError):
                continue
            url = str(o.get("url") or "")
            if not (1 <= k <= len(grupo)) or preco <= 0 or not url.startswith("http"):
                continue
            out.append({"pos": grupo[k - 1]["pos"], "loja": str(o.get("loja") or ""),
                        "produto": str(o.get("produto") or ""), "preco": round(preco, 2),
                        "url": url, "obs": str(o.get("obs") or "")})
        return out

    grupos = [itens[k:k + lote] for k in range(0, len(itens), lote)]
    with ThreadPoolExecutor(min(2, len(grupos) or 1)) as ex:
        return [o for r in ex.map(um_lote, grupos) for o in r]
