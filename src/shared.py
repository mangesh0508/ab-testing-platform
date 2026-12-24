"""What the API and the shop must agree on: who sees which version, and the key they use with each other."""
import hashlib
import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("AB_DATA", ROOT / "data"))
API_URL = os.environ.get("AB_API_URL", "http://127.0.0.1:8001")
SHOP_URL = os.environ.get("AB_SHOP_URL", "http://127.0.0.1:8002")
ONLINE = os.environ.get("AB_ONLINE") == "1"      # a public demo: tighter limits, and accounts that disappear after a week
KEEP_DAYS = 7
CHANGES = {"button": "Green button instead of blue", "delivery": "Free delivery message", "reviews": "Customer reviews on the page", "price": "Old price crossed out"}


def version_for(experiment_id, visitor_id):
    """A or B, from a hash: evenly spread, the same on every visit, and unrelated between tests."""
    return "AB"[hashlib.sha256(f"{experiment_id}:{visitor_id}".encode()).digest()[0] & 1]


def service_key():
    """Made once on this computer and never committed. Only the two services know it."""
    file = DATA / "service.key"
    DATA.mkdir(parents=True, exist_ok=True)
    try:
        with open(file, "x", encoding="ascii") as f:
            f.write(secrets.token_urlsafe(32))
    except FileExistsError:
        pass
    return file.read_text(encoding="ascii")
