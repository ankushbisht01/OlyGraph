# Deploy the Knowledge Graph as a public SPARQL endpoint (Docker + Fuseki)

Serves the 3.36M-triple KG **query-only** (no SPARQL Update) from Apache Jena Fuseki / TDB2. The KG
is loaded into a persistent volume on first start, so restarts are instant.

## 0. Prerequisites (build the data once)

The image stages `data/rdf/olympics.nt.gz`, `data/rdf/sameas.nt` and the ontology. Generate them:

```bash
./.venv/bin/python src/etl/build_kg.py            # -> data/rdf/olympics.nt
./.venv/bin/python src/etl/entity_linking.py      # -> data/rdf/sameas.nt
gzip -kf data/rdf/olympics.nt                     # -> data/rdf/olympics.nt.gz (~37 MB)
```

## 1. Run locally (smoke test)

```bash
docker compose -f deploy/docker-compose.yml up -d --build
# wait ~30s for the first-run load, then:
curl -s http://localhost:3030/olympics/sparql --data-urlencode \
  'query=SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }' -H 'Accept: text/csv'
```

Expect `3357726`. Endpoint: `http://localhost:3030/olympics/sparql`.

## 2. Deploy on Oracle Cloud **Always Free** (recommended — free forever, ample RAM)

Oracle's Always Free tier includes ARM Ampere A1 capacity (up to 4 OCPU / 24 GB RAM) — far more than
this needs.

1. Create an **Always Free** *Ampere (ARM)* Compute instance (Ubuntu 22.04). Add an ingress rule for
   **TCP 3030** (and 80/443 if you add TLS) in the subnet's security list.
2. SSH in, install Docker:
   ```bash
   sudo apt-get update && sudo apt-get install -y docker.io docker-compose-v2 git
   sudo usermod -aG docker $USER && newgrp docker
   ```
3. Clone the repo and stage the data (run step 0 there, or `scp` `data/rdf/olympics.nt.gz`,
   `data/rdf/sameas.nt`, `ontology/olympics-ontology.ttl` up).
4. `docker compose -f deploy/docker-compose.yml up -d --build`
5. Open `http://<instance-public-ip>:3030/olympics/sparql`. Also open Oracle's OS firewall:
   `sudo iptables -I INPUT -p tcp --dport 3030 -j ACCEPT` (or use `firewalld`).

## 3. Deploy on Fly.io (container PaaS alternative)

```bash
fly launch --no-deploy            # generates fly.toml; set internal_port = 3030
fly volumes create fuseki_db --size 2
# map the volume to /fuseki/db in fly.toml [mounts], then:
fly deploy
```

Fly gives you HTTPS automatically at `https://<app>.fly.dev/olympics/sparql`. (Render/Koyeb work
similarly; on tiny free instances prefer **Oxigraph** or **qEndpoint/HDT** for a smaller footprint.)

## 4. Put TLS + a friendly host in front (recommended for a public endpoint)

Run **Caddy** as a reverse proxy for automatic HTTPS:

```caddyfile
sparql.example.org {
    reverse_proxy localhost:3030
}
```

Then share `https://sparql.example.org/olympics/sparql`.

## Security / operations notes
- The endpoint is **query-only** (the entrypoint omits Fuseki's `--update`), so the public cannot
  modify the graph. To allow updates for yourself, run a second, firewalled instance with `--update`.
- Consider a reverse-proxy rate limit and a SPARQL query timeout (Fuseki: `--timeout 30000,60000`)
  to protect against expensive public queries.
- Rebuild after data changes: `docker compose ... build` then remove the `fuseki-db` volume to force
  a reload (`docker volume rm <project>_fuseki-db`).

## Also recommended
Publish the **ontology** as resolvable LOD — see [`DEPLOY-ontology.md`](DEPLOY-ontology.md) — and mint
a **Zenodo DOI** for `data/rdf/olympics.nt.gz` + the ontology for a citable, permanent snapshot.
