"""Abre o app numa janela própria no Windows.

Inicia o servidor local do Streamlit sem janela de console, abre o Edge (ou Chrome)
em modo aplicativo e encerra o servidor quando a janela é fechada.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
import traceback
import urllib.request
import webbrowser
from pathlib import Path

PORTA = 8517
URL = f"http://localhost:{PORTA}"
AQUI = Path(__file__).resolve().parent
LOG = AQUI / "dados" / "erro.log"
NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW


def no_ar() -> bool:
    try:
        with urllib.request.urlopen(f"{URL}/_stcore/health", timeout=2) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def pagina_ok() -> bool:
    try:
        with urllib.request.urlopen(URL, timeout=5) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


PID = AQUI / "dados" / "servidor.pid"


def dono_da_porta() -> int | None:
    """PID do processo que está ouvindo na porta do app (Windows)."""
    try:
        saida = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True,
                               creationflags=NO_WINDOW, timeout=15).stdout
    except Exception:  # noqa: BLE001
        return None
    for linha in saida.splitlines():
        partes = linha.split()
        if len(partes) >= 5 and partes[1].endswith(f":{PORTA}") and partes[3].upper() in ("LISTENING", "ESCUTANDO"):
            try:
                return int(partes[4])
            except ValueError:
                return None
    return None


def derrubar_servidor_velho():
    """Fecha um servidor que ficou de outra instalação ou quebrado, para abrir o nosso."""
    pid = dono_da_porta()
    if pid:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, creationflags=NO_WINDOW)
    for _ in range(20):
        if not no_ar():
            return
        time.sleep(0.5)


def servidor_e_nosso() -> bool:
    try:
        return int(PID.read_text().strip()) == dono_da_porta()
    except Exception:  # noqa: BLE001
        return False


def python_console() -> str:
    exe = Path(sys.executable)
    alt = exe.with_name("python.exe")
    return str(alt if alt.exists() else exe)


def iniciar_servidor() -> subprocess.Popen:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    log = open(LOG, "a", encoding="utf-8")
    srv = subprocess.Popen(
        [python_console(), "-m", "streamlit", "run", str(AQUI / "app.py"),
         "--server.port", str(PORTA), "--server.headless", "true", "--server.address", "localhost",
         "--browser.gatherUsageStats", "false", "--global.developmentMode", "false"],
        cwd=AQUI, stdout=log, stderr=subprocess.STDOUT, creationflags=NO_WINDOW,
    )
    try:
        PID.write_text(str(srv.pid))
    except OSError:
        pass
    return srv


def achar_navegador() -> str | None:
    bases = [os.environ.get(k, "") for k in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    rel = [r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"]
    for r in rel:
        for b in bases:
            p = Path(b) / r
            if b and p.exists():
                return str(p)
    return None


def abrir_janela() -> subprocess.Popen | None:
    nav = achar_navegador()
    if not nav:
        webbrowser.open(URL)
        return None
    perfil = Path(os.environ.get("LOCALAPPDATA", AQUI)) / "LicitacoesApp" / "janela"
    return subprocess.Popen([nav, f"--app={URL}", f"--user-data-dir={perfil}", "--window-size=1400,900",
                             "--no-first-run", "--no-default-browser-check"])


def main():
    if no_ar():
        if servidor_e_nosso() and pagina_ok():  # já está aberto: só mostra outra janela
            abrir_janela()
            return
        derrubar_servidor_velho()
    try:
        sys.path.insert(0, str(AQUI))
        import atualizador
        atualizador.atualizar()
    except Exception:  # noqa: BLE001  falha na atualização nunca impede o app de abrir
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(traceback.format_exc())
    srv = iniciar_servidor()
    for _ in range(120):
        if no_ar():
            break
        if srv.poll() is not None:
            raise RuntimeError(f"O servidor parou ao iniciar. Veja {LOG}")
        time.sleep(0.5)
    janela = abrir_janela()
    if janela is None:
        srv.wait()  # sem Edge/Chrome: o app fecha pelo botão "Fechar o programa"
        return
    t0 = time.time()
    janela.wait()
    if time.time() - t0 < 5:
        # o navegador passou a janela para um processo já aberto; o app fecha pelo botão "Fechar o programa"
        srv.wait()
        return
    srv.terminate()


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, f"Não foi possível abrir o app.\nDetalhes em:\n{LOG}",
                                         "Licitações", 0x10)
