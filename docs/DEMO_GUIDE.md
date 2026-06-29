# bluetick-kyc Local Demo Guide

Last validated against source: 2026-04-20

Use this guide for a complete local demo of the current codebase.

## 1) Demo Goals

Demonstrate these local capabilities:

- Chat assistant over WebSocket
- Face matching
- Signature verification
- Document fraud detection
- Anti-spoof and liveness

## 2) Runtime Topology

- Frontend: <http://localhost:5002>
- Backend WebSocket: <ws://127.0.0.1:8765>
- Auth mode: localStorage session in frontend (no hosted auth service)

## 3) Pre-Demo Checklist

1. Backend is running on port 8765.
2. Frontend is running on port 5002.
3. Browser opens <http://localhost:5002>.
4. Camera permission is available if demo includes anti-spoof.

Sample files are available under:

- `ekyc_BE/ekyc_backend_pipeline/test_cases`

Optional quick pre-flight:

```powershell
Test-NetConnection -ComputerName 127.0.0.1 -Port 8765
(Invoke-WebRequest -Uri http://localhost:5002 -UseBasicParsing).StatusCode
```

## 4) Access and Navigation

1. Open <http://localhost:5002>.
2. Complete the local sign-in form.
3. Confirm you are redirected to the dashboard or main work area.

## 5) Suggested Demo Sequence (6 to 10 minutes)

### 5.1 Assistant Capability

Prompt:

- `What can you help me with?`

Expected:

- Assistant describes available verification workflows.

### 5.2 Face Matching

Positive sample:

- ID: `ekyc_BE/ekyc_backend_pipeline/test_cases/id_data/id/168917.jpg`
- Selfie: `ekyc_BE/ekyc_backend_pipeline/test_cases/id_data/faces/168917.jpg`

Negative sample:

- ID: `ekyc_BE/ekyc_backend_pipeline/test_cases/id_data/id/168917.jpg`
- Selfie: `ekyc_BE/ekyc_backend_pipeline/test_cases/id_data/faces/235012.jpg`

Expected:

- Response includes a match or mismatch style outcome with confidence context.

### 5.3 Signature Verification

Positive sample:

- Reference: `ekyc_BE/ekyc_backend_pipeline/test_cases/signature/real/01_049.png`
- Query: `ekyc_BE/ekyc_backend_pipeline/test_cases/signature/real/01_050.png`

Negative sample:

- Reference: `ekyc_BE/ekyc_backend_pipeline/test_cases/signature/real/01_049.png`
- Query: `ekyc_BE/ekyc_backend_pipeline/test_cases/signature/fake/01_0101066.PNG`

Expected:

- Response includes similarity decision and explanation.

### 5.4 Document Fraud Detection

Positive sample:

- `ekyc_BE/ekyc_backend_pipeline/test_cases/morph_doc_data/not-fraud/14.png`

Negative sample:

- `ekyc_BE/ekyc_backend_pipeline/test_cases/morph_doc_data/fraud/14.png`

Expected:

- Response indicates likely authentic vs suspicious or tampered.

### 5.5 Anti-Spoof and Liveness

1. Select anti-spoof and liveness workflow.
2. Start liveness.
3. Allow browser camera permission.
4. Perform requested movement and blink prompts.

Expected:

- PASS or FAIL style liveness summary.

## 6) Recommended Automated Checks Before Demo

```powershell
Set-Location .\ekyc_BE\ekyc_backend_pipeline
python -m pytest -q
python websocket_test_client.py --test --port 8765

Set-Location ..\..\eKyc_FE
npm run build
```

## 7) Cleanup

Docker backend cleanup:

```powershell
docker rm -f bluetick-kyc-backend-local
```

Stop frontend and native backend with Ctrl+C.

## 8) Related Docs

- `LOCAL_SETUP_GUIDE.md`
- `FRONTEND_REFERENCE.md`
- `BACKEND_REFERENCE.md`
