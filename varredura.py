"""Atualização das licitações em segundo plano, para o app não travar enquanto o PNCP responde."""
from __future__ import annotations

import threading
from datetime import datetime

import db
import pncp

ESTADO = {"rodando": False, "progresso": 0.0, "texto": "", "erro": "", "fim": None, "achadas": 0}
_trava = threading.Lock()


def iniciar(cfg: dict, mun: dict) -> bool:
    """Começa a varredura em segundo plano. Devolve False se já estava rodando."""
    with _trava:
        if ESTADO["rodando"]:
            return False
        ESTADO.update(rodando=True, progresso=0.0, texto="Começando...", erro="", fim=None, achadas=0)
    threading.Thread(target=_rodar, args=(dict(cfg), mun), daemon=True).start()
    return True


def _rodar(cfg: dict, mun: dict):
    con = db.conectar()
    try:
        centro = mun.get(cfg["cidade_centro"]) or mun["2916401"]
        no_raio = pncp.municipios_no_raio(mun, centro, cfg["raio_km"])
        ufs = pncp.ufs_no_raio(mun, no_raio)
        cli = pncp.PNCP()
        total = []
        for k, uf in enumerate(ufs):
            def prog(p, t, uf=uf, k=k):
                ESTADO.update(progresso=min((k + p / max(t, 1)) / len(ufs), 1.0), texto=f"{uf}: {p} de {t} consultas")
            cods = [c for c in no_raio if mun[c].uf_codigo == pncp.UF_CODIGO[uf]]
            try:
                brutos = cli.varrer_regiao(uf, cods, dias=cfg["dias"], progresso=prog)
            except Exception as e:  # noqa: BLE001
                ESTADO["erro"] += f"Falha ao consultar {uf}: {e}. "
                continue
            achadas = [r for r in (pncp.resumir(c, no_raio) for c in brutos) if r]
            db.salvar_licitacoes(con, achadas)  # salva por UF: a lista já aparece parcial
            total += achadas
            ESTADO["achadas"] = len(total)
        db.set_config(con, "ultima_atualizacao", datetime.now().isoformat(timespec="minutes"))
        ESTADO.update(progresso=1.0, texto=f"{len(total)} licitações abertas no raio.")
    except Exception as e:  # noqa: BLE001
        ESTADO["erro"] += str(e)
    finally:
        ESTADO.update(rodando=False, fim=datetime.now().isoformat(timespec="seconds"))
        con.close()
