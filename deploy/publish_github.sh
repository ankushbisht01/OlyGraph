#!/usr/bin/env bash
# Publish this repo to GitHub, enable GitHub Pages on /docs, and fill the w3id .htaccess with the
# resulting Pages URL. One-time prerequisite (interactive):  gh auth login
#
# Usage:  bash deploy/publish_github.sh [repo-name]      (default: olympic-knowledge-graph)
set -euo pipefail

REPO_NAME="${1:-olympic-knowledge-graph}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"

gh auth status >/dev/null 2>&1 || { echo "Run 'gh auth login' first, then re-run."; exit 1; }
USER="$(gh api user -q .login)"
echo "GitHub user: $USER   repo: $REPO_NAME"

# 1. create the repo and push (or just push if it already exists)
if gh repo view "$USER/$REPO_NAME" >/dev/null 2>&1; then
  git push -u origin main
else
  gh repo create "$USER/$REPO_NAME" --public --source=. --remote=origin --push \
    --description "Olympic knowledge graph + ontology (Linked Open Data) for KG-enhanced RAG"
fi

# 2. enable GitHub Pages from the /docs folder on main
gh api -X POST "repos/$USER/$REPO_NAME/pages" \
  -f "source[branch]=main" -f "source[path]=/docs" >/dev/null 2>&1 \
  || gh api -X PUT "repos/$USER/$REPO_NAME/pages" \
       -f "source[branch]=main" -f "source[path]=/docs" >/dev/null 2>&1 || true

PAGES="https://$USER.github.io/$REPO_NAME"
echo "GitHub Pages base: $PAGES  (live in ~1 min)"

# 3. wire the w3id content-negotiation file to the real Pages URL and push it
sed -i '' "s#PAGES_BASE#$PAGES#g" deploy/w3id/olympics/.htaccess
git add deploy/w3id/olympics/.htaccess
git commit -m "Wire w3id .htaccess to GitHub Pages URL" >/dev/null 2>&1 || true
git push origin main >/dev/null 2>&1 || true

cat <<EOF

Done. Verify Pages: open $PAGES  (and $PAGES/olympics-ontology.ttl)

Last step — the w3id PR (makes http://w3id.org/olympics/ontology resolve):
  gh repo fork perma-id/w3id.org --clone=true
  mkdir -p w3id.org/olympics && cp deploy/w3id/olympics/.htaccess w3id.org/olympics/.htaccess
  cd w3id.org && git checkout -b add-olympics \\
    && git add olympics/.htaccess && git commit -m "Add /olympics ontology redirect" \\
    && gh pr create --repo perma-id/w3id.org --fill
EOF
