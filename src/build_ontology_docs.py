#!/usr/bin/env python3
"""Regenerate the GitHub-Pages ontology site in docs/ (serializations + pyLODE HTML).

Output (served by GitHub Pages, content-negotiated to via the w3id .htaccess):
  docs/olympics-ontology.ttl / .rdf / .jsonld   — machine serializations
  docs/index.html                               — human-readable documentation (pyLODE)

Usage:  ./.venv/bin/python src/build_ontology_docs.py
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from rdflib import Graph

ROOT = Path(__file__).resolve().parent.parent
ONTOLOGY = ROOT / "ontology" / "olympics-ontology.ttl"
DOCS = ROOT / "docs"


def main() -> int:
    DOCS.mkdir(exist_ok=True)
    (DOCS / ".nojekyll").touch()  # tell GitHub Pages to serve files as-is

    g = Graph(); g.parse(ONTOLOGY, format="turtle")
    g.serialize(DOCS / "olympics-ontology.ttl", format="turtle")
    g.serialize(DOCS / "olympics-ontology.rdf", format="xml")
    g.serialize(DOCS / "olympics-ontology.jsonld", format="json-ld", auto_compact=True)
    print(f"  serializations written ({len(g)} triples)")

    try:
        subprocess.run([sys.executable, "-m", "pylode", str(ONTOLOGY),
                        "-o", str(DOCS / "index.html")], check=True)
        print("  index.html written (pyLODE)")
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("  pyLODE unavailable — run: pip install pylode  (HTML docs skipped)")
        return 1
    print(f"\nDocs ready in {DOCS.relative_to(ROOT)}/ — enable GitHub Pages on the /docs folder.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
