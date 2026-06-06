#!/usr/bin/env python3
"""Create a Zenodo deposition for the KG + ontology and upload the files (gets a DOI).

One-time setup: create a Zenodo account, then Account → Applications → Personal access tokens
(scopes: deposit:write, deposit:actions), and export it:

    export ZENODO_TOKEN=xxxxxxxx
    ./.venv/bin/python zenodo/upload_zenodo.py            # draft (review then click Publish)
    ./.venv/bin/python zenodo/upload_zenodo.py --publish  # publish immediately (mints the DOI)
    ZENODO_SANDBOX=1 ... # use sandbox.zenodo.org for a dry run

Uploads: data/rdf/olympics.nt.gz, data/rdf/sameas.nt, ontology/olympics-ontology.ttl,
ontology/shapes.ttl. Metadata comes from zenodo/zenodo-metadata.json.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
META = ROOT / "zenodo" / "zenodo-metadata.json"
FILES = [
    ROOT / "data" / "rdf" / "olympics.nt.gz",
    ROOT / "data" / "rdf" / "sameas.nt",
    ROOT / "ontology" / "olympics-ontology.ttl",
    ROOT / "ontology" / "shapes.ttl",
]


def api_base() -> str:
    return "https://sandbox.zenodo.org" if os.environ.get("ZENODO_SANDBOX") else "https://zenodo.org"


def _req(method: str, url: str, token: str, data: bytes | None = None,
         ctype: str = "application/json"):
    sep = "&" if "?" in url else "?"
    req = urllib.request.Request(f"{url}{sep}access_token={token}", data=data, method=method)
    req.add_header("Content-Type", ctype)
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read() or b"{}")


def main(argv: list[str]) -> int:
    token = os.environ.get("ZENODO_TOKEN")
    if not token:
        print("Set ZENODO_TOKEN first (see this file's docstring)."); return 1
    missing = [f for f in FILES if not f.exists()]
    if missing:
        print("Missing files (build the KG first):", *[str(m) for m in missing], sep="\n  ")
        return 1

    base = api_base()
    metadata = json.loads(META.read_text())
    print(f"Creating deposition on {base} ...")
    dep = _req("POST", f"{base}/api/deposit/depositions", token, b"{}")
    dep_id, bucket = dep["id"], dep["links"]["bucket"]

    for f in FILES:
        print(f"  uploading {f.name} ({f.stat().st_size/1e6:.1f} MB) ...")
        with f.open("rb") as fh:
            _req("PUT", f"{bucket}/{f.name}", token, fh.read(),
                 ctype="application/octet-stream")

    _req("PUT", f"{base}/api/deposit/depositions/{dep_id}", token,
         json.dumps(metadata).encode())
    edit_url = f"{base}/deposit/{dep_id}"
    print(f"\nDraft created: {edit_url}")

    if "--publish" in argv:
        pub = _req("POST", f"{base}/api/deposit/depositions/{dep_id}/actions/publish", token)
        print(f"PUBLISHED — DOI: {pub.get('doi') or pub['links'].get('doi')}")
    else:
        print("Review it in the browser and click Publish (or re-run with --publish).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
