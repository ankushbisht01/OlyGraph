#!/usr/bin/env bash
# Load the KG into TDB2 on first start (persisted in the /fuseki/db volume), then serve it
# read-only. Subsequent starts skip the load and come up instantly.
set -euo pipefail

DB=/fuseki/db/olympics

if [ ! -d "$DB" ] || [ -z "$(ls -A "$DB" 2>/dev/null)" ]; then
  echo ">> First run: bulk-loading KG into TDB2 at $DB ..."
  mkdir -p "$DB"
  gunzip -c /staging/olympics.nt.gz > /tmp/olympics.nt
  java -cp /opt/fuseki/fuseki-server.jar tdb2.tdbloader --loc="$DB" \
    /tmp/olympics.nt /staging/sameas.nt /staging/olympics-ontology.ttl
  rm -f /tmp/olympics.nt
  echo ">> Load complete."
fi

echo ">> Serving query-only SPARQL at :3030/olympics/sparql"
exec /opt/fuseki/fuseki-server --tdb2 --loc="$DB" /olympics
