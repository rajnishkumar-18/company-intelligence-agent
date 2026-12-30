# LH2 Company Intelligence Agent

![Python](https://img.shields.io/badge/Python-3.11%2B-blue?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)
![Playwright](https://img.shields.io/badge/Playwright-Chromium-2EAD33?logo=playwright&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/Neon-PostgreSQL-4169E1?logo=postgresql&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini-3.5%20Flash%20Lite-8E75B2?logo=googlegemini&logoColor=white)
![Render](https://img.shields.io/badge/Deployed%20on-Render%20(Docker)-46E3B7?logo=render&logoColor=black)

An end-to-end automated B2B company intelligence and qualification pipeline. It reads target companies from a Google Sheet, enriches each company with live multi-source public signals (headless browser scraping, Google News RSS, and GitHub API), persists normalized records in Neon PostgreSQL, evaluates automation partnership fit using a strictly grounded Gemini LLM judge, and syncs structured verdicts back to both Google Sheets and a live web dashboard.

> **Live Links**
> - **Live Dashboard:** https://company-intelligence-agent-s0jv.onrender.com
> - **Interactive API Docs (Swagger):** https://company-intelligence-agent-s0jv.onrender.com/docs

---

## System Architecture

```text
+-----------------------+
|   Google Sheet (In)   |  Columns A-C (company_name, website, status)
+-----------+-----------+
            |  gspread (reads blank / PENDING / FAILED rows)
            v
+---------------------------------------------------------------+
|                FastAPI Pipeline Orchestrator                  |
|            (POST /api/run  |  threading.Lock guard)           |
+-----------+---------------------------------------------------+
            |
            |--> [Signal 1] Playwright Headless Chromium (title, nav sections, body text)
            |--> [Signal 2] Google News RSS Feed (top 5 recent headlines + dates)
            |--> [Signal 3] GitHub Public API (repo count, top starred repositories)
            |
            v
+-----------------------+
|   Neon PostgreSQL     |  Normalized tables: companies, signals (JSONB), verdicts (JSONB)
+-----------+-----------+
            |
            v
+-----------------------+
|  Gemini LLM Judge     |  gemini-3.5-flash-lite + Pydantic VerdictSchema
|  (Grounded + Capped)  |  Source-tagged evidence + deterministic confidence caps
+-----------+-----------+
            |
            +-------------------------------+
            |                               |
            v                               v
+-----------------------+       +-----------------------+
|  Google Sheet (Out)   |       |  Live Web Dashboard   |
|  Updates Columns C-H  |       |  FastAPI + Tailwind   |
+-----------------------+       +-----------------------+
            ^
            |  Triggered every 6 hours (or manually)
+-----------+-----------+
|    GitHub Actions     |  .github/workflows/schedule.yml
+-----------------------+
```

---

## Core Engineering Highlights

- **Fault-Isolated Multi-Source Enrichment:** Each signal collector (`website_playwright`, `google_news_rss`, `github_public_api`) captures timeouts and HTTP failures independently and logs structured error states to PostgreSQL. One unreachable source never crashes the pipeline.
- **Grounded LLM Evaluation & Hallucination Guardrails:**
  - Uses `gemini-3.5-flash-lite` at `temperature=0.2` with strict JSON schema enforcement via Pydantic (`VerdictSchema`).
  - Every evidence bullet must explicitly cite its source tag (e.g., `[website_playwright]: ...`).
  - **Deterministic Confidence Capping:** If 0 signals succeed, the LLM is bypassed and an immediate `Poor Fit` (`15%`) verdict is returned. If only 1 signal succeeds, confidence is hard-capped at `45%`; if 2 succeed, it is capped at `75%`.
- **Idempotent Database Design:** Normalized `companies`, `signals`, and `verdicts` schema in Neon PostgreSQL using URL-normalized `ON CONFLICT (website) DO UPDATE` upserts to prevent duplicate company records across retries.
- **Concurrency Safety:** A non-blocking `threading.Lock()` on `POST /api/run` prevents overlapping manual and scheduled runs from double-processing the same sheet rows.
- **Dual-Mode Credential Loading:** Automatically uses `GOOGLE_SERVICE_ACCOUNT_JSON` (environment secret) in cloud deployments and falls back to local `service_account.json` during development.
- **Automated CI & Autonomous Scheduling:** GitHub Actions runs Ruff linting and Pytest on every push/PR to `main`, plus a 6-hour cron workflow that wakes the deployed Hugging Face Space and triggers `/api/run`.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Backend & UI** | FastAPI, Uvicorn, Tailwind CSS (embedded dashboard) |
| **Browser & Web Signals** | Playwright (Headless Chromium), HTTPX, Google News RSS, GitHub REST API |
| **LLM & Validation** | Google GenAI SDK (`gemini-3.5-flash-lite`), Pydantic v2 |
| **Database** | Neon Serverless PostgreSQL (`psycopg2-binary`) |
| **Spreadsheet Sync** | Google Sheets API (`gspread`, `google-auth`) |
| **Quality & Automation** | Ruff, Pytest, GitHub Actions (CI + Cron Scheduler) |
| **Container & Hosting** | Docker (`python:3.11-slim`), Hugging Face Spaces |

---

## Database Schema

Initialized automatically on startup via FastAPI lifespan (`app/db.py`):

- **`companies`** — `id`, `name`, `website` (`UNIQUE`), `status` (`PENDING`, `PROCESSING`, `DONE`), `updated_at`
- **`signals`** — `id`, `company_id` (FK), `source_type`, `source_url`, `payload` (`JSONB`), `success` (`BOOLEAN`), `error_message`, `fetched_at`
- **`verdicts`** — `id`, `company_id` (FK), `fit_call`, `confidence`, `reasoning`, `evidence` (`JSONB`), `follow_up_question`, `created_at`

---

## Google Sheet Format

Create a Google Sheet shared as **Editor** with your Google Cloud Service Account email, using these headers in Row 1 (`A1:H1`):

| Col | Header | Direction | Description |
| :--- | :--- | :--- | :--- |
| **A** | `company_name` | Input | Target company name (e.g., `Stripe`) |
| **B** | `website` | Input | Company URL (e.g., `https://stripe.com`) |
| **C** | `status` | In / Out | Leave blank, `PENDING`, or `FAILED` to queue; updated to `DONE` or `FAILED` |
| **D** | `fit_verdict` | Output | `Strong Fit`, `Moderate Fit`, or `Poor Fit` |
| **E** | `confidence` | Output | Calibrated score (`0–100`) |
| **F** | `evidence` | Output | Reasoning + pipe-separated source-cited evidence bullets |
| **G** | `follow_up_question` | Output | Company-specific discovery question |
| **H** | `updated_at` | Output | UTC timestamp (`YYYY-MM-DD HH:MM UTC`) |

---

## API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Renders the live Tailwind Company Intelligence Dashboard |
| `GET` | `/health` | Health check endpoint (`{"status": "ok"}`) |
| `GET` | `/api/companies` | Lists all processed companies joined with their latest verdict |
| `GET` | `/api/companies/{company_id}/signals` | Returns raw JSONB enrichment signals and status logs for a company |
| `POST` | `/api/run?force=false` | Processes queued (`blank`/`PENDING`/`FAILED`) sheet rows; set `force=true` to re-run all rows |

### Sample Verdict Payload
```json
{
  "fit_call": "Strong Fit",
  "confidence": 95,
  "reasoning": "Active B2B SaaS platform with clear commercial traction, public APIs, pricing, careers, and repeatable workflows suited for AI agent automation.",
  "evidence": [
    "[website_playwright]: Found key sections including docs, pricing, careers, and about.",
    "[google_news_rss]: Recent product expansion and enterprise adoption headlines.",
    "[github_public_api]: Active public SDKs and developer ecosystem repositories."
  ],
  "follow_up_question": "Which internal support or operations workflows currently create the highest manual bottleneck for your engineering and GTM teams?"
}
```

---

## Project Structure

```text
company-intelligence-agent/
├── .github/
│   └── workflows/
│       ├── ci.yml                # Lint (Ruff) + Unit Tests (Pytest) on push/PR
│       └── schedule.yml          # Automated 6-hour pipeline trigger via cron
├── app/
│   ├── __init__.py
│   ├── db.py                     # Neon PostgreSQL connection, schema init & queries
│   ├── enrich.py                 # Playwright, Google News RSS & GitHub collectors
│   ├── judge.py                  # Grounded Gemini judge + Pydantic schema + caps
│   ├── main.py                   # FastAPI routes, lock guard & live HTML dashboard
│   └── sheets.py                 # Google Sheets reader & verdict writer
├── tests/
│   └── test_agent.py             # Unit tests for health check & failure fallbacks
├── Dockerfile                    # Non-root Python 3.11 + Playwright Chromium image
├── requirements.txt              # Python dependencies
├── ruff.toml                     # Linter configuration
└── .gitignore                    # Blocks .env, service_account.json, venv/
```

---

## Local Setup & Running

### 1. Prerequisites
- Python 3.11+
- A [Neon PostgreSQL](https://neon.tech) database URL
- A [Google AI Studio](https://aistudio.google.com) Gemini API key
- A Google Cloud Service Account JSON key with **Google Sheets API** and **Google Drive API** enabled

### 2. Clone & Install
```bash
git clone [https://github.com/rajnishkumar-18/company-intelligence-agent.git](https://github.com/rajnishkumar-18/company-intelligence-agent.git)
cd company-intelligence-agent

python -m venv venv
# Windows PowerShell:
venv\Scripts\activate
# macOS / Linux:
# source venv/bin/activate

pip install -r requirements.txt
playwright install chromium
```

### 3. Configure Environment Variables
Create a `.env` file in the project root (never commit this file):

```env
DATABASE_URL=postgresql://user:password@ep-example.aws.neon.tech/neondb?sslmode=require
GEMINI_API_KEY=your_gemini_api_key
GOOGLE_SHEET_ID=your_google_sheet_id
```

Place your downloaded Google Cloud Service Account JSON file in the project root and rename it to:
```text
service_account.json
```

### 4. Start the Local Server
```bash
uvicorn app.main:app --reload --port 7860
```

Open **`http://127.0.0.1:7860`** in your browser and click **Run Pipeline Now** to enrich queued rows from your Google Sheet.

---

## Testing & Code Quality

Run the same checks executed by GitHub Actions CI:

```bash
ruff check app tests
python -m pytest -v
```

---

## Cloud Deployment (Render)

This service is deployed on **Render's Free Web Service tier** using a containerized Docker runtime (`python:3.11-slim`) with headless Playwright Chromium support (`libatomic1` pre-installed for the Playwright Node driver).

### 1. Render Service Configuration
- **Runtime:** Docker (`Dockerfile` in repository root)
- **Branch:** `main` (auto-deploy enabled on push)
- **Instance Type:** Free (`0.1 CPU`, `512 MB RAM`)

### 2. Required Environment Variables (Render Dashboard)
Configure the following 5 keys under **Environment Variables** in Render (keep `.env` and `service_account.json` excluded from Git):

| Variable | Description |
| :--- | :--- |
| `PORT` | `7860` (bound by `uvicorn` inside the container) |
| `DATABASE_URL` | Neon PostgreSQL connection string |
| `GEMINI_API_KEY` | Google Gemini API key for grounded LLM evaluation |
| `GOOGLE_SHEET_ID` | Target Google Sheet ID for reading companies and syncing verdicts |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | Full JSON credentials for the Google Service Account |

### 3. Autonomous Scheduling & CI (GitHub Actions)
- **CI Pipeline (`.github/workflows/ci.yml`):** Automatically runs `ruff` linting and `pytest` unit tests on every push to `main`.
- **Autonomous Scheduler:** Triggers the live `/api/run` endpoint on a recurring schedule using the `SPACE_URL` repository secret (`Settings` -> `Secrets and variables` -> `Actions`), set to:
  ```text
  [https://company-intelligence-agent-s0jv.onrender.com](https://company-intelligence-agent-s0jv.onrender.com)
---

## Security Notes

- `.env` and `service_account.json` are excluded via `.gitignore` and never committed to source control.
- Production containers run as non-root user (`uid 1000`) with Chromium binaries pre-installed at `/ms-playwright`.

## Note on Render Free Tier: 
Free instances automatically spin down after periods of inactivity. The first request after an idle period may take 30–50 seconds while the container wakes up.
