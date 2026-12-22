#!/usr/bin/env bash
# Builds everything the hosted service needs: the API's packages and the page.
# Run from the repository root. The host runs it on every deploy (render.yaml).
set -euo pipefail

pip install -r backend/requirements.txt

# The page is built with its development tools (TypeScript, Vite).
npm ci --prefix frontend --include=dev
npm run build --prefix frontend

# Keep a compressed copy beside each file, so none is compressed per request.
python -m whitenoise.compress frontend/dist
