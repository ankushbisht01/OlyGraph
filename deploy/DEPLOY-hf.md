# Deploy on Hugging Face — free, no credit card (Zenodo/Oracle alternative)

One free HF account covers both needs:
- **Space (Docker)** → a public live **SPARQL endpoint** (replaces Oracle/Fly).
- **Dataset** → an archival copy of the RDF dump, with an optional **DOI** (replaces Zenodo).

Free CPU Spaces give **2 vCPU / 16 GB RAM** (plenty for Fuseki) and need **no payment card**. They
sleep after 48 h idle and wake on the next request.

## A. Live SPARQL endpoint (Docker Space)

```bash
# 0. one-time: pip install huggingface_hub ; huggingface-cli login   (token from hf.co/settings/tokens)

# 1. build + stage the data into the Space folder
./.venv/bin/python src/etl/build_kg.py            # if not already built
./.venv/bin/python src/etl/entity_linking.py
gzip -kf data/rdf/olympics.nt
bash deploy/hf-space/stage.sh                     # copies olympics.nt.gz, sameas.nt, ontology in

# 2. create the Space and push the deploy/hf-space/ folder to it
huggingface-cli repo create olympic-kg-sparql --type space --space_sdk docker -y
git clone https://huggingface.co/spaces/<your-username>/olympic-kg-sparql /tmp/olympic-space
cp deploy/hf-space/{Dockerfile,entrypoint.sh,README.md,.gitattributes,olympics.nt.gz,sameas.nt,olympics-ontology.ttl} /tmp/olympic-space/
cd /tmp/olympic-space && git lfs install && git add -A && git commit -m "Olympic KG Fuseki endpoint" && git push
```

HF builds the image and serves at:
`https://<your-username>-olympic-kg-sparql.hf.space/olympics/sparql`
(the Space page shows build logs; first start loads the KG in ~15-20 s).

## B. Archival dump + DOI (Dataset — Zenodo replacement)

```bash
huggingface-cli repo create olympic-kg --type dataset -y
huggingface-cli upload <your-username>/olympic-kg data/rdf/olympics.nt.gz --repo-type dataset
huggingface-cli upload <your-username>/olympic-kg ontology/olympics-ontology.ttl --repo-type dataset
huggingface-cli upload <your-username>/olympic-kg ontology/shapes.ttl --repo-type dataset
```

Then on the dataset page → **Settings → "Generate DOI"** to mint a citable DOI for the paper.

## Notes
- The Space endpoint is **query-only** (no SPARQL Update) — safe to expose publicly.
- Storage on free Spaces is ephemeral, so the container reloads the KG from `olympics.nt.gz` on each
  cold start; nothing else is needed.
- Your **local** Fuseki remains the source of truth for the RAG experiments; this hosting is for
  public access and reproducibility.
