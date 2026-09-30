"""Download every public source into data/raw/.

Every source here is public domain or CC BY 4.0, so the graph built from them
may be used for any purpose, commercial included. The only obligation is to
credit the World Bank. See docs/data-provenance.md.

IMF PortWatch was used in an earlier version and has been REMOVED: the IMF asks
that commercial reuse of its data be cleared with it first. Do not add it, or
any other source with a restriction on use, to SOURCES -- a test refuses any
licence not on the ALLOWED_LICENCES list.

Nothing downloaded is committed: data/ is git-ignored.

    python -m etl.download_data                 # fetch what is missing
    python -m etl.download_data --force         # re-fetch everything
    python -m etl.download_data --only ports
"""
from __future__ import annotations

import csv
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import click
import requests

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
RAW_DIR = DATA_DIR / "raw"
MANIFEST = "MANIFEST.json"

WORLD_BANK = "https://api.worldbank.org/v2/country/all/indicator"
WIKIDATA = "https://www.wikidata.org/wiki/Special:EntityData"

PUBLIC_DOMAIN = "Public domain"
PDDL = "ODC-PDDL-1.0 (public domain)"
CC0 = "CC0 1.0 (public domain)"
CC_BY = "CC BY 4.0"
# The only terms a source may carry. All four allow any use, commercial
# included; CC BY 4.0 alone asks for credit.
ALLOWED_LICENCES = (PUBLIC_DOMAIN, PDDL, CC0, CC_BY)

# World Bank indicator code -> the Country property it becomes.
WB_INDICATORS = {
    "LP.LPI.OVRL.XQ": "lpi_overall",
    "LP.LPI.CUST.XQ": "lpi_customs",
    "LP.LPI.INFR.XQ": "lpi_infrastructure",
    "LP.LPI.ITRN.XQ": "lpi_intl_shipments",
    "LP.LPI.LOGS.XQ": "lpi_logistics_quality",
    "LP.LPI.TRAC.XQ": "lpi_tracking",
    "LP.LPI.TIME.XQ": "lpi_timeliness",
    "IS.SHP.GCNW.XQ": "liner_connectivity",
    "IS.SHP.GOOD.TU": "container_teu",
}

# Wikidata item -> the name this graph uses for it. The name is fixed here
# rather than taken from Wikidata's label, which anyone can edit; only the
# coordinates are read from Wikidata. Each id was checked by hand against its
# description on 2026-09-29.
CHOKEPOINTS = {
    "Q899": "Suez Canal",
    "Q7350": "Panama Canal",
    "Q35958": "Bosporus",
    "Q83318": "Bab-el-Mandeb",
    "Q48359": "Strait of Malacca",
    "Q79883": "Strait of Hormuz",
    "Q4092": "Cape of Good Hope",
    "Q36124": "Strait of Gibraltar",
    "Q104662": "Oresund",
    "Q48365": "Strait of Magellan",
}

# key -> what it is, where it comes from, and the terms it is offered under.
# tests/test_docs_match_data.py pins this table to docs/data-provenance.md.
SOURCES: dict[str, dict] = {
    "countries": {
        "title": "ISO 3166 country codes",
        "publisher": "Open Knowledge / datasets",
        "url": "https://raw.githubusercontent.com/datasets/country-codes/main/data/country-codes.csv",
        "page": "https://github.com/datasets/country-codes",
        "licence": PDDL,
        "citation": "datasets/country-codes",
        "file": "countries.csv",
        "kind": "http",
    },
    "airports": {
        "title": "OurAirports airport database",
        "publisher": "OurAirports",
        "url": "https://davidmegginson.github.io/ourairports-data/airports.csv",
        "page": "https://ourairports.com/data/",
        "licence": PUBLIC_DOMAIN,
        "citation": "OurAirports, https://ourairports.com/data/",
        "file": "airports.csv",
        "kind": "http",
    },
    "worldbank": {
        "title": "Logistics Performance Index, liner connectivity, container traffic",
        "publisher": "World Bank",
        "url": WORLD_BANK,
        "page": "https://data.worldbank.org/indicator/LP.LPI.OVRL.XQ",
        "licence": CC_BY,
        "citation": "Source: World Bank, World Development Indicators",
        "file": "worldbank.json",
        "kind": "worldbank",
    },
    "ports": {
        "title": "Natural Earth ports, 1:10m",
        "publisher": "Natural Earth",
        "url": "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_ports.geojson",
        "page": "https://www.naturalearthdata.com/downloads/10m-cultural-vectors/ports/",
        "licence": PUBLIC_DOMAIN,
        "citation": "Made with Natural Earth",
        "file": "ports.geojson",
        "kind": "geojson",
    },
    "locodes": {
        "title": "UN/LOCODE location codes",
        "publisher": "Open Knowledge / datasets (from UNECE)",
        "url": "https://raw.githubusercontent.com/datasets/un-locode/main/data/code-list.csv",
        "page": "https://github.com/datasets/un-locode",
        "licence": PDDL,
        "citation": "datasets/un-locode",
        "file": "locodes.csv",
        "kind": "http",
    },
    "chokepoints": {
        "title": "Locations of ten maritime chokepoints",
        "publisher": "Wikidata",
        "url": WIKIDATA,
        "page": "https://www.wikidata.org",
        "licence": CC0,
        "citation": "Wikidata",
        "file": "chokepoints.json",
        "kind": "wikidata",
    },
    "hs_codes": {
        "title": "Harmonized System product classification",
        "publisher": "Open Knowledge / datasets (from UN Comtrade)",
        "url": "https://raw.githubusercontent.com/datasets/harmonized-system/main/data/harmonized-system.csv",
        "page": "https://github.com/datasets/harmonized-system",
        "licence": PDDL,
        "citation": "datasets/harmonized-system",
        "file": "hs_codes.csv",
        "kind": "http",
    },
    "hs_sections": {
        "title": "Harmonized System section names",
        "publisher": "Open Knowledge / datasets (from UN Comtrade)",
        "url": "https://raw.githubusercontent.com/datasets/harmonized-system/main/data/sections.csv",
        "page": "https://github.com/datasets/harmonized-system",
        "licence": PDDL,
        "citation": "datasets/harmonized-system",
        "file": "hs_sections.csv",
        "kind": "http",
    },
}

SESSION = requests.Session()
SESSION.headers["User-Agent"] = "supplychain-logistics-kg/0.1 (+https://git.samyama.ai)"


def get(url: str, params: dict | None = None, tries: int = 4) -> requests.Response:
    """GET with backoff."""
    last: Exception | None = None
    for attempt in range(tries):
        try:
            resp = SESSION.get(url, params=params, timeout=120)
            resp.raise_for_status()
            return resp
        except requests.RequestException as exc:
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"giving up on {url}: {last}")


def fetch_http(src: dict, out: Path) -> int:
    out.write_bytes(get(src["url"]).content)
    with out.open(encoding="utf-8-sig", newline="") as handle:
        return sum(1 for _ in csv.DictReader(handle))


def fetch_geojson(src: dict, out: Path) -> int:
    payload = get(src["url"]).json()
    out.write_text(json.dumps(payload), encoding="utf-8")
    return len(payload["features"])


def fetch_worldbank(src: dict, out: Path) -> int:
    """One file holding every indicator, keeping only observed values."""
    collected: dict[str, list[dict]] = {}
    for code in WB_INDICATORS:
        payload = get(f"{src['url']}/{code}",
                      {"format": "json", "per_page": 20000, "date": "2007:2030"}).json()
        meta, rows = payload[0], payload[1] or []
        if meta.get("pages", 1) != 1:
            raise RuntimeError(f"{code}: {meta['pages']} pages, expected one")
        collected[code] = [
            {"iso3": r["countryiso3code"], "year": int(r["date"]), "value": r["value"]}
            for r in rows if r["value"] is not None and r["countryiso3code"]
        ]
    out.write_text(json.dumps(collected), encoding="utf-8")
    return sum(len(v) for v in collected.values())


def fetch_wikidata(src: dict, out: Path) -> int:
    """Coordinates (property P625) of each chokepoint.

    An item with no coordinates is an error, not a skipped row: the list is ten
    long and hand-checked, and routing needs every one of them.
    """
    rows = []
    for qid, name in CHOKEPOINTS.items():
        entity = get(f"{src['url']}/{qid}.json").json()["entities"][qid]
        claims = entity["claims"].get("P625")
        if not claims:
            raise RuntimeError(f"{qid} ({name}) has no coordinates on Wikidata")
        value = claims[0]["mainsnak"]["datavalue"]["value"]
        rows.append({
            "qid": qid, "name": name,
            "wikidata_label": entity["labels"].get("en", {}).get("value"),
            "lat": value["latitude"], "lon": value["longitude"],
        })
    out.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return len(rows)


FETCHERS = {
    "http": fetch_http,
    "geojson": fetch_geojson,
    "worldbank": fetch_worldbank,
    "wikidata": fetch_wikidata,
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read_manifest(raw_dir: Path = RAW_DIR) -> dict:
    path = raw_dir / MANIFEST
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def missing(raw_dir: Path = RAW_DIR) -> list[str]:
    """Sources whose file is not in `raw_dir`."""
    return [key for key, src in SOURCES.items() if not (raw_dir / src["file"]).exists()]


def strays(raw_dir: Path = RAW_DIR) -> list[str]:
    """Files in `raw_dir` that no current source accounts for.

    Left behind by an earlier version, they would sit beside the public-domain
    data under terms nobody is tracking. `--prune` removes them.
    """
    if not raw_dir.exists():
        return []
    known = {src["file"] for src in SOURCES.values()} | {MANIFEST}
    return sorted(p.name for p in raw_dir.iterdir() if p.is_file() and p.name not in known)


def download_all(only: tuple[str, ...] = (), force: bool = False,
                 raw_dir: Path = RAW_DIR) -> dict:
    raw_dir.mkdir(parents=True, exist_ok=True)
    manifest = {k: v for k, v in read_manifest(raw_dir).items() if k in SOURCES}
    for key, src in SOURCES.items():
        if only and key not in only:
            continue
        out = raw_dir / src["file"]
        entry = manifest.get(key, {})
        if out.exists() and not force and entry.get("url") == src["url"]:
            print(f"[skip]     {key:14} {out.name} already present")
            continue
        started = time.time()
        rows = FETCHERS[src["kind"]](src, out)
        manifest[key] = {
            "file": src["file"],
            "url": src["url"],
            "licence": src["licence"],
            "citation": src["citation"],
            "rows": rows,
            "bytes": out.stat().st_size,
            "sha256": sha256(out),
            "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        print(f"[download] {key:14} {rows:>8,} rows  {out.stat().st_size / 1024:>9,.0f} KB"
              f"  {time.time() - started:5.1f}s")
    (raw_dir / MANIFEST).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


@click.command()
@click.option("--only", multiple=True, type=click.Choice(sorted(SOURCES)),
              help="Fetch just this source. Repeatable.")
@click.option("--force", is_flag=True, help="Re-fetch files that are already present.")
@click.option("--prune", is_flag=True,
              help="Delete files in data/raw/ that no current source accounts for.")
def main(only, force, prune):
    download_all(only, force)
    left = strays()
    if left and prune:
        for name in left:
            (RAW_DIR / name).unlink()
            print(f"[prune]    removed {name}")
    elif left:
        print(f"\n{len(left)} file(s) in {RAW_DIR} belong to no current source: "
              f"{', '.join(left)}")
        print("they are not used. Remove them with --prune.")
    gone = missing()
    if gone:
        raise SystemExit(f"still missing: {', '.join(gone)}")
    print(f"\nall {len(SOURCES)} sources present in {RAW_DIR}")
    print("next:  python -m etl.loader --dry-run")


if __name__ == "__main__":
    main()
