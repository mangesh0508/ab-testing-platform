"""Set up whatever is missing, then open the app:  python start.py

First run: a few minutes and an internet connection (about 95 MB of data). Later runs start in seconds.
  --rebuild      load the archive again and repeat the simulations (keeps accounts and tests)
  --build-only   prepare everything but do not start
  --port 9001    use other ports: the app on 9001 and the demo shop on 9002        --no-browser   do not open a window
  --host-build   for a hosting service (render.yaml): use the Python that is running, and prepare the data and pages

Uses only Python's standard library, because it runs before anything is installed.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOSTED = "--host-build" in sys.argv
COMPLETE = """
import sys; sys.path.insert(0, 'src')
from db import connect
with connect() as con:
    names = {r['name'] for r in con.execute('SELECT name FROM archive.findings')}
    examples = con.execute("SELECT count(*) AS n FROM app.experiments WHERE owner_id IS NULL AND status = 'finished'").fetchone()['n']
sys.exit(0 if names >= {'size', 'split', 'often', 'curse', 'headlines', 'twins', 'proof'} and examples == 4 else 1)"""


def stop(message):
    sys.exit(f"\n{message}")


def run(what, *command):
    print(f"\n--- {what}", flush=True)
    if subprocess.run([str(c) for c in command], cwd=ROOT).returncode:
        stop(f"Stopped: '{what}' failed. The reason is in the lines above; fix it and run start.py again.")


# ---------- Python packages ----------
def venv_python(root=ROOT):
    if HOSTED:
        return Path(sys.executable)
    return root / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")


def fingerprint(path):
    return hashlib.sha256(path.read_text(encoding="utf-8").encode()).hexdigest()      # same for LF and CRLF files


def packages_current(root=ROOT):
    stamp = root / ".venv/installed.txt"
    return venv_python(root).exists() and stamp.exists() and stamp.read_text() == fingerprint(root / "requirements.txt")


def install_packages():
    if packages_current():
        return
    if not venv_python().exists():
        run("Create the Python environment", sys.executable, "-m", "venv", ROOT / ".venv")
    run("Install Python packages", venv_python(), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", "requirements.txt")
    (ROOT / ".venv/installed.txt").write_text(fingerprint(ROOT / "requirements.txt"))


# ---------- data ----------
def data_complete():
    return subprocess.run([str(venv_python()), "-c", COMPLETE], cwd=ROOT, stderr=subprocess.DEVNULL).returncode == 0


def build_data():
    run("Download the Upworthy archive", venv_python(), "src/download.py")
    run("Load it into PostgreSQL and analyse it", venv_python(), "src/archive.py")
    run("Prove the method on simulated tests", venv_python(), "src/prove.py")
    run("Run the example tests through the demo shop", venv_python(), "src/examples.py")


# ---------- web pages ----------
def pages_current(root=ROOT):
    built = root / "web/dist/index.html"
    if not built.exists():
        return False
    sources = [p for p in (root / "web/src").rglob("*") if p.is_file()] + [root / "web/index.html", root / "web/package-lock.json"]
    return max(p.stat().st_mtime for p in sources) <= built.stat().st_mtime


def node_ok(version):
    """Vite 8 needs Node 20.19 or later in version 20, or 22.12 and up."""
    found = re.match(r"v(\d+)\.(\d+)", version)
    if not found:
        return False
    major, minor = map(int, found.groups())
    return (major == 20 and minor >= 19) or (major == 22 and minor >= 12) or major > 22


def build_pages():
    if pages_current():
        return
    node, npm = shutil.which("node"), shutil.which("npm")
    version = subprocess.run([node, "-v"], capture_output=True, text=True).stdout.strip() if node else ""
    if not npm or not node_ok(version):
        stop(f"The web pages need Node.js 22.12 or later ({f'found {version}' if version else 'not found'}). Install it from https://nodejs.org, then run start.py again.")
    lock, installed = ROOT / "web/package-lock.json", ROOT / "web/node_modules/.package-lock.json"
    if not installed.exists() or installed.stat().st_mtime < lock.stat().st_mtime:
        run("Install web packages", npm, "--prefix", "web", "ci", "--include=dev", "--no-audit", "--no-fund")
    run("Build the web pages", npm, "--prefix", "web", "run", "build")


# ---------- the two servers ----------
def who_is_on(port, path, name):
    """'ours', 'other' or None (free)."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=3) as r:
            return "ours" if json.load(r)["name"] == name else "other"
    except urllib.error.HTTPError:
        return "other"
    except urllib.error.URLError as e:
        return None if isinstance(e.reason, ConnectionRefusedError) else "other"
    except (OSError, ValueError, KeyError, TypeError):
        return "other"


def app_on(port):
    return who_is_on(port, "/api/about", "ab-api")


def shop_on(port):
    return who_is_on(port, "/health", "ab-shop")


def announce(port, browser):
    for _ in range(120):
        if app_on(port) == "ours" and shop_on(port + 1) == "ours":
            print(f"\nReady: http://localhost:{port}    Press Ctrl+C to stop.", flush=True)
            if browser:
                webbrowser.open(f"http://localhost:{port}")
            return
        time.sleep(0.5)


def serve(port, browser):
    env = {**os.environ, "AB_API_PORT": str(port), "AB_SHOP_PORT": str(port + 1), "AB_API_URL": f"http://127.0.0.1:{port}", "AB_SHOP_URL": f"http://127.0.0.1:{port + 1}"}
    threading.Thread(target=announce, args=(port, browser), daemon=True).start()
    both = [subprocess.Popen([str(venv_python()), f"src/{name}.py"], cwd=ROOT, env=env) for name in ("api", "shop")]
    try:
        while all(p.poll() is None for p in both):
            time.sleep(0.5)
        print("\nOne of the two servers stopped, so the other is stopped too. The reason is in the lines above.")
        code = 1
    except KeyboardInterrupt:
        code = 0
        try:
            both[0].wait(15)                            # Ctrl+C reached them as well: let the API close the database
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            pass
    for p in both:
        if p.poll() is None:
            p.terminate()
    sys.exit(code)


def main():
    ask = argparse.ArgumentParser(description="Set up whatever is missing, then open the app.")
    ask.add_argument("--rebuild", action="store_true", help="load the archive again and repeat the simulations")
    ask.add_argument("--build-only", action="store_true", help="prepare everything but do not start")
    ask.add_argument("--host-build", action="store_true", help="for a hosting service: no separate Python environment")
    ask.add_argument("--port", type=int, default=8001)
    ask.add_argument("--no-browser", action="store_true")
    a = ask.parse_args()
    if sys.version_info < (3, 12):
        stop(f"This project needs Python 3.12 or later; this is {sys.version.split()[0]}.")
    a.build_only |= a.host_build
    if not a.build_only:
        api, shop = app_on(a.port), shop_on(a.port + 1)
        if api == shop == "ours":
            print(f"The app is already running: http://localhost:{a.port}")
            if not a.no_browser:
                webbrowser.open(f"http://localhost:{a.port}")
            return
        if api or shop:
            stop(f"Port {a.port if api else a.port + 1} is in use. Try: python start.py --port {a.port + 1000}")

    if not a.host_build:
        install_packages()
    if a.rebuild or not data_complete():
        build_data()
    build_pages()
    if a.build_only:
        print("\nReady. Start the app with: python start.py")
    else:
        serve(a.port, not a.no_browser)


if __name__ == "__main__":
    main()
