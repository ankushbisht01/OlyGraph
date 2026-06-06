---
title: Olympic KG SPARQL Endpoint
emoji: 🏅
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 3030
pinned: false
license: cc-by-4.0
---

# Olympic Knowledge Graph — public SPARQL endpoint

A read-only Apache Jena Fuseki endpoint over a ~3.36M-triple Olympic knowledge graph (Olympedia data,
linked to Wikidata), governed by the [Olympic Games Ontology](http://w3id.org/olympics/ontology).

- **SPARQL endpoint:** `https://<your-username>-<space-name>.hf.space/olympics/sparql`
- **Query UI:** open the Space URL and use Fuseki's interface.

Example query — top countries by all-time gold medals:

```sparql
PREFIX oly: <http://w3id.org/olympics/ontology#>
SELECT ?code (COUNT(?p) AS ?golds) WHERE {
  ?p oly:wonMedal oly:GoldMedal ; oly:participationNOC ?n . ?n oly:nocCode ?code
} GROUP BY ?code ORDER BY DESC(?golds) LIMIT 10
```

The graph is rebuilt into TDB2 on each cold start from the bundled `olympics.nt.gz`. Free CPU Spaces
sleep after 48h of inactivity and wake on the next request.
