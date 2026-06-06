# Deploy the ontology as Linked Open Data (w3id.org + GitHub Pages)

Goal: make the permanent ontology IRI **`http://w3id.org/olympics/ontology`** resolve — HTML for
browsers, RDF (Turtle / RDF-XML / JSON-LD) for machines — so your `owl:sameAs`/term URIs are real LOD.

Two free pieces: **GitHub Pages** hosts the files; **w3id.org** does the content negotiation.

## 1. Generate the site (already done; re-run after ontology edits)

```bash
./.venv/bin/python src/build_ontology_docs.py
```

Produces in `docs/`: `index.html` (pyLODE docs), `olympics-ontology.ttl|.rdf|.jsonld`, `.nojekyll`.

## 2. Publish on GitHub Pages

1. Push this repo to GitHub (e.g. `ankushbisht83/olympic-knowledge-graph`).
2. Repo → **Settings → Pages → Build and deployment → Deploy from a branch**, branch `main`,
   folder **`/docs`**. Save.
3. After ~1 min your base URL is live, e.g.
   **`https://ankushbisht83.github.io/olympic-knowledge-graph`** — confirm `…/index.html` and
   `…/olympics-ontology.ttl` both load.

## 3. Register the w3id redirect (content negotiation)

1. Fork **https://github.com/perma-id/w3id.org**.
2. Add the folder **`olympics/`** containing the `.htaccess` from
   [`deploy/w3id/olympics/.htaccess`](w3id/olympics/.htaccess).
3. In that `.htaccess`, replace every **`PAGES_BASE`** with your Pages base URL from step 2
   (no trailing slash), e.g. `https://ankushbisht83.github.io/olympic-knowledge-graph`.
4. Open a PR to `perma-id/w3id.org`. Merges are usually quick. (Their CONTRIBUTING asks for a unique
   path prefix and no overlap — `olympics/` is free.)

## 4. Verify

```bash
curl -sIL -H "Accept: text/turtle" http://w3id.org/olympics/ontology   # -> 303 to the .ttl
curl -sIL -H "Accept: text/html"   http://w3id.org/olympics/ontology   # -> 303 to index.html
```

Both should `303 See Other` to the matching GitHub Pages file.

## Notes
- GitHub Pages itself can't do content negotiation (static host) — that's why the rules live in the
  w3id `.htaccess`. This is the standard academic pattern (WIDOCO/OnToology generate the same).
- Cite the resolvable IRI in the paper; optionally also mint a Zenodo DOI for the snapshot.
- The data/KG endpoint is deployed separately — see [`DEPLOY-kg.md`](DEPLOY-kg.md).
