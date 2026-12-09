"""Armazenamento local (SQLite) de licitações, fornecedores e orçamentos."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

ARQ = Path(__file__).parent / "dados" / "app.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS licitacoes (id TEXT PRIMARY KEY, dados TEXT, atualizado TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS itens (lic_id TEXT, numero INTEGER, dados TEXT, PRIMARY KEY (lic_id, numero));
CREATE TABLE IF NOT EXISTS fornecedores (id INTEGER PRIMARY KEY AUTOINCREMENT, lic_id TEXT, dados TEXT);
CREATE TABLE IF NOT EXISTS orcamentos (lic_id TEXT, numero INTEGER, fornecedor TEXT, custo_unit REAL,
    frete_total REAL, obs TEXT, PRIMARY KEY (lic_id, numero, fornecedor));
CREATE TABLE IF NOT EXISTS precos (lic_id TEXT, numero INTEGER, loja TEXT, produto TEXT, preco REAL,
    url TEXT, obs TEXT, data TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS config (chave TEXT PRIMARY KEY, valor TEXT);
"""


def conectar(arq: Path | str | None = None) -> sqlite3.Connection:
    arq = arq or ARQ
    Path(arq).parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(arq, check_same_thread=False, timeout=30)
    c.executescript(SCHEMA)
    return c


def salvar_licitacoes(c, regs: list[dict]):
    c.executemany("INSERT OR REPLACE INTO licitacoes (id, dados) VALUES (?, ?)",
                  [(r["id"], json.dumps(r, ensure_ascii=False)) for r in regs])
    c.commit()


def licitacoes(c) -> list[dict]:
    return [json.loads(d) for (d,) in c.execute("SELECT dados FROM licitacoes")]


def salvar_itens(c, lic_id: str, itens: list[dict]):
    c.executemany("INSERT OR REPLACE INTO itens VALUES (?, ?, ?)",
                  [(lic_id, i["numeroItem"], json.dumps(i, ensure_ascii=False)) for i in itens])
    c.commit()


def itens(c, lic_id: str) -> list[dict]:
    return [json.loads(d) for (d,) in c.execute("SELECT dados FROM itens WHERE lic_id=? ORDER BY numero", (lic_id,))]


def salvar_fornecedores(c, lic_id: str, forn: list[dict]):
    c.executemany("INSERT INTO fornecedores (lic_id, dados) VALUES (?, ?)",
                  [(lic_id, json.dumps(f, ensure_ascii=False)) for f in forn])
    c.commit()


def fornecedores(c, lic_id: str) -> list[dict]:
    return [dict(json.loads(d), _id=i) for i, d in
            c.execute("SELECT id, dados FROM fornecedores WHERE lic_id=?", (lic_id,))]


def apagar_fornecedor(c, fid: int):
    c.execute("DELETE FROM fornecedores WHERE id=?", (fid,))
    c.commit()


def salvar_orcamento(c, lic_id, numero, fornecedor, custo_unit, frete_total, obs=""):
    c.execute("INSERT OR REPLACE INTO orcamentos VALUES (?, ?, ?, ?, ?, ?)",
              (lic_id, numero, fornecedor, custo_unit, frete_total, obs))
    c.commit()


def orcamentos(c, lic_id: str) -> list[dict]:
    cols = ["lic_id", "numero", "fornecedor", "custo_unit", "frete_total", "obs"]
    return [dict(zip(cols, r)) for r in c.execute("SELECT * FROM orcamentos WHERE lic_id=?", (lic_id,))]


def apagar_orcamento(c, lic_id, numero, fornecedor):
    c.execute("DELETE FROM orcamentos WHERE lic_id=? AND numero=? AND fornecedor=?", (lic_id, numero, fornecedor))
    c.commit()


def melhor_orcamento_por_item(c, lic_id: str) -> dict[int, dict]:
    melhor: dict[int, dict] = {}
    for o in orcamentos(c, lic_id):
        total = (o["custo_unit"] or 0)
        if o["numero"] not in melhor or total < melhor[o["numero"]]["custo_unit"]:
            melhor[o["numero"]] = o
    return melhor


def get_config(c, chave: str, padrao=None):
    r = c.execute("SELECT valor FROM config WHERE chave=?", (chave,)).fetchone()
    return json.loads(r[0]) if r else padrao


def set_config(c, chave: str, valor):
    c.execute("INSERT OR REPLACE INTO config VALUES (?, ?)", (chave, json.dumps(valor, ensure_ascii=False)))
    c.commit()


def salvar_precos(c, lic_id: str, precos: list[dict], numeros: list[int]):
    """Substitui os preços de varejo dos itens pesquisados."""
    c.executemany("DELETE FROM precos WHERE lic_id=? AND numero=?", [(lic_id, n) for n in numeros])
    c.executemany("INSERT INTO precos (lic_id, numero, loja, produto, preco, url, obs) VALUES (?,?,?,?,?,?,?)",
                  [(lic_id, p["numero"], p["loja"], p["produto"], p["preco"], p["url"], p["obs"]) for p in precos])
    c.commit()


def precos(c, lic_id: str) -> list[dict]:
    cols = ["numero", "loja", "produto", "preco", "url", "obs", "data"]
    return [dict(zip(cols, r)) for r in c.execute(
        "SELECT numero, loja, produto, preco, url, obs, data FROM precos WHERE lic_id=? ORDER BY numero, preco",
        (lic_id,))]


def precos_conhecidos(c) -> list[dict]:
    """Todos os preços já registrados (orçamentos e ofertas de lojas), com a descrição do item."""
    desc = {(lic, n): json.loads(d).get("descricao", "") for lic, n, d in c.execute("SELECT lic_id, numero, dados FROM itens")}
    out = []
    for lic, n, forn, custo, obs in c.execute("SELECT lic_id, numero, fornecedor, custo_unit, obs FROM orcamentos"):
        if custo:
            out.append({"lic_id": lic, "descricao": desc.get((lic, n), ""), "fonte": forn, "preco": custo,
                        "url": obs if str(obs or "").startswith("http") else ""})
    for lic, n, loja, preco, url in c.execute("SELECT lic_id, numero, loja, preco, url FROM precos"):
        out.append({"lic_id": lic, "descricao": desc.get((lic, n), ""), "fonte": loja, "preco": preco, "url": url})
    return [o for o in out if o["descricao"]]
