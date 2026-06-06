# Hugging Face Space (Docker SDK) — public, read-only SPARQL endpoint for the Olympic KG.
# Free CPU-basic Space = 2 vCPU / 16 GB RAM (no credit card). The KG is loaded into TDB2 on
# startup from the gzipped dump baked into the Space repo (HF free disk is ephemeral, so we reload
# on each cold start — ~15-20s). Files live at the Space repo root (run stage.sh to copy them in).
FROM eclipse-temurin:21-jre

ARG FUSEKI_VERSION=6.1.0
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates gzip \
    && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL "https://archive.apache.org/dist/jena/binaries/apache-jena-fuseki-${FUSEKI_VERSION}.tar.gz" \
      | tar xz -C /opt && mv "/opt/apache-jena-fuseki-${FUSEKI_VERSION}" /opt/fuseki

# Data staged at the Space repo root by stage.sh
COPY olympics.nt.gz        /staging/olympics.nt.gz
COPY sameas.nt             /staging/sameas.nt
COPY olympics-ontology.ttl /staging/olympics-ontology.ttl
COPY entrypoint.sh         /entrypoint.sh
RUN chmod +x /entrypoint.sh && mkdir -p /tmp/fuseki && chmod 777 /tmp/fuseki

EXPOSE 3030
ENTRYPOINT ["/entrypoint.sh"]
