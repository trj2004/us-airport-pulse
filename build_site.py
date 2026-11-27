from __future__ import annotations

import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "site"
DIST = ROOT / "dist"


def main() -> None:
    if DIST.exists():
        shutil.rmtree(DIST)
    shutil.copytree(SOURCE, DIST)
    data = DIST / "data"
    data.mkdir(parents=True, exist_ok=True)
    for filename in ("history.csv", "status.json", "flights_latest.json"):
        source = ROOT / "data" / filename
        if source.exists():
            shutil.copy2(source, data / filename)
    print(f"Built {DIST}")


if __name__ == "__main__":
    main()
