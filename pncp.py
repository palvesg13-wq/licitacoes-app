"""Cliente da API pública de consultas do PNCP e filtro por distância.

API sem autenticação: https://pncp.gov.br/api/consulta (consultas)
e https://pncp.gov.br/api/pncp (itens e arquivos de cada compra).
"""
from __future__ import annotations

import csv
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable, Iterable

import requests

BASE_CONSULTA = "https://pncp.gov.br/api/consulta/v1"
BASE_PNCP = "https://pncp.gov.br/api/pncp/v1"
PAGINA_MAX = 50
DADOS = Path(__file__).parent / "dados"

# Códigos de modalidade do PNCP
MODALIDADES = {
    1: "Leilão - Eletrônico",
    2: "Diálogo Competitivo",
    3: "Concurso",
    4: "Concorrência - Eletrônica",
    5: "Concorrência - Presencial",
    6: "Pregão - Eletrônico",
    7: "Pregão - Presencial",
    8: "Dispensa de Licitação",
    9: "Inexigibilidade",
    10: "Manifestação de Interesse",
    11: "Pré-qualificação",
    12: "Credenciamento",
    13: "Leilão - Presencial",
}
# Modalidades em que um revendedor costuma competir por preço
MODALIDADES_REVENDA = [6, 7, 8, 4, 5]

UF_CODIGO = {"BA": 29, "MG": 31, "ES": 32, "SE": 28, "PE": 26, "GO": 52, "TO": 17, "PI": 22}


@dataclass
class Municipio:
    codigo_ibge: str
    nome: str
    uf_codigo: int
    lat: float
    lon: float


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def carregar_municipios(caminho: Path | None = None) -> dict[str, Municipio]:
    caminho = caminho or DADOS / "municipios.csv"
    out: dict[str, Municipio] = {}
    with open(caminho, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            out[row["codigo_ibge"]] = Municipio(
                row["codigo_ibge"], row["nome"], int(row["codigo_uf"]),
                float(row["latitude"]), float(row["longitude"]),
            )
    return out


def municipios_no_raio(municipios: dict[str, Municipio], centro: Municipio, raio_km: float) -> dict[str, float]:
    """codigo_ibge -> distância em linha reta (km)."""
    return {
        cod: round(haversine_km(centro.lat, centro.lon, m.lat, m.lon), 1)
        for cod, m in municipios.items()
        if haversine_km(centro.lat, centro.lon, m.lat, m.lon) <= raio_km
    }


def ufs_no_raio(municipios: dict[str, Municipio], no_raio: Iterable[str]) -> list[str]:
    cod_para_uf = {v: k for k, v in UF_CODIGO.items()}
    ufs = {cod_para_uf.get(municipios[c].uf_codigo) for c in no_raio}
    return sorted(u for u in ufs if u)


class PNCP:
    """Cliente com pausa entre chamadas e novas tentativas (a API limita a taxa)."""

    def __init__(self, pausa: float = 0.5, tentativas: int = 5, timeout: int = 120, paralelo: int = 4,
                 session: requests.Session | None = None):
        self.pausa = pausa
        self.paralelo = paralelo
        self._trava = threading.Lock()
        self.tentativas = tentativas
        self.timeout = timeout
        self.s = session or requests.Session()
        self.s.headers.update({"Accept": "application/json", "User-Agent": "licitacoes-app/1.0"})
        self._ultima = 0.0

    def _get(self, url: str, params: dict | None = None):
        for i in range(self.tentativas):
            with self._trava:  # espaça o início das chamadas
                espera = self.pausa - (time.time() - self._ultima)
                if espera > 0:
                    time.sleep(espera)
                self._ultima = time.time()
            try:
                r = self.s.get(url, params=params, timeout=self.timeout)
            except requests.RequestException:
                time.sleep(2 * (i + 1))
                continue
            if r.status_code == 204:
                return None
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(5 * (i + 1))
                continue
            r.raise_for_status()
            return r.json() if r.content else None
        raise RuntimeError(f"PNCP não respondeu após {self.tentativas} tentativas: {url}")

    def _pagina(self, params: dict, pagina: int) -> dict | None:
        return self._get(f"{BASE_CONSULTA}/contratacoes/proposta", dict(params, pagina=pagina,
                                                                       tamanhoPagina=PAGINA_MAX))

    def _todas_paginas(self, params: dict, progresso=None, primeira: dict | None = None) -> list[dict]:
        """Busca a página 1 e depois as demais em paralelo (a API leva ~30 s por página)."""
        j = primeira if primeira is not None else self._pagina(params, 1)
        if not j or not j.get("data"):
            return []
        out = list(j["data"])
        total = j.get("totalPaginas") or 1
        feitas = 1
        if progresso:
            progresso(feitas, total)
        if total > 1:
            with ThreadPoolExecutor(self.paralelo) as ex:
                futs = [ex.submit(self._pagina, params, n) for n in range(2, total + 1)]
                for f in as_completed(futs):
                    r = f.result()
                    if r and r.get("data"):
                        out.extend(r["data"])
                    feitas += 1
                    if progresso:
                        progresso(feitas, total)
        return out

    def contratacoes_abertas(self, uf: str, dias: int = 60, modalidade: int | None = None,
                             progresso: Callable[[int, int], None] | None = None) -> list[dict]:
        """Contratações de uma UF com propostas abertas, encerrando até hoje+dias."""
        params = {"dataFinal": (date.today() + timedelta(days=dias)).strftime("%Y%m%d"), "uf": uf}
        if modalidade:
            params["codigoModalidadeContratacao"] = modalidade
        return self._todas_paginas(params, progresso)

    def varrer_regiao(self, uf: str, codigos_ibge: list[str], dias: int = 60,
                      progresso: Callable[[int, int], None] | None = None) -> list[dict]:
        """Escolhe o caminho com menos chamadas: páginas da UF inteira ou um pedido por município."""
        data_final = (date.today() + timedelta(days=dias)).strftime("%Y%m%d")
        base = {"dataFinal": data_final, "uf": uf}
        primeira = self._pagina(base, 1)
        paginas_uf = (primeira or {}).get("totalPaginas") or 0
        if paginas_uf <= len(codigos_ibge):
            return self._todas_paginas(base, progresso, primeira)
        out: list[dict] = []
        feitas = 0
        with ThreadPoolExecutor(self.paralelo) as ex:
            futs = [ex.submit(self._todas_paginas, {"dataFinal": data_final, "codigoMunicipioIbge": c})
                    for c in codigos_ibge]
            for f in as_completed(futs):
                out.extend(f.result())
                feitas += 1
                if progresso:
                    progresso(feitas, len(codigos_ibge))
        return out

    def itens(self, cnpj: str, ano: int, sequencial: int) -> list[dict]:
        out, pagina = [], 1
        while True:
            j = self._get(f"{BASE_PNCP}/orgaos/{cnpj}/compras/{ano}/{sequencial}/itens",
                          {"pagina": pagina, "tamanhoPagina": PAGINA_MAX})
            if not j:
                break
            out.extend(j)
            if len(j) < PAGINA_MAX:
                break
            pagina += 1
        return out

    def arquivos(self, cnpj: str, ano: int, sequencial: int) -> list[dict]:
        return self._get(f"{BASE_PNCP}/orgaos/{cnpj}/compras/{ano}/{sequencial}/arquivos") or []


def _dt(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s[:19])
    except ValueError:
        return None


def resumir(c: dict, distancias: dict[str, float]) -> dict | None:
    """Achata uma contratação. Devolve None se o município estiver fora do raio."""
    uo = c.get("unidadeOrgao") or {}
    cod = str(uo.get("codigoIbge") or "")
    if cod not in distancias:
        return None
    org = c.get("orgaoEntidade") or {}
    cnpj = org.get("cnpj", "")
    ano, seq = c.get("anoCompra"), c.get("sequencialCompra")
    return {
        "id": c.get("numeroControlePNCP"),
        "cnpj": cnpj,
        "ano": ano,
        "sequencial": seq,
        "orgao": org.get("razaoSocial", ""),
        "esfera": org.get("esferaId", ""),
        "municipio": uo.get("municipioNome", ""),
        "uf": uo.get("ufSigla", ""),
        "codigo_ibge": cod,
        "distancia_km": distancias[cod],
        "modalidade_id": c.get("modalidadeId"),
        "modalidade": c.get("modalidadeNome", ""),
        "objeto": (c.get("objetoCompra") or "").strip(),
        "valor_estimado": c.get("valorTotalEstimado") or 0.0,
        "abertura": c.get("dataAberturaProposta"),
        "encerramento": c.get("dataEncerramentoProposta"),
        "srp": bool(c.get("srp")),
        "link_origem": c.get("linkSistemaOrigem") or "",
        "sistema": c.get("usuarioNome") or "",
        "link_pncp": f"https://pncp.gov.br/app/editais/{cnpj}/{ano}/{seq}",
    }


def filtrar(registros: list[dict], *, so_municipal: bool = True, modalidades: list[int] | None = None,
            palavras: str = "", excluir: str = "", agora: datetime | None = None) -> list[dict]:
    agora = agora or datetime.now()
    inc = [normalizar(p) for p in palavras.split(",") if p.strip()]
    exc = [normalizar(p) for p in excluir.split(",") if p.strip()]
    out = []
    for r in registros:
        if so_municipal and r["esfera"] != "M":
            continue
        if modalidades and r["modalidade_id"] not in modalidades:
            continue
        enc = _dt(r["encerramento"])
        if enc and enc < agora:
            continue
        obj = normalizar(r["objeto"])
        if inc and not any(p in obj for p in inc):
            continue
        if exc and any(p in obj for p in exc):
            continue
        out.append(r)
    return sorted(out, key=lambda r: (r["encerramento"] or "9999", r["distancia_km"]))


def normalizar(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(ch for ch in s if not unicodedata.combining(ch)).strip()
