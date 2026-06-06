#!/usr/bin/env bash
# Copy the built KG files into this folder so the Docker Space can bundle them.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"

if [ ! -f "$ROOT/data/rdf/olympics.nt.gz" ]; then
  echo "Build the KG first:" >&2
  echo "  python src/etl/build_kg.py && python src/etl/entity_linking.py && gzip -kf data/rdf/olympics.nt" >&2
  exit 1
fi
cp "$ROOT/data/rdf/olympics.nt.gz"        "$HERE/olympics.nt.gz"
cp "$ROOT/data/rdf/sameas.nt"             "$HERE/sameas.nt"
cp "$ROOT/ontology/olympics-ontology.ttl" "$HERE/olympics-ontology.ttl"
echo "Staged olympics.nt.gz, sameas.nt, olympics-ontology.ttl into $HERE"
