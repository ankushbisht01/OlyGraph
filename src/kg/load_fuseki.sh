#!/usr/bin/env bash
# Bulk-load the Olympic KG (data + Wikidata sameAs links + ontology) into a TDB2 database
# for Apache Jena Fuseki. Fast, disk-based load (~8s for 3.36M triples). Requires Java 17+.
#
# Usage:  bash src/kg/load_fuseki.sh
# Then:   $FUSEKI/fuseki-server --tdb2 --loc=run/databases/olympics --update /olympics
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
FUSEKI="${FUSEKI_HOME:-$ROOT/apache-jena-fuseki-6.1.0}"
DB="$ROOT/run/databases/olympics"

# Put Homebrew's OpenJDK on PATH if present (macOS); otherwise rely on the system java.
[ -d /opt/homebrew/opt/openjdk/bin ] && export PATH="/opt/homebrew/opt/openjdk/bin:$PATH"

if [ ! -f "$ROOT/data/rdf/olympics.nt" ]; then
  echo "Missing data/rdf/olympics.nt — build it first: python src/etl/build_kg.py" >&2
  exit 1
fi

mkdir -p "$ROOT/run/databases"
echo "Loading into TDB2 at $DB ..."
java -cp "$FUSEKI/fuseki-server.jar" tdb2.tdbloader --loc="$DB" \
  "$ROOT/data/rdf/olympics.nt" \
  "$ROOT/data/rdf/sameas.nt" \
  "$ROOT/ontology/olympics-ontology.ttl"

echo
echo "Loaded. Start the SPARQL server with:"
echo "  $FUSEKI/fuseki-server --tdb2 --loc=$DB --update /olympics"
echo "Endpoint: http://localhost:3030/olympics/sparql"
