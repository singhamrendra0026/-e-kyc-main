# Backend Reference (Local Testing)

Last validated against source: 2026-04-20

Backend path:

- `ekyc_BE/ekyc_backend_pipeline`

## 1) Runtime Endpoint

- WebSocket endpoint for frontend: <ws://127.0.0.1:8765>

Primary WebSocket entrypoint:

- `websocket_server.py`

## 2) What This Backend Handles

- Chat-assisted workflow routing
- Face matching
- Signature verification
- Document fraud detection
- Anti-spoof/liveness

## 3) Runtime Prerequisites

Use one of:

- Docker Desktop (recommended)
- Python 3.11 or 3.12

Python 3.13 is not supported for this backend due to NumPy/OpenCV compatibility.

## 4) Start Backend

From repo root:

### Option A: Docker (recommended)

```powershell
Set-Location .\ekyc_BE\ekyc_backend_pipeline
docker build -t bluetick-kyc-backend-local:dev .
docker rm -f bluetick-kyc-backend-local 2>$null
docker run -d --name bluetick-kyc-backend-local -p 8765:8765 bluetick-kyc-backend-local:dev python websocket_server.py --host 0.0.0.0 --port 8765
```

### Option B: Native Python

```powershell
Set-Location .\ekyc_BE\ekyc_backend_pipeline
python run_backend_local.py --host 0.0.0.0 --port 8765
```

`run_backend_local.py` installs dependencies unless `--skip-install` is passed.

## 5) Local Validation Commands

From backend folder:

```powershell
python -m pytest -q
python websocket_test_client.py --test --port 8765
```

Important:

- `websocket_test_client.py` defaults to `--port 9000`.
- For this repo you must pass `--port 8765` unless backend is running on another port.

## 6) Test Data Locations

- `test_cases/id_data`
- `test_cases/signature`
- `test_cases/morph_doc_data`

## 7) Hybrid Fraud Detection Configuration (Optional)

Environment variables recognized by current backend include:

- `DOC_HYBRID_ENABLED`
- `DOC_DOMAIN_WEIGHT_VISUAL`
- `DOC_DOMAIN_WEIGHT_STRUCTURAL`
- `DOC_DOMAIN_WEIGHT_TEXTUAL`
- `DOC_DOMAIN_WEIGHT_BIOMETRIC`
- `DOC_HYBRID_INCONCLUSIVE_LOWER`
- `DOC_HYBRID_INCONCLUSIVE_UPPER`
- `DOC_STRUCTURAL_HIGH_RISK_THRESHOLD`
- `DOC_TEXTUAL_HIGH_RISK_THRESHOLD`
- `DOC_BIOMETRIC_LOW_QUALITY_THRESHOLD`
- `DOC_HYBRID_FALLBACK_MODE`
- `DOC_SVM_STRUCTURAL_MODEL`
- `DOC_RF_TEXTUAL_MODEL`
- `DOC_RF_BIOMETRIC_MODEL`
- `DOC_HYBRID_LOG_DOMAIN_SCORES`
- `DOC_HYBRID_LOG_FEATURE_VECTORS`

## 8) Optional Classifier Training

From backend folder:

```powershell
python functions/internal_functions/tools/train_domain_classifiers.py --data-dir test_cases/morph_doc_data --output-dir models
```

Expected artifacts:

- `models/svm_structural.pkl`
- `models/rf_textual.pkl`
- `models/rf_biometric.pkl`

## 9) Troubleshooting

### Docker engine/pipe errors

Start Docker Desktop and retry.

### Import errors for cv2/numpy

Use Python 3.11/3.12 or Docker runtime.

### Port 8765 already in use

Run backend on another host port and update frontend `VITE_WS_BASE_URL` accordingly.

### Handshake errors in logs

Non-WebSocket probes can trigger these messages. If smoke tests pass, runtime flow is healthy.

## 10) Stop Backend

Docker:

```powershell
docker rm -f bluetick-kyc-backend-local
```

Native mode:

- Ctrl+C in backend terminal
