#!/usr/bin/env bash
# Builds everything needed to run the app as one server: the API's packages and
# the page. Run from the repository root. Vercel does not use this (vercel.json).
set -euo pipefail

pip install -r backend/requirements.txt

# The page is built with its development tools (TypeScript, Vite).
npm ci --prefix frontend --include=dev
npm run build --prefix frontend

# Keep a compressed copy beside each file, so none is compressed per request.
python -m whitenoise.compress frontend/dist
