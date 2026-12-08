"""Atualização automática do app.

Ao abrir, compara os arquivos locais com o manifesto publicado (versao.json) e baixa
só o que mudou, conferindo o SHA-256 de cada arquivo. Se requirements.txt mudar,
instala as bibliotecas novas com o pip do Python embutido. Qualquer falha (sem
internet, servidor fora do ar) mantém a versão atual e o app abre normalmente.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CONFIG = AQUI / "atualizacao.json"
MANIFESTO_LOCAL = AQUI / "versao.json"
# arquivos que o atualizador pode criar ou trocar (nunca dados do usuário nem executáveis)
EXTENSOES = {".py", ".pyw", ".md", ".txt", ".toml", ".csv", ".ico"}
PASTAS = {"", "dados", ".streamlit"}
PROIBIDOS = {"atualizacao.json", "versao.json"}


def permitido(nome: str) -> bool:
    p = Path(nome)
    return (not p.is_absolute() and ".." not in p.parts and p.suffix.lower() in EXTENSOES
            and ("" if p.parent.as_posix() == "." else p.parent.as_posix()) in PASTAS and p.name not in PROIBIDOS
            and not p.name.startswith("test"))


def _arquivos_locais(pasta: Path) -> list[str]:
    out = []
    for f in pasta.rglob("*"):
        if f.is_file():
            rel = f.relative_to(pasta).as_posix()
            if permitido(rel):
                out.append(rel)
    return sorted(out)


NO_WINDOW = 0x08000000


def sha256(caminho: Path) -> str:
    return hashlib.sha256(caminho.read_bytes()).hexdigest() if caminho.exists() else ""


def gerar_manifesto(pasta: Path = AQUI, versao: int | None = None) -> dict:
    atual = json.loads((pasta / "versao.json").read_text("utf-8")) if (pasta / "versao.json").exists() else {}
    arquivos = {a: sha256(pasta / a) for a in _arquivos_locais(pasta)}
    v = versao if versao is not None else int(atual.get("versao", 0)) + (arquivos != atual.get("arquivos"))
    return {"versao": v, "arquivos": arquivos}


def _baixar(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "licitacoes-app", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def atualizar(pasta: Path = AQUI, base_url: str | None = None, instalar_pip: bool = True,
              _segunda: bool = False) -> list[str]:
    """Devolve a lista de arquivos atualizados (vazia se já estava em dia ou se falhou)."""
    if base_url is None:
        if not (pasta / "atualizacao.json").exists():
            return []
        base_url = json.loads((pasta / "atualizacao.json").read_text("utf-8")).get("url", "")
    if not base_url:
        return []
    base_url = base_url.rstrip("/") + "/"
    try:
        remoto = json.loads(_baixar(base_url + "versao.json", timeout=8))
    except Exception:  # noqa: BLE001  sem internet: segue com a versão atual
        return []
    local = json.loads((pasta / "versao.json").read_text("utf-8")) if (pasta / "versao.json").exists() else {}
    if int(remoto.get("versao", 0)) <= int(local.get("versao", 0)):
        return []

    novos: dict[str, bytes] = {}
    for nome, hash_ in (remoto.get("arquivos") or {}).items():
        if not permitido(nome) or sha256(pasta / nome) == hash_:
            continue
        try:
            dados = _baixar(base_url + nome)
        except Exception:  # noqa: BLE001
            return []  # atualização incompleta: não troca nada
        if hashlib.sha256(dados).hexdigest() != hash_:
            return []
        novos[nome] = dados

    for nome, dados in novos.items():  # só grava depois de baixar e conferir tudo
        destino = pasta / nome
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_name(destino.name + ".novo")
        tmp.write_bytes(dados)
        tmp.replace(destino)
    (pasta / "versao.json").write_text(json.dumps(remoto, indent=1), "utf-8")

    if instalar_pip and "requirements.txt" in novos:
        py = Path(sys.executable)
        py = py.with_name("python.exe") if py.with_name("python.exe").exists() else py
        subprocess.run([str(py), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r",
                        str(pasta / "requirements.txt")], cwd=pasta,
                       creationflags=NO_WINDOW if sys.platform == "win32" else 0, check=False)
    if "atualizador.py" in novos and not _segunda and pasta == AQUI:
        # o próprio atualizador mudou: roda a versão nova uma vez para pegar regras novas
        import importlib
        import atualizador as novo
        importlib.reload(novo)
        return sorted(set(novos) | set(novo.atualizar(pasta, base_url, instalar_pip, _segunda=True)))
    return sorted(novos)


def versao_local(pasta: Path = AQUI) -> int:
    try:
        return int(json.loads((pasta / "versao.json").read_text("utf-8")).get("versao", 0))
    except Exception:  # noqa: BLE001
        return 0


if __name__ == "__main__":
    # uso no desenvolvimento: python atualizador.py gerar  -> grava versao.json
    if sys.argv[1:] == ["gerar"]:
        m = gerar_manifesto()
        MANIFESTO_LOCAL.write_text(json.dumps(m, indent=1), "utf-8")
        print("versão", m["versao"])
