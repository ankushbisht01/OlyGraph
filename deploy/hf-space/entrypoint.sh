#!/usr/bin/env bash
# Load the KG into an ephemeral TDB2 (writable /tmp on HF), then serve query-only on :3030.
set -euo pipefail

DB=/tmp/fuseki/olympics
if [ ! -d "$DB" ] || [ -z "$(ls -A "$DB" 2>/dev/null)" ]; then
  echo ">> Loading KG into TDB2 at $DB ..."
  mkdir -p "$DB"
  gunzip -c /staging/olympics.nt.gz > /tmp/olympics.nt
  java -cp /opt/fuseki/fuseki-server.jar tdb2.tdbloader --loc="$DB" \
    /tmp/olympics.nt /staging/sameas.nt /staging/olympics-ontology.ttl
  rm -f /tmp/olympics.nt
fi

echo ">> Serving query-only SPARQL on :3030 (path /olympics/sparql)"
exec /opt/fuseki/fuseki-server --tdb2 --loc="$DB" /olympics
