# Local Setup Guide (Frontend + Backend)

Last validated against source: 2026-04-20

This is the canonical local setup guide for this repository.

Local endpoints:

- Frontend: <http://localhost:5002>
- Backend WebSocket: <ws://127.0.0.1:8765>

## 1) Prerequisites

Required:

- Node.js 20+
- npm 10+

Backend runtime (choose one):

- Docker Desktop (recommended)
- Python 3.11 or 3.12 (native fallback)

Important:

- Python 3.13 is not supported for this backend because of NumPy/OpenCV compatibility.
- Keep frontend on HTTP in local dev (do not force HTTPS), otherwise browser policy can force `wss://`.

## 2) Start Backend

Open a terminal at repository root.

### Option A: Docker (recommended)

```powershell
Set-Location .\ekyc_BE\ekyc_backend_pipeline

docker build -t bluetick-kyc-backend-local:dev .
docker rm -f bluetick-kyc-backend-local 2>$null
docker run -d --name bluetick-kyc-backend-local -p 8765:8765 bluetick-kyc-backend-local:dev python websocket_server.py --host 0.0.0.0 --port 8765
```

Health check:

```powershell
docker ps --filter "name=bluetick-kyc-backend-local"
```

### Option B: Native Python

```powershell
Set-Location .\ekyc_BE\ekyc_backend_pipeline

python run_backend_local.py --host 0.0.0.0 --port 8765
```

If needed on Windows:

```powershell
py -3.12 run_backend_local.py --host 0.0.0.0 --port 8765
```

Notes:

- `run_backend_local.py` installs dependencies from `requirements.txt` unless `--skip-install` is used.
- Keep this terminal open while testing.

## 3) Start Frontend

Open a second terminal at repository root:

```powershell
Set-Location .\eKyc_FE
npm install
npm run dev
```

Open:

- <http://localhost:5002>

## 4) Confirm Both Services

In any PowerShell terminal:

```powershell
Test-NetConnection -ComputerName 127.0.0.1 -Port 8765
(Invoke-WebRequest -Uri http://localhost:5002 -UseBasicParsing).StatusCode
```

Expected:

- Backend port test succeeds.
- Frontend returns HTTP 200.

## 5) Local Authentication Behavior

Current frontend auth is localStorage-based (no hosted auth dependency).

- Login: valid email format and password length >= 6
- Register: username length >= 3, valid email, password length >= 6
- OAuth sign-in: disabled in local mode
- Password reset by code: disabled in local mode

## 6) Manual Local Verification Flow

Open <http://localhost:5002> and test:

1. Chat assistant
2. Face matching
3. Signature verification
4. Document fraud detection
5. Anti-spoof and liveness

Sample files:

- `ekyc_BE/ekyc_backend_pipeline/test_cases/id_data`
- `ekyc_BE/ekyc_backend_pipeline/test_cases/signature`
- `ekyc_BE/ekyc_backend_pipeline/test_cases/morph_doc_data`

## 7) Automated Local Validation

Backend tests:

```powershell
Set-Location .\ekyc_BE\ekyc_backend_pipeline
python -m pytest -q
```

Backend WebSocket smoke test:

```powershell
Set-Location .\ekyc_BE\ekyc_backend_pipeline
python websocket_test_client.py --test --port 8765
```

Frontend build check:

```powershell
Set-Location .\eKyc_FE
npm run build
```

Optional frontend lint check:

```powershell
Set-Location .\eKyc_FE
npm run lint
```

## 8) Optional Frontend Overrides

By default, frontend reads `src/config/config.dev.ts` and targets `127.0.0.1:8765`.

Optional `.env.local` in `eKyc_FE`:

```env
VITE_WS_BASE_URL=http://127.0.0.1:8765
VITE_WS_SECURE_MODE=auto
```

`VITE_WS_SECURE_MODE` values:

- `auto`
- `secure`
- `insecure`

Restart `npm run dev` after env changes.

## 9) Stop Services

Frontend:

- Ctrl+C in frontend terminal

Backend (Docker):

```powershell
docker rm -f bluetick-kyc-backend-local
```

Backend (native Python):

- Ctrl+C in backend terminal

## 10) Troubleshooting

### Docker command fails with Docker engine pipe errors

Start Docker Desktop and retry.

### Backend fails on Python with NumPy and OpenCV issues

Use Python 3.11 or 3.12, or use Docker Option A.

### Frontend loads but chat does not connect

Checklist:

1. Backend is running on port 8765.
2. Frontend is on <http://localhost:5002>.
3. `VITE_WS_SECURE_MODE` is not forcing secure mode against a plain `ws://` backend.
4. Local firewall allows port 8765.

### Smoke test fails without `--port 8765`

`websocket_test_client.py` defaults to port 9000. Always pass `--port 8765` for this repo.

### `opening handshake failed` appears in backend logs

This can occur when non-WebSocket probes hit the port. If the smoke test passes, runtime WebSocket flow is healthy.
