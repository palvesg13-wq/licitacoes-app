"""Controle de gasto com a API da Anthropic: registra cada chamada e bloqueia acima do limite do mês."""
from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path

import anthropic

ARQ = Path(__file__).parent / "dados" / "gastos.json"
# US$ por milhão de tokens (entrada, saída). Haiku custa mais acima de 100 mil tokens de entrada.
PRECOS = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}
PRECO_BUSCA = 0.01  # US$ por busca na web
LIMITE_MENSAL = 2.00  # o app troca pelo valor das Configurações
_trava = threading.Lock()


class ErroIA(Exception):
    """Erro com mensagem pronta para mostrar ao usuário."""


def _ler() -> dict:
    try:
        return json.loads(ARQ.read_text("utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _mes() -> str:
    return datetime.now().strftime("%Y-%m")


def custo_da_resposta(resp, modelo: str) -> float:
    u = resp.usage
    entrada = (u.input_tokens or 0) + (getattr(u, "cache_creation_input_tokens", 0) or 0) * 1.25 \
        + (getattr(u, "cache_read_input_tokens", 0) or 0) * 0.1
    pin, pout = PRECOS.get(modelo, PRECOS["claude-opus-5-5"])
    if modelo == "claude-haiku-5-5" and (u.input_tokens or 0) > 100_000:
        pin, pout = 0.50, 2.50
    buscas = getattr(getattr(u, "server_tool_use", None), "web_search_requests", 0) or 0
    return entrada * pin / 1e6 + (u.output_tokens or 0) * pout / 1e6 + buscas * PRECO_BUSCA


def registrar(resp, modelo: str, tarefa: str) -> float:
    valor = custo_da_resposta(resp, modelo)
    with _trava:
        d = _ler()
        m = d.setdefault(_mes(), {"total": 0.0, "chamadas": []})
        m["total"] = round(m["total"] + valor, 4)
        pt = m.setdefault("por_tarefa", {})
        pt[tarefa] = round(pt.get(tarefa, 0.0) + valor, 4)
        m["chamadas"] = (m["chamadas"] + [[datetime.now().isoformat(timespec="seconds"), tarefa, modelo,
                                          round(valor, 4)]])[-200:]
        ARQ.parent.mkdir(parents=True, exist_ok=True)
        ARQ.write_text(json.dumps(d, indent=1), "utf-8")
    return valor


def gasto_mes() -> float:
    return float(_ler().get(_mes(), {}).get("total", 0.0))


def gasto_por_tarefa() -> dict:
    m = _ler().get(_mes(), {})
    if "por_tarefa" in m:
        return m["por_tarefa"]
    out: dict = {}
    for _q, t, _m, v in m.get("chamadas", []):
        out[t] = out.get(t, 0.0) + v
    return out


def chamadas_mes() -> list:
    return _ler().get(_mes(), {}).get("chamadas", [])


def verificar_limite():
    if LIMITE_MENSAL and gasto_mes() >= LIMITE_MENSAL:
        raise ErroIA(f"Limite de gasto do mês atingido (US$ {gasto_mes():.2f} de US$ {LIMITE_MENSAL:.2f}). "
                     "Aumente o limite em Configurações se quiser continuar.")


def traduzir_erro(e: Exception) -> ErroIA:
    msg = str(e).lower()
    if isinstance(e, ErroIA):
        return e
    if isinstance(e, anthropic.AuthenticationError):
        return ErroIA("A chave da API foi recusada. Crie uma nova em console.anthropic.com/settings/keys "
                      "(começa com sk-ant-api03-) e cole em Configurações.")
    if isinstance(e, anthropic.PermissionDeniedError):
        return ErroIA("A chave não tem permissão para este recurso. Crie uma chave nova no console.")
    if "credit balance" in msg or "billing" in msg:
        return ErroIA("A conta da Anthropic está sem créditos. Coloque créditos em console.anthropic.com "
                      "(Billing) e tente de novo.")
    if isinstance(e, anthropic.RateLimitError):
        return ErroIA("Muitas chamadas em pouco tempo. Espere 1 minuto e tente de novo.")
    if isinstance(e, anthropic.APIConnectionError):
        return ErroIA("Sem conexão com a Anthropic. Confira a internet.")
    if isinstance(e, anthropic.BadRequestError):
        return ErroIA(f"A Anthropic recusou o pedido: {str(e)[:200]}")
    return ErroIA(f"Falha na IA: {str(e)[:200]}")


def cliente(api_key: str | None) -> anthropic.Anthropic:
    # uma nova tentativa só em falha de rede/sobrecarga; nunca repete pedido que foi cobrado
    kw = {"max_retries": 1, "timeout": 300}
    return anthropic.Anthropic(api_key=api_key, **kw) if api_key else anthropic.Anthropic(**kw)
