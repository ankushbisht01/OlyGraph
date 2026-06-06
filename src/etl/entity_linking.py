#!/usr/bin/env python3
"""Link KG entities to Wikidata via owl:sameAs, making the graph true Linked Open Data (Phase 2c).

Uses *exact external identifiers* rather than fuzzy name matching, so links are high-precision:
  * NOCs      ── Wikidata IOC country code  (P984)  matched to oly:nocCode
  * Athletes  ── Wikidata Olympedia people ID (P8286) matched to the Olympedia athlete_id

Both are resolved with batched SPARQL VALUES queries against the Wikidata endpoint. Athlete
linking is capped (--athletes N, default 600, prioritising medallists) to stay within rate limits;
the methodology scales to the full set. Writes data/rdf/sameas.nt and reports linkage rates.

Usage:  ./.venv/bin/python src/etl/entity_linking.py [--athletes 600]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import pandas as pd
from SPARQLWrapper import JSON, SPARQLWrapper

sys.path.insert(0, str(Path(__file__).resolve().parent))
import uri_utils as U  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "rdf" / "sameas.nt"
ENDPOINT = "https://query.wikidata.org/sparql"
UA = "OlympicKG/0.1 (research; entity linking) python-SPARQLWrapper"
SAMEAS = "<http://www.w3.org/2002/07/owl#sameAs>"


def _run(query: str, retries: int = 2) -> list[dict]:
    for attempt in range(retries + 1):
        try:
            s = SPARQLWrapper(ENDPOINT, agent=UA)
            s.setQuery(query)
            s.setReturnFormat(JSON)
            return s.query().convert()["results"]["bindings"]
        except Exception as e:  # noqa: BLE001
            if "429" in str(e) and attempt < retries:
                print("    429 rate-limited; waiting 65s..."); time.sleep(65); continue
            raise


def link_nocs() -> list[tuple]:
    """Map every Wikidata IOC code (P984) to its item, then join to our NOC codes."""
    rows = _run("SELECT ?item ?code WHERE { ?item wdt:P984 ?code }")
    wd = {r["code"]["value"].strip().upper(): r["item"]["value"] for r in rows}
    codes = pd.read_csv(RAW / "Olympics_Country.csv", dtype=str)["noc"].str.upper().tolist()
    links = [(U.noc(c), wd[c]) for c in codes if c in wd]
    print(f"  NOCs: {len(links)}/{len(codes)} linked via P984")
    return links


def _medallist_ids(cap: int) -> list[str]:
    df = pd.read_csv(RAW / "Olympic_Athlete_Event_Results.csv",
                     dtype=str, keep_default_na=False, usecols=["athlete_id", "medal"])
    medallists = df[df["medal"] != ""]["athlete_id"].drop_duplicates().tolist()
    return medallists[:cap]


def link_athletes(cap: int, batch: int = 150) -> list[tuple]:
    ids = _medallist_ids(cap)
    links, found_ids = [], set()
    for i in range(0, len(ids), batch):
        chunk = ids[i:i + batch]
        values = " ".join(f'"{a}"' for a in chunk)
        q = (f"SELECT ?item ?oid WHERE {{ VALUES ?oid {{ {values} }} "
             f"?item wdt:P8286 ?oid . }}")
        try:
            for r in _run(q):
                oid = r["oid"]["value"]
                links.append((U.athlete(oid), r["item"]["value"]))
                found_ids.add(oid)
        except Exception as e:  # noqa: BLE001
            print(f"    batch {i // batch} failed ({e}); continuing")
        time.sleep(1.0)  # be polite to the public endpoint
    print(f"  Athletes: {len(found_ids)}/{len(ids)} medallists linked via P8286")
    return links


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--athletes", type=int, default=600, help="cap on medallists to link")
    args = ap.parse_args(argv)

    links: list[tuple] = []
    try:
        links += link_nocs()
    except Exception as e:  # noqa: BLE001
        print(f"  NOC linking failed: {e}")
    links += link_athletes(args.athletes)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as fh:
        for local, wd in links:
            fh.write(f"{local.n3()} {SAMEAS} <{wd}> .\n")
    print(f"\nWrote {len(links):,} owl:sameAs triples -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
