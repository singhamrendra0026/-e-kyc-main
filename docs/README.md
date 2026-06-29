# bluetick-kyc Local Testing Docs

This repository is for local testing only.

Local runtime targets:

- Frontend: <http://localhost:5002>
- Backend WebSocket: <ws://127.0.0.1:8765>

## Start Here

1. `LOCAL_SETUP_GUIDE.md` for end-to-end local setup and validation.
2. `DEMO_GUIDE.md` for the manual demo and test flow.
3. `FRONTEND_REFERENCE.md` for frontend runtime and environment behavior.
4. `BACKEND_REFERENCE.md` for backend runtime, smoke tests, and hybrid settings.

## Local Validation Gates

Run from repo root unless otherwise noted.

Backend tests:

```powershell
Set-Location .\ekyc_BE\ekyc_backend_pipeline
python -m pytest -q
```

WebSocket smoke test:

```powershell
Set-Location .\ekyc_BE\ekyc_backend_pipeline
python websocket_test_client.py --test --port 8765
```

Frontend build check:

```powershell
Set-Location .\eKyc_FE
npm run build
```

## Scope Rules

- Do not rely on hosted authentication.
- Do not rely on hosted backend services.
- Prefer Docker for backend local runtime.
- Use Python 3.11/3.12 native runtime only when Docker is unavailable.
