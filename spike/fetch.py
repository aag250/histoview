"""Download third-party datasets for the geometry spike into spike/downloads/
(gitignored). Run: uv run python spike/fetch.py"""

import urllib.request
import zipfile
from pathlib import Path

DL = Path(__file__).parent / "downloads"
SOURCES = {
    # CC BY 4.0, Seshat Global History Databank
    "cliopatria.geojson.zip": "https://github.com/Seshat-Global-History-Databank/cliopatria/raw/HEAD/cliopatria.geojson.zip",
    # Public domain, Natural Earth 1:10m admin-0 countries
    "ne_10m_admin_0_countries.zip": "https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_0_countries.zip",
}
from histoview.sources import USER_AGENT

HEADERS = {"User-Agent": USER_AGENT}


def main() -> None:
    DL.mkdir(exist_ok=True)
    for name, url in SOURCES.items():
        dest = DL / name
        if not dest.exists():
            print(f"downloading {name}…")
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=300) as r, open(dest, "wb") as f:
                while chunk := r.read(1 << 20):
                    f.write(chunk)
        out = DL / name.removesuffix(".zip")
        if not out.exists():
            with zipfile.ZipFile(dest) as z:
                z.extractall(out)
        print(f"{name}: {dest.stat().st_size / 1e6:.1f} MB -> {out.relative_to(DL.parent)}")


if __name__ == "__main__":
    main()
