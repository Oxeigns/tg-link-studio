"""Run website and exactly one Telegram polling worker in a Docker service."""
import logging
import os
import signal
import subprocess
import sys
import time

log = logging.getLogger("tg-link-studio.docker")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

def commands(env):
    port = int(env.get("PORT", "8000"))
    web = ["gunicorn", "--workers", "1", "--timeout", "300",
           "--bind", f"0.0.0.0:{port}", "web:app"]
    children = [("website", web)]
    if (env.get("BOT_TOKEN") or env.get("TELEGRAM_BOT_TOKEN") or "").strip():
        children.append(("telegram bot", [sys.executable, "-u", "-m", "utility.app"]))
    return children

def main():
    processes = []
    stopping = False
    def stop(*_):
        nonlocal stopping
        stopping = True
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        for name, command in commands(os.environ):
            log.info("Starting %s.", name)
            processes.append((name, subprocess.Popen(command)))
        if len(processes) == 1:
            log.warning("No BOT_TOKEN configured; only the website will run.")
        while not stopping:
            for name, proc in processes:
                code = proc.poll()
                if code is not None:
                    log.error("%s exited with code %s; stopping container.", name, code)
                    return code or 1
            time.sleep(0.5)
        return 0
    finally:
        for name, proc in processes:
            if proc.poll() is None: proc.terminate()
        for name, proc in processes:
            try: proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

if __name__ == "__main__":
    sys.exit(main())
