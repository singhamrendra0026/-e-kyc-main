# Frontend Reference (Local Testing)

Last validated against source: 2026-04-20

Frontend path:

- `eKyc_FE`

## 1) Runtime Behavior

- Dev server host: `0.0.0.0` (`host: true`)
- Dev server port: `5002`
- Primary local URL: <http://localhost:5002>

## 2) WebSocket Endpoint Resolution

The frontend WebSocket URL is built in `src/services/chatService.ts` from:

1. `VITE_WS_BASE_URL` (if provided)
2. `src/config/config.dev.ts` `apiBaseUrl` (currently `http://127.0.0.1:8765`)
3. Fallback `127.0.0.1:8765` if neither is available

Protocol selection behavior:

- `VITE_WS_SECURE_MODE=secure` forces `wss://`
- `VITE_WS_SECURE_MODE=insecure` forces `ws://`
- `VITE_WS_SECURE_MODE=auto` picks `wss://` if page or base is secure, otherwise `ws://`

For local HTTP development, keep mode at `auto` or `insecure`.

## 3) Authentication Mode

Auth is local-only in `src/services/authService.ts`.

- Session storage key: `ekyc_local_session`
- Login validation:
  - valid email format
  - password length >= 6
- Register validation:
  - valid email format
  - password length >= 6
  - username length >= 3
- OAuth sign-in: disabled (throws local mode error)
- Password reset by code: disabled (throws local mode error)

No hosted auth dependency is required for local testing.

## 4) Optional `.env.local`

Create `eKyc_FE/.env.local` only if you need to override defaults:

```env
VITE_WS_BASE_URL=http://127.0.0.1:8765
VITE_WS_SECURE_MODE=auto
```

Accepted `VITE_WS_SECURE_MODE` values:

- `auto`
- `secure`
- `insecure`

Restart `npm run dev` after changes.

## 5) Frontend Commands

From repo root:

```powershell
Set-Location .\eKyc_FE
npm install
npm run dev
```

Validation commands:

```powershell
Set-Location .\eKyc_FE
npm run build
npm run lint
```

## 6) Common Local Issues

### Frontend loads but no backend responses

1. Confirm backend is running on port 8765.
2. Confirm app is served from <http://localhost:5002>.
3. Confirm secure mode is not forcing `wss://` against a plain local backend.

### Redirect loop to login

Clear localStorage key `ekyc_local_session` and retry login.

### Running npm from repo root fails

Either `Set-Location .\eKyc_FE` first, or run:

```powershell
npm --prefix .\eKyc_FE run dev
```
