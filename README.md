# Signal Desk

Market-analysis app: FastAPI + Supabase Postgres backend, React + TypeScript frontend (Tailwind for styling,
Material UI icons), model training on a free Kaggle kernel that the app starts for you.
It **only analyses and notifies**. There is no order execution anywhere.

```
React (Vercel/Netlify) ──HTTPS──▶ FastAPI (Render) ──▶ Supabase Postgres
                                     │  ▲
        scheduler: scan candles,     │  │ results (single-use token)
        score, alert, track outcomes │  │
                                     ▼  │
                               Kaggle kernel (trains LightGBM, uploads model)
```

## How it works
1. **Train** (Models page → Start training). The backend pushes a private Kaggle kernel with the quant code
   embedded. The kernel downloads candles, builds scale-free features, labels every candle with a
   triple-barrier outcome (did the target come before the stop within 24 bars?), trains LightGBM for
   long and short, calibrates the probabilities (isotonic), and grades them on the **newest 15% of data
   it never saw**, after estimated costs. It posts the model back with a single-use token.
2. **Gate.** A side is switched on only if out-of-sample AUC ≥ 0.53, ≥ 50 trades, and net edge is above zero
   by ~1.64 standard errors. Failing models are stored but not activated.
3. **Scan.** Every minute the scheduler checks for a newly closed candle on each watched market, scores it,
   and creates a signal (entry, stop, target, probability, expected R) if the calibrated odds clear the
   model's bar. One open idea per market.
4. **Track.** Open signals are closed automatically at target / stop / expiry. The Track record page shows
   cumulative R and a calibration plot, which is the real test of whether the odds are honest.

## Accounts
Hard cap of 3: one built-in `guest` (read-only, one click) and two accounts created with the
`REGISTRATION_CODE`. Without that env var, registration is closed.

## Deploy (all free tiers)
### 1. Supabase
Create a project → Project Settings → Database → copy the **pooler** connection string into `DATABASE_URL`.
Tables are created automatically on first start.

### 2. Kaggle
- Verify your phone number on Kaggle (required for kernels with internet access).
- Account → Settings → API → *Create New Token* → put `username` and `key` into `KAGGLE_USERNAME` / `KAGGLE_KEY`.

### 3. Backend on Render
- New → Blueprint → point at this repo (`render.yaml`), or create a Docker web service with root `backend`.
- Set the env vars from `backend/.env.example`. `PUBLIC_BACKEND_URL` is the Render URL (Kaggle calls back to it).
- **Keep it awake:** free Render services sleep after ~15 min idle, which stops the scheduler. Create a free
  UptimeRobot monitor hitting `https://<your-backend>/api/health` every 5 minutes.
- Keep it at ONE instance / ONE worker (the scheduler lives in the process).

### 4. Frontend on Vercel or Netlify
Root `frontend`, build `npm run build`, output `dist`, env `VITE_API_URL=https://<your-backend>`.
Then add the frontend URL to the backend's `CORS_ORIGINS`.

## Local development
```bash
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
cp .env.example .env   # set ENVIRONMENT=development, DATABASE_URL, JWT_SECRET, REGISTRATION_CODE
uvicorn app.main:app --reload
cd ../frontend && npm install && cp .env.example .env && npm run dev
pytest backend/tests       # run from backend/
```

## Limits worth knowing
- Crypto spot only (Binance public market data; the app tries `data-api.binance.vision` first because
  `api.binance.com` is blocked from some regions).
- Tables are created with `create_all`; for schema changes later, add Alembic.
- Signals are generated at candle close. If the backend is asleep/down, those candles are skipped, not back-filled.
- Output is analysis, not financial advice.
