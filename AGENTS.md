---
description: Local testing repository instructions
globs: *
alwaysApply: true
---

# Local Testing Repository Notes

This repository is intended for local testing only.

## Scope

- Frontend local runtime: <http://localhost:5002>
- Backend local websocket runtime: <ws://127.0.0.1:8765>
- Local validation of face matching, signature verification, document fraud checks, anti-spoof, and chat

## Local-Only Rules

- Do not rely on hosted authentication or hosted backend services.
- Keep setup instructions runnable on a local machine.
- Prefer Docker backend runtime; fall back to Python 3.11/3.12 native runtime when Docker is unavailable.

## Canonical Setup And Demo Docs

- docs/README.md
- docs/LOCAL_SETUP_GUIDE.md
- docs/DEMO_GUIDE.md
- docs/FRONTEND_REFERENCE.md
- docs/BACKEND_REFERENCE.md

## Local Validation Gates

- Backend tests: python -m pytest -q
- WebSocket smoke test: python websocket_test_client.py --test --port 8765
- Frontend build check: npm run build
