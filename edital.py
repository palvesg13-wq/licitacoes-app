"""Leitura do edital com IA: baixa o PDF do PNCP e extrai exigências, prazos e riscos."""
from __future__ import annotations

import base64
import io
import zipfile

import anthropic
import requests
from pydantic import BaseModel, Field

LIMITE_BYTES = 22 * 1024 * 1024  # o pedido à API aceita até 32 MB, já contando o base64


class ItemEdital(BaseModel):
    numero: int = Field(description="Número do item no edital")
    especificacao: str = Field(description="Especificação técnica exigida, resumida")
    marca_ou_modelo_exigido: str = Field(description="Marca/modelo de referência ou exigido; vazio se não houver")
    exige_amostra: bool


class LeituraEdital(BaseModel):
    resumo: str = Field(description="O que está sendo comprado, em 2 ou 3 frases")
    data_sessao: str = Field(description="Data e hora da sessão de disputa; vazio se não constar")
    plataforma: str = Field(description="Portal onde ocorre a disputa (ex.: Compras.gov.br, BLL, Licitanet)")
    prazo_entrega: str
    local_entrega: str
    forma_pagamento: str = Field(description="Prazo e forma de pagamento")
    validade_proposta: str
    exclusivo_me_epp: str = Field(description="Se há participação exclusiva ou cota para ME/EPP, e em quais itens")
    garantia: str = Field(description="Garantia do produto ou garantia contratual exigida")
    habilitacao: list[str] = Field(description="Documentos de habilitação exigidos")
    itens: list[ItemEdital]
    riscos: list[str] = Field(description="Exigências que podem impedir ou encarecer a participação de um revendedor "
                                          "pequeno: amostras, atestados, prazos curtos, multas altas, garantia, "
                                          "certificações, marca exigida, entrega parcelada, etc. Frases curtas.")
    pontos_atencao: list[str] = Field(description="Outras informações importantes para quem vai disputar")


PROMPT = """Leia este edital de licitação pública brasileira e extraia as informações pedidas.
Quem vai usar é uma pequena empresa que revende produtos comprados de fornecedores e entrega na prefeitura.
Seja fiel ao documento: se uma informação não constar, deixe o campo vazio. Escreva em português."""


def baixar_pdf(url: str, timeout: int = 120) -> bytes:
    r = requests.get(url, timeout=timeout, headers={"User-Agent": "licitacoes-app/1.0"})
    r.raise_for_status()
    return extrair_pdf(r.content)


def extrair_pdf(dados: bytes) -> bytes:
    """Devolve o PDF; se vier um .zip, pega o maior PDF de dentro."""
    if dados[:4] == b"%PDF":
        return dados
    if dados[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(dados)) as z:
            pdfs = [n for n in z.namelist() if n.lower().endswith(".pdf")]
            if pdfs:
                maior = max(pdfs, key=lambda n: z.getinfo(n).file_size)
                return z.read(maior)
    raise ValueError("O edital não está em PDF (pode ser Word ou outro formato). Abra o arquivo e confira à mão.")


def escolher_edital(arquivos: list[dict]) -> dict | None:
    ativos = [a for a in arquivos if a.get("statusAtivo", True)]
    for a in ativos:
        if "edital" in (a.get("tipoDocumentoNome") or "").lower():
            return a
    return ativos[0] if ativos else None


def ler_edital(pdf: bytes, *, api_key: str | None = None, modelo: str = "claude-opus-5-5") -> dict:
    if len(pdf) > LIMITE_BYTES:
        raise ValueError(f"O PDF tem {len(pdf) / 1e6:.0f} MB; o limite é cerca de 22 MB.")
    client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    extra = {}
    if modelo in ("claude-opus-5-5", "claude-sonnet-5-5"):
        extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
    resp = client.beta.messages.parse(
        model=modelo,
        max_tokens=16000,
        output_config={"effort": "medium"},
        output_format=LeituraEdital,
        messages=[{"role": "user", "content": [
            {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                            "data": base64.standard_b64encode(pdf).decode()}},
            {"type": "text", "text": PROMPT},
        ]}],
        **extra,
    )
    if resp.stop_reason == "refusal" or resp.parsed_output is None:
        raise RuntimeError("A IA não conseguiu ler este edital.")
    return resp.parsed_output.model_dump()
