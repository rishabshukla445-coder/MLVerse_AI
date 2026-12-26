# MLVerse AI

Interactive platform to learn, visualize, experiment with and build machine learning and AI models.
Full product specification: [MLVerse_AI_Kiro_Build_Specification.md](MLVerse_AI_Kiro_Build_Specification.md).

## What works now

| Area | Status |
|---|---|
| Learn | 6 sections, **all 82 topics have a lesson**: formulas (KaTeX), steps, worked example, Python code, mistakes, 6 interview questions and a 5-question MCQ quiz. 9 lessons were hand-written. The other 73 were drafted with the Groq model and are flagged **AI-drafted** in the app. They are checked for structure, valid LaTeX and valid Python syntax, not reviewed line by line. |
| Visualize | 4 step-by-step browser demos plus **22 algorithm explorers**. Each explorer fits a real scikit-learn model on the backend whenever you change a control: decision regions for 8 classifiers, fitted curves for 7 regressors, clusters for 4 clustering methods, and 2D projections for PCA, LDA and t-SNE. Lessons embed the matching explorer. |
| Practice Lab | Real training on the backend: sample data or CSV upload, preprocessing, 14 algorithms, metrics, confusion matrix, feature importance, prediction form, JSON export, **hyperparameter search** (grid or random, cross-validated on the training split only) and **model download** (`.joblib`). |
| Quizzes | MCQs with explanations inside every lesson, plus a mixed **Practice quiz** under Interview Prep. |
| Accounts | Email and password sign-up and sign-in (scrypt hashes, JWT bearer tokens). Lesson progress and best quiz scores sync to the account. Guests keep working with browser storage. |
| Compare, Interview Prep, AI Tutor, Progress | As before. |

Limits to know about:
- Datasets and experiments are kept in server memory (lost on restart). Accounts store progress and quiz scores, not experiments.
- The sign-in token is stored in browser local storage. For production, consider httpOnly cookies and email verification.
- XGBoost is not installed. The XGBoost lesson uses scikit-learn gradient boosting in its explorer.
- Lesson "images" are the live explorers and charts. There are no static illustrations yet.

To redraft lessons: `cd backend; uv run python scripts/generate_lessons.py --only <slug> --force` (needs `GROQ_API_KEY`).
## Requirements

- Python 3.11+ and [uv](https://docs.astral.sh/uv/)
- Node.js 20+ and npm

## Run locally

Quick start on Windows: `./scripts/dev.ps1` opens both servers in separate windows.


Backend (http://localhost:8000, docs at `/docs`):

```powershell
cd backend
uv sync
uv run uvicorn app.main:app --reload
```

Without uv, use pip and the exported requirements file:

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt          # app
pip install -r requirements-dev.txt      # tests and lint (optional)
uvicorn app.main:app --reload
```

`requirements.txt` is generated from `uv.lock`. After changing dependencies, regenerate it:
`uv export --no-hashes --no-dev --no-emit-project -o requirements.txt` (and `--only-dev` for `requirements-dev.txt`).

On startup the backend applies migrations and seeds the syllabus into a local SQLite file
(`backend/mlverse.db`). No database install is needed.

Frontend (http://localhost:3000):

```powershell
cd frontend
copy .env.example .env.local
npm install
npm run dev
```

## Configuration

Copy `.env.example` to `.env` (repo root or `backend/`). `.env` is git-ignored. Key settings:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Empty = local SQLite. Use a PostgreSQL URL for deployment. |
| `CORS_ORIGINS` | Comma-separated frontend origins. |
| `GROQ_API_KEY` | Optional. Backend only, never sent to the browser. |
| `SECRET_KEY` | Required when `APP_ENV=production`. |
| `NEXT_PUBLIC_API_BASE_URL` | Frontend setting (`frontend/.env.local`). |

## Security: CAPTCHA (anti-bot)

CAPTCHA is enforced on register, on login after repeated failures, and on tutor chat after heavy use or a guardrail violation. Cloudflare Turnstile is the default provider. Settings live in `.env.example`; real values go only in your untracked `.env` or the host's secret store.

| Variable | Purpose |
|---|---|
| `CAPTCHA_ENABLED` | Turns enforcement on. Must be true with real keys when `APP_ENV=production`. |
| `CAPTCHA_PROVIDER` | `turnstile` (default) or `hcaptcha`. |
| `CAPTCHA_SITE_KEY` | Public widget key. The only CAPTCHA value the frontend receives. |
| `CAPTCHA_SECRET_KEY` | Server-side verification secret. Never sent to the browser or logged. |
| `CAPTCHA_VERIFY_URL` | Provider verify endpoint override. Empty uses the provider default. |
| `CAPTCHA_VERIFY_TIMEOUT` | Seconds to wait for the provider. On timeout the action is refused with 503 (fail closed). |
| `CAPTCHA_LOGIN_FAILURE_THRESHOLD` | Failed logins before a login needs a CAPTCHA. |
| `TUTOR_CAPTCHA_SOFT_THRESHOLD` | Tutor requests in the window before a CAPTCHA is required. |
| `TUTOR_CAPTCHA_WINDOW_SECONDS` | Window for the tutor request count and violation check. |
| `CAPTCHA_VERIFIED_TTL` | Seconds a signed "verified" status lets the tutor skip re-solving. |

Automated tests use `FakeVerifier` and never touch the network. Do not point tests at Cloudflare.

### Turnstile test keys (manual and integration checks only)

These are Cloudflare's public test values. They are not secrets, and they must never be used in production.

| Site key | Behavior |
|---|---|
| `1x00000000000000000000AA` | Always passes |
| `2x00000000000000000000AB` | Always blocks |
| `3x00000000000000000000FF` | Forces an interactive challenge |

| Secret key | Behavior |
|---|---|
| `1x0000000000000000000000000000000AA` | Always passes |
| `2x0000000000000000000000000000000AA` | Always fails |
| `3x0000000000000000000000000000000AA` | Token already spent |

Pair a site key with a secret key in your local `.env` (`CAPTCHA_SITE_KEY`, `CAPTCHA_SECRET_KEY`) and set `CAPTCHA_ENABLED=true`. Remove them before deploying.

### Frontend CSP origins

The Turnstile widget loads a script and renders in an iframe, so a frontend Content Security Policy must allow Cloudflare:

- `script-src https://challenges.cloudflare.com`
- `frame-src https://challenges.cloudflare.com`
- `connect-src` the API origin (the origin of `NEXT_PUBLIC_API_BASE_URL`)

`frontend/next.config.ts` sets no response headers today, so the frontend sends no CSP and nothing is blocked. If you add one, merge these origins into it. Next.js generates per-request nonces in Proxy, which requires dynamic rendering; see `frontend/node_modules/next/dist/docs/app/guides/content-security-policy.md`. With a nonce and `'strict-dynamic'`, the Turnstile script must be loaded with that nonce.

The API keeps its own strict policy, `default-src 'none'; frame-ancestors 'none'`. It serves JSON only, so it needs no CAPTCHA origins.

### hCaptcha alternative

Set `CAPTCHA_PROVIDER=hcaptcha`, `CAPTCHA_SITE_KEY` and `CAPTCHA_SECRET_KEY` to your hCaptcha values, and set `CAPTCHA_VERIFY_URL` to hCaptcha's verify endpoint if the default is not what you want. Change the frontend CSP to allow hCaptcha's script and frame origins (see hCaptcha's documentation, typically `https://hcaptcha.com` and `https://*.hcaptcha.com`) instead of the Cloudflare ones.

## Tests

```powershell
cd backend; uv run pytest; uv run ruff check app tests
cd ../frontend; npm run lint; npm run build
```

## Deployment (planned for milestone 8)

- Frontend: Vercel, root directory `frontend`, set `NEXT_PUBLIC_API_BASE_URL`.
- Backend: Render (Docker, root `backend`) with a hosted PostgreSQL such as Neon or Render Postgres.
  Set `APP_ENV=production`, `DATABASE_URL`, `SECRET_KEY`, `CORS_ORIGINS` (your Vercel URL), and optionally `GROQ_API_KEY`.

## Notes

- Python 3.11 is the minimum so the project runs on machines without 3.12.
- On networks that intercept TLS, `uv` may need `--system-certs`.
