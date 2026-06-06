# Zenodo archival bundle (citable DOI)

Deposit the OlyGraph knowledge graph + ontology on [Zenodo](https://zenodo.org/) for a permanent, citable DOI
— a reproducibility anchor for the paper and a fallback if a live endpoint disappears.

## Files deposited
| File | What |
|---|---|
| `data/rdf/olympics.nt.gz` | the knowledge graph (~37 MB gzipped N-Triples, 3.36M triples) |
| `data/rdf/sameas.nt` | owl:sameAs links to Wikidata |
| `ontology/olympics-ontology.ttl` | the OWL ontology |
| `ontology/shapes.ttl` | SHACL shapes |

Metadata: [`zenodo-metadata.json`](zenodo-metadata.json).

## Option A — scripted (recommended)
```bash
# 1. Zenodo → Account → Applications → new personal token (scopes: deposit:write, deposit:actions)
export ZENODO_TOKEN=xxxxxxxx
# 2. ensure the KG is built: python src/etl/build_kg.py && python src/etl/entity_linking.py && gzip -kf data/rdf/olympics.nt
./.venv/bin/python zenodo/upload_zenodo.py            # creates a draft to review
./.venv/bin/python zenodo/upload_zenodo.py --publish  # or publish immediately (mints DOI)
#   tip: ZENODO_SANDBOX=1 to test against sandbox.zenodo.org first
```

## Option B — manual
Drag the four files into a new upload at zenodo.org, paste the description/keywords/license
(CC-BY-4.0) from `zenodo-metadata.json`, and Publish. Then add the DOI badge to the README and cite
it in the paper.
