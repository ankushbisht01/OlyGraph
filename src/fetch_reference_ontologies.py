#!/usr/bin/env python3
"""Download the reference ontologies used in the structural-metric comparison.

Reproducible: re-run to refresh ontology/external/. These are widely-used vocabularies that our
ontology either reuses or is comparable to:

  * DBpedia ontology   — cross-domain; itself models Olympic data (dbo:Athlete, dbo:OlympicResult)
  * BBC Sport Ontology — the canonical sport-domain ontology (teams, competitions, events)
  * schema.org         — general-purpose reference vocabulary (we reuse schema:Person, SportsEvent)
  * FOAF               — person/agent vocabulary (we reuse foaf:Person)

Usage:  ./.venv/bin/python src/fetch_reference_ontologies.py
"""
from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "ontology" / "external"

# (filename, url, Accept header)
SOURCES = [
    ("dbpedia.owl", "http://mappings.dbpedia.org/server/ontology/export", "application/rdf+xml"),
    ("bbc-sport.ttl", "https://iptc.org/thirdparty/bbc-ontologies/sport.ttl", "text/turtle"),
    ("schemaorg.ttl", "https://schema.org/version/latest/schemaorg-current-https.ttl", "text/turtle"),
    ("foaf.rdf", "http://xmlns.com/foaf/spec/index.rdf", "application/rdf+xml"),
]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    ok = True
    for name, url, accept in SOURCES:
        dest = OUT / name
        try:
            req = urllib.request.Request(url, headers={"Accept": accept,
                                                       "User-Agent": "olympic-kg/0.1"})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            dest.write_bytes(data)
            print(f"  ✓ {name:<16} {len(data):>9,} bytes  <- {url}")
        except Exception as e:  # noqa: BLE001
            print(f"  ✗ {name:<16} FAILED: {e}")
            ok = False
    print(f"\nSaved to {OUT.relative_to(ROOT)}/")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
