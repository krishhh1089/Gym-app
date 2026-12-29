"""One replica. Only the gateway listens outside the container."""
import hashlib
import json
import os
import secrets
import signal
import subprocess
import sys
import time
import urllib.request
from common.peers import services, principals

env = os.environ
keys = json.loads(env["APP_KEYS"])
base = {k: env[k] for k in ("PATH", "PYTHONPATH", "PYTHONUNBUFFERED",
        "PYTHONDONTWRITEBYTECODE", "GYMSLOT_BUNDLE", "PGHOST", "REDISHOST", "ORIGIN")}
base.update(PGPORT=env.get("PGPORT", "5432"), REDISPORT=env.get("REDISPORT", "6379"))
passwords = {s.upper()+suffix: keys[s.upper()+suffix] for s in services
             for suffix in ("_PASSWORD", "_API_PASSWORD")}
cache = dict(base, CACHE_PASSWORD=env["REDISPASSWORD"])
tokens = {name: secrets.token_hex(32) for name in principals}
verify = {"VERIFY_"+name.upper(): hashlib.sha256(token.encode()).hexdigest()
          for name, token in tokens.items()}
children = []
port = int(env.get("PORT", "8000"))


def launch(folder, settings, listen=None):
    args = [sys.executable, "app/main.py"] if listen is None else [
        sys.executable, "-m", "uvicorn", "app.main:app", "--host",
        "0.0.0.0" if folder == "gateway" else "127.0.0.1", "--port", str(listen),
        "--no-access-log", "--no-proxy-headers"]
    children.append(subprocess.Popen(args, cwd=folder, env=settings))


def monitor():
    for child in children:
        if child.poll() is not None:
            raise RuntimeError("Backend process stopped")
    time.sleep(1)


def stop(*_):
    raise SystemExit(0)


signal.signal(signal.SIGTERM, stop)
try:
    import socket
    for host, number in [(base["PGHOST"], base["PGPORT"]), (base["REDISHOST"], base["REDISPORT"])]:
        for attempt in range(60):
            try:
                with socket.create_connection((host, int(number)), timeout=2):
                    break
            except OSError:
                if attempt == 59:
                    raise
                time.sleep(1)
    subprocess.run([sys.executable, "migrate.py"], check=True,
        env=dict(base, **passwords, PGUSER=env.get("PGUSER", "postgres"),
                 POSTGRES_PASSWORD=env["PGPASSWORD"]))
    for index, name in enumerate(services):
        settings = dict(cache, **verify, SERVICE=name, PEER_TOKEN=tokens[name],
                        PASSWORD=passwords[name.upper()+"_API_PASSWORD"])
        if name in ("identity", "student"):
            settings["DOMAIN"] = env.get("DOMAIN", "srmap.edu.in")
        if name == "identity":
            settings.update(JWT_SECRET=keys["JWT_SECRET"], GOOGLE_ID=env["GOOGLE_ID"],
                            GOOGLE_SECRET=env["GOOGLE_SECRET"], BOOTSTRAP_EMAIL=env.get("BOOTSTRAP_EMAIL", ""))
        if name == "notification":
            settings.update({k:v for k,v in env.items() if k.startswith("SMTP_") or k == "BREVO_API_KEY"})
        if name == "student" and env.get("PHOTO_HOSTS"):
            settings["PHOTO_HOSTS"] = env["PHOTO_HOSTS"]
        launch("services/"+name+"-service", settings, 9100+index)
    launch("gateway", cache, port)
    deadline = time.monotonic()+100
    while time.monotonic() < deadline:
        monitor()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/ready", timeout=5):
                break
        except OSError:
            continue
    else:
        raise RuntimeError("API readiness timeout")
    launch("worker", dict(cache, PEER_TOKEN=tokens["worker"]))
    while True:
        monitor()
finally:
    for child in children:
        if child.poll() is None:
            child.terminate()
    for child in children:
        try:
            child.wait(timeout=4)
        except subprocess.TimeoutExpired:
            child.kill()
