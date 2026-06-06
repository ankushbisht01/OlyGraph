# Self-hostable, read-only SPARQL endpoint for the Olympic KG (Apache Jena Fuseki + TDB2).
# Build context = repo root.  Requires data/rdf/olympics.nt.gz, data/rdf/sameas.nt and the ontology
# (produce them with: python src/etl/build_kg.py && python src/etl/entity_linking.py && gzip -k data/rdf/olympics.nt).
FROM eclipse-temurin:21-jre

ARG FUSEKI_VERSION=6.1.0
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates gzip \
    && rm -rf /var/lib/apt/lists/*

# Apache Jena Fuseki (archive.apache.org keeps every release permanently)
RUN curl -fsSL "https://archive.apache.org/dist/jena/binaries/apache-jena-fuseki-${FUSEKI_VERSION}.tar.gz" \
      | tar xz -C /opt && mv "/opt/apache-jena-fuseki-${FUSEKI_VERSION}" /opt/fuseki

# Staged data (loaded into TDB2 on first container start)
COPY data/rdf/olympics.nt.gz        /staging/olympics.nt.gz
COPY data/rdf/sameas.nt             /staging/sameas.nt
COPY ontology/olympics-ontology.ttl /staging/olympics-ontology.ttl
COPY deploy/entrypoint.sh           /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 3030
VOLUME /fuseki/db
# No --update flag in the entrypoint => the public endpoint is query-only (safe).
ENTRYPOINT ["/entrypoint.sh"]
