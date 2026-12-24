"""Download the Upworthy Research Archive (32,487 real headline tests, CC BY 4.0) from the Open Science Framework.

The authors published it in three parts, each a random sample. The parts matter later: ideas come from one and are checked on the others.
"""
import csv
import hashlib
from datetime import datetime, timezone
from pathlib import Path

import requests

RAW = Path(__file__).resolve().parents[1] / "data/raw"
MANIFEST = RAW.parent / "manifest.csv"
FILES = {"exploratory": ("https://osf.io/download/3vqmp/", 14_260_949), "holdout": ("https://osf.io/download/ynf3k/", 14_174_776), "confirmatory": ("https://osf.io/download/vy8mj/", 66_517_697)}


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, (url, size) in FILES.items():
        path = RAW / f"{name}.csv"
        if not path.exists() or path.stat().st_size != size:
            with requests.get(url, timeout=120, stream=True) as r:
                r.raise_for_status()
                part = path.with_suffix(".part")
                with open(part, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
            if part.stat().st_size != size:
                raise SystemExit(f"{name}: {part.stat().st_size:,} bytes arrived, {size:,} expected. Run this again.")
            part.replace(path)
        rows.append((name, url, size, hashlib.sha256(path.read_bytes()).hexdigest(), datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")))
        print(f"{name:<14}{size:>12,} bytes")
    with open(MANIFEST, "w", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows([("part", "url", "bytes", "sha256", "downloaded_at"), *rows])


if __name__ == "__main__":
    main()
