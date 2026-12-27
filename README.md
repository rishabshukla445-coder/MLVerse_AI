<h1 align="center">ðŸš€ MLVerse AI</h1>

<p align="center"><b>Your Universe of Artificial Intelligence</b><br>Learn. Visualize. Experiment. Build.</p>

<p align="center">
  <a href="https://ml-verse-ai.vercel.app/"><img src="https://img.shields.io/badge/ðŸš€_Open_Live_App-MLVerse_AI-6C7CFF?style=for-the-badge" alt="Open MLVerse AI"></a>
  <img src="https://img.shields.io/badge/Frontend-Vercel-black?style=for-the-badge&logo=vercel" alt="Frontend hosted on Vercel">
  <img src="https://img.shields.io/badge/Backend-Render-46E3B7?style=for-the-badge&logo=render" alt="Backend hosted on Render">
  <img src="https://img.shields.io/badge/Database-Neon_PostgreSQL-00E599?style=for-the-badge" alt="Database on Neon PostgreSQL">
  <img src="https://img.shields.io/badge/AI_Tutor-Available-7B61FF?style=for-the-badge" alt="AI Tutor">
</p>

MLVerse AI is an interactive learning and practice platform for aspiring AI/ML engineers. It brings machine learning
lessons, math, Python code, algorithm visualizations, hands-on model training, interview preparation and an AI Tutor
together in one place.

> **Try the live application:** <https://ml-verse-ai.vercel.app/>

---

## âš ï¸ First visit? Please read this

The backend runs on the **Render free tier**. It spins down after about 15 minutes without traffic, so the first request
after an idle period can take up to a minute or two while it starts.

- â³ Give it 1 to 2 minutes on the first visit, then refresh if a page does not respond.
- âœ… Once the backend is awake, everything responds normally.
- This is a free-tier hosting delay. It does not mean the app is broken.

---

## ðŸ–¥ï¸ Explore MLVerse AI

### Dashboard
Quick access to lessons, visualizations, experiments, interview prep and your progress.

![MLVerse AI Dashboard](assets/screenshots/dashboard.webp)

### Visualize
Step-by-step browser demos and 22 algorithm explorers that fit real scikit-learn models.

![Visualize page](assets/screenshots/visualize.png)

### Interactive demo: Linear Regression
Drag points and watch the least-squares line, residuals and RÂ² update.

![Linear Regression demo](assets/screenshots/visualize-linear-regression.png)

### AI Tutor
Ask AI/ML questions and get Markdown answers with tables, formulas and code.

![AI Tutor](assets/screenshots/ai-tutor.png)

### Settings
Preferences and account access.

![Settings](assets/screenshots/settings.webp)

---

## âœ¨ Features

| Area | What you can do |
|---|---|
| **Learn** | 6 sections and **82 lessons**: formulas (KaTeX), steps, a worked example, Python code, common mistakes, 6 interview questions and a 5-question quiz per lesson. 9 lessons were hand-written. The other 73 were drafted with the Groq model and are flagged **AI-drafted** in the app. |
| **Visualize** | 4 browser demos plus **22 algorithm explorers**. Each explorer fits a real scikit-learn model on the backend when you change a control: decision regions for 8 classifiers, fitted curves for 7 regressors, clusters for 4 clustering methods, and 2D projections for PCA, LDA and t-SNE. Lessons embed the matching explorer. |
| **Practice Lab** | Real training on the backend: sample data or CSV upload, preprocessing, 14 algorithms, metrics, confusion matrix, feature importance, prediction form, JSON export, **hyperparameter search** (grid or random, cross-validated on the training split only) and **model download** (`.joblib`). |
| **Compare Models** | Select two or more of your experiments on the same dataset and compare them in a ranked metric table. Experiments are private to you (or your browser, as a guest). |
| **Interview Prep** | 475 questions with filters, plus a mixed MCQ practice quiz. |
| **AI Tutor** | Markdown answers with topic context from lessons. It stays on ML, DL, AI, Data Science, Python and geospatial topics, and refuses unsafe or off-topic requests. |
| **My Progress** | Lesson completion and best quiz scores. |
| **Accounts** | Email and password sign-up and sign-in (scrypt hashes, JWT tokens). Progress and best quiz scores sync across devices. Guests keep working with browser storage and their progress merges into the account on sign-in. Passwords need at least 10 characters with a letter and a digit. |

### ðŸ¤– AI Tutor
The tutor is a learning companion. AI-generated answers can contain mistakes. Verify important details against the lessons,
official documentation and your own experiments.

---

## ðŸ§­ Learning topics

- **Machine Learning:** regression, classification, clustering, dimensionality reduction, ensembles and model selection.
- **Deep Learning:** neural network foundations and modern architectures.
- **NLP:** tokenization, embeddings and sequence models.
- **Transformers:** attention and the architecture behind modern language models.
- **Generative AI:** LLM foundations, prompting, retrieval and safety.
- **Agentic AI:** agents, tools, planning, memory and guardrails.

---

## ðŸ§° Technology stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS v4 |
| Backend | Python 3.11+, FastAPI, Pydantic, SQLAlchemy 2, Alembic |
| Machine learning | scikit-learn, pandas, NumPy |
| Math and Markdown | KaTeX, react-markdown |
| AI integration | Groq API (optional, backend only) |
| Authentication | JWT, scrypt password hashing |
| Anti-bot | Cloudflare Turnstile (hCaptcha supported) |
| Database | SQLite locally, PostgreSQL (Neon) in production |
| Hosting | Vercel (frontend), Render (backend, Docker), Neon (database) |
| CI | GitHub Actions: ruff, pytest, pip-audit, eslint, tsc, vitest, npm audit, build |

### Architecture

```text
Browser â”€â”€â–º Vercel (Next.js frontend)
               â”‚  NEXT_PUBLIC_API_BASE_URL
               â–¼
          Render (FastAPI, Docker)
            â”‚        â”‚         â””â”€â”€â–º Groq API (AI Tutor, optional)
            â”‚        â””â”€â”€â–º Cloudflare Turnstile (CAPTCHA verify)
            â–¼
        Neon PostgreSQL (lessons, accounts, progress, rate limits)

  Datasets and experiments live in backend memory (not in the database).
```

---

## ðŸš€ Run locally

### Requirements
- Python 3.11+ and [uv](https://docs.astral.sh/uv/)
- Node.js 20+ and npm

### 1. Clone

```bash
git clone https://github.com/rishabshukla445-coder/MLVerse_AI.git
cd MLVerse_AI
```

### 2. Backend (<http://localhost:8000>, API docs at `/docs`)

```powershell
cd backend
uv sync
uv run uvicorn app.main:app --reload
```

Without uv, use pip:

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

On startup the backend applies migrations and seeds the syllabus into a local SQLite file (`backend/mlverse.db`).
No database install is needed.

### 3. Frontend (<http://localhost:3000>)

Open a second terminal:

```powershell
cd frontend
copy .env.example .env.local
npm install
npm run dev
```

### Quick start on Windows
`./scripts/dev.ps1` opens both servers in separate windows.

### Local notes
- Locally `CAPTCHA_ENABLED=false` by default, so no CAPTCHA keys are needed.
- The AI Tutor needs `GROQ_API_KEY` in `.env`. Everything else works without it.
- On networks that intercept TLS, `uv` may need `--system-certs`.

---

## â˜ï¸ Deploy (Vercel + Render + Neon)

Do these in order. Each step needs a value from the one before.

### 1. Neon (database)
1. Create a project at [neon.tech](https://neon.tech).
2. Copy the connection string, for example `postgresql://user:pass@ep-xxx.neon.tech/neondb?sslmode=require`.
3. Keep the `?sslmode=require` part. The backend selects the psycopg driver itself.
4. If migrations fail on startup with the pooled string (`-pooler` in the host), use the direct string instead.

### 2. Cloudflare Turnstile (CAPTCHA)
Production refuses to start without CAPTCHA keys.
1. In the Cloudflare dashboard open **Turnstile** and add a widget (Managed mode).
2. Add your Vercel hostname to the widget.
3. Copy the **Site Key** and **Secret Key**.

### 3. Render (backend)
1. **New** â†’ **Web Service**, connect the GitHub repo.
2. **Language:** Docker. **Root Directory:** `backend`. **Region:** the same as your Neon database. **Instances:** 1.
3. **Health Check Path:** `/api/v1/health` (exactly, with no trailing dot).
4. Leave **Docker Command** and **Pre-Deploy Command** empty. The app runs migrations itself on startup.
5. Add the environment variables below, then deploy.

| Key | Value |
|---|---|
| `APP_ENV` | `production` |
| `DATABASE_URL` | the Neon connection string |
| `SECRET_KEY` | 32+ random characters: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `CORS_ORIGINS` | your Vercel URL, with no trailing slash |
| `RATE_LIMIT_BACKEND` | `database` |
| `AUTO_MIGRATE` | `true` |
| `CAPTCHA_ENABLED` | `true` |
| `CAPTCHA_PROVIDER` | `turnstile` |
| `CAPTCHA_SITE_KEY` | Turnstile site key |
| `CAPTCHA_SECRET_KEY` | Turnstile secret key |
| `TRUSTED_PROXIES` | `10.0.0.0/8` (so the backend sees each visitor's IP behind Render's proxy) |
| `GROQ_API_KEY` | optional, needed for the AI Tutor |

Check `https://<your-service>.onrender.com/api/v1/health` and `/api/v1/syllabus`.

**Production fails fast** at startup if: `CORS_ORIGINS` is empty or `*`, `SECRET_KEY` is under 32 characters, the rate-limit
backend is `memory`, `DATABASE_URL` is not PostgreSQL, `CAPTCHA_ENABLED` is false, the CAPTCHA keys are empty, or
`CAPTCHA_LOGIN_FAILURE_THRESHOLD` is not below `AUTH_MAX_FAILURES`. The log names the setting.

### 4. Vercel (frontend)
1. **Add New** â†’ **Project**, import the repo.
2. **Root Directory:** `frontend`. Framework: Next.js.
3. Environment variable: `NEXT_PUBLIC_API_BASE_URL` = `https://<your-service>.onrender.com/api/v1`.
4. Deploy, then copy the Vercel URL.

### 5. Connect the pieces
1. Set `CORS_ORIGINS` on Render to the exact Vercel URL.
2. Add the Vercel hostname to the Turnstile widget.
3. After changing `NEXT_PUBLIC_API_BASE_URL`, redeploy on Vercel (the value is baked in at build time).

### Docker (backend)
`backend/Dockerfile` uses Python 3.11, installs from `uv.lock`, and runs as a non-root user. `backend/.dockerignore` keeps
secrets, tests and local data out of the image.

---

## âš™ï¸ Configuration

Copy `.env.example` to `.env` (repo root or `backend/`). `.env` is git-ignored. **Never commit real API keys, database
credentials, JWT secrets or CAPTCHA secrets.**

| Variable | Purpose |
|---|---|
| `APP_ENV` | `development` or `production`. Production enables strict startup checks. |
| `DATABASE_URL` | Empty = local SQLite. Use a PostgreSQL URL for deployment. |
| `CORS_ORIGINS` | Comma-separated frontend origins. |
| `SECRET_KEY` | Required when `APP_ENV=production` (32+ characters). |
| `AUTO_MIGRATE` | Apply migrations on startup. |
| `GROQ_API_KEY` | Optional. Backend only, never sent to the browser. |
| `GROQ_MODEL` | Tutor model, default `openai/gpt-oss-120b`. |
| `MAX_UPLOAD_MB`, `MAX_DATASET_ROWS`, `MAX_DATASET_COLUMNS`, `MAX_TRAINING_SECONDS`, `DATASET_TTL_HOURS` | Practice Lab limits. |
| `MAX_BODY_KB` | Maximum JSON request body size. |
| `TRUSTED_PROXIES` | Comma-separated proxy IPs or CIDRs whose forwarded client IP is trusted. |
| `RATE_LIMIT_BACKEND` | `memory` (one process) or `database` (shared, required in production). |
| `RATE_TUTOR_PER_MIN`, `RATE_AUTH_PER_MIN`, `RATE_UPLOAD_PER_MIN`, `RATE_TRAIN_PER_MIN`, `RATE_EXPLORER_PER_MIN`, `RATE_DEFAULT_PER_MIN` | Per-endpoint rate limits. |
| `AUTH_MAX_FAILURES`, `AUTH_LOCKOUT_BASE_SECONDS`, `AUTH_LOCKOUT_MAX_SECONDS` | Login lockout with doubling backoff. |
| `TUTOR_VIOLATION_THRESHOLD`, `TUTOR_VIOLATION_WINDOW_SECONDS`, `TUTOR_LOCKOUT_SECONDS` | Tutor policy-violation lockout. |
| `CORS_ALLOW_HEADERS` | Explicit list of allowed request headers. |
| `NEXT_PUBLIC_API_BASE_URL` | Frontend setting (`frontend/.env.local`, or Vercel). |

---

## ðŸ”’ Security

- **Edge protection:** security headers on every response, a request body size limit (413 before parsing) and strict CORS.
- **Rate limits and lockout:** per IP, per user and per guest on the tutor, auth, upload, training and explorer endpoints (429 with
  `Retry-After`). Login locks out per IP and per account with increasing backoff.
- **AI Tutor guardrails:** scope and safety checks before the model is called, prompt-injection handling, forged history dropped,
  unsafe or leaked output replaced, secrets redacted, and repeated violations lead to a temporary lockout.
- **CAPTCHA** (Cloudflare Turnstile by default): required on register, on login after repeated failures, and on the tutor after heavy use
  or a violation. If the provider is down the action is refused with 503 (fail closed).
- **Dependencies:** CI runs `pip-audit` and `npm audit`.

Keep private keys on the server. Do not upload confidential or personal data to the Practice Lab.

### CAPTCHA settings

| Variable | Purpose |
|---|---|
| `CAPTCHA_ENABLED` | Turns enforcement on. Must be true with real keys when `APP_ENV=production`. |
| `CAPTCHA_PROVIDER` | `turnstile` (default) or `hcaptcha`. |
| `CAPTCHA_SITE_KEY` | Public widget key. The only CAPTCHA value the frontend receives. |
| `CAPTCHA_SECRET_KEY` | Server-side secret. Never sent to the browser or logged. |
| `CAPTCHA_VERIFY_URL` | Provider verify endpoint override. Empty uses the provider default. |
| `CAPTCHA_VERIFY_TIMEOUT` | Seconds to wait for the provider before failing closed. |
| `CAPTCHA_LOGIN_FAILURE_THRESHOLD` | Failed logins before a login needs a CAPTCHA. |
| `TUTOR_CAPTCHA_SOFT_THRESHOLD` | Tutor requests in the window before a CAPTCHA is required. |
| `TUTOR_CAPTCHA_WINDOW_SECONDS` | Window for the tutor request count and violation check. |
| `CAPTCHA_VERIFIED_TTL` | Seconds a signed "verified" status lets the tutor skip re-solving. |

Automated tests use a fake verifier and never touch the network.

### Turnstile test keys (manual and integration checks only)
These are Cloudflare's public test values. They are not secrets. Never use them in production.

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

Pair a site key with a secret key in your local `.env` and set `CAPTCHA_ENABLED=true`. Remove them before deploying.

### Frontend CSP origins
The Turnstile widget loads a script and an iframe, so a frontend Content Security Policy must allow Cloudflare:
`script-src https://challenges.cloudflare.com`, `frame-src https://challenges.cloudflare.com`, and `connect-src` for the API origin.
`frontend/next.config.ts` sets no CSP today, so nothing is blocked. If you add one, merge these origins in. The API keeps its own
strict policy (`default-src 'none'; frame-ancestors 'none'`).

### hCaptcha alternative
Set `CAPTCHA_PROVIDER=hcaptcha` with your hCaptcha site and secret keys, set `CAPTCHA_VERIFY_URL` if the default is not wanted,
and allow hCaptcha's script and frame origins in the frontend CSP instead of Cloudflare's.

---

## ðŸ“Œ Current limitations

- The hosted backend uses Render's free tier and needs time to wake after inactivity.
- Datasets and experiments are kept in server memory and are lost on restart. Run a single backend instance. Accounts store progress
  and quiz scores, not experiments.
- Clearing browser storage gives a guest a new ID, so earlier guest experiments are no longer reachable.
- The sign-in token is stored in browser local storage. For production, consider httpOnly cookies and email verification.
- XGBoost is not installed. The XGBoost lesson explorer uses scikit-learn gradient boosting.
- AI-drafted lessons are checked for structure, valid LaTeX and Python syntax, not reviewed line by line.
- Lesson "images" are live explorers and charts. There are no static illustrations yet.

To redraft a lesson (needs `GROQ_API_KEY`):
`cd backend; uv run python scripts/generate_lessons.py --only <slug> --force`

---

## ðŸ§ª Tests and quality checks

```powershell
# Backend
cd backend
uv run pytest
uv run ruff check app tests

# Frontend
cd frontend
npm run lint
npx tsc --noEmit
npm test
npm run build
```

---

## ðŸ—ºï¸ Roadmap

- More visual, interactive algorithm demonstrations.
- More datasets and guided projects.
- Better learning recommendations and progress insights.
- More interview practice paths.
- Persistent experiments and fewer cold-start delays.

---

## ðŸ¤ Feedback and contributions

Found an issue or have an idea? Open an issue in the [GitHub repository](https://github.com/rishabshukla445-coder/MLVerse_AI)
with steps to reproduce or a clear suggestion. Contributions and constructive feedback are welcome.

## â­ Support MLVerse AI

If MLVerse AI helps you learn or prepare for an AI/ML role, please give the repository a â­ and share it.

<p align="center"><b>MLVerse AI</b><br>Learn â€¢ Visualize â€¢ Experiment â€¢ Build<br>Powered by <a href="https://the-anon-tech.vercel.app/">THE ANON TECH</a></p>
