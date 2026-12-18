# TraceROI — Universal Transaction Economics & Optimization Platform

**TraceROI** is an **industry-agnostic, configuration-driven** platform that evaluates every digital or human-assisted transaction, classifies its outcome (`success`, `wrong`, `looped`, `errored`, `no_answer`), attributes infrastructure and labour costs with full provenance, applies configured business values/penalties, computes transaction and aggregate ROI, detects financial leakage, and simulates optimization scenarios—all without industry-specific code changes.

---

## End-to-End Workflow

```mermaid
flowchart LR
    A["1. Ingest<br/>(REST / Batch / CSV)"] --> B["2. Deduplicate<br/>(idempotency_key)"]
    B --> C["3. Resolve Policy<br/>(Versioned JSON)"]
    C --> D["4. Classify Outcome<br/>(Rules / LLM / Review)"]
    C --> E["5. Attribute Costs<br/>(Decimal Ledger)"]
    D --> F["6. Map Value & ROI<br/>(Net Return & ROI %)"]
    E --> F
    F --> G["7. Intelligence<br/>(Leakage & What-If Sim)"]
```

1. **Ingest & Deduplicate**: Transactions (`transaction_id`, `journey_id`, `industry`, `transaction_type`, `channel`, `team`) and events (`idempotency_key`, `usage`, `payload`) are ingested via REST API, JSON batch, or CSV. Duplicate `idempotency_key` values are ignored so retries never double-count charges.
2. **Resolve Versioned Policy**: The engine loads the active published policy for `(organization_id, industry)` without hardcoded industry logic.
3. **Hybrid Outcome Classification**: Deterministic policy rules classify transactions into `success`, `wrong`, `looped`, `errored`, or `no_answer`. Ambiguous cases can use optional Groq LLM evaluation (`GROQ_API_KEY`) or are queued (`needs_review = true`) for human review.
4. **Deterministic Cost Attribution**: `Decimal` arithmetic multiplies event usage (`input_token`, `output_token`, `api_request`, `compute_second`, `human_hour`, `adjuster_hour`, `clinician_hour`) by configured rates plus `shared_overhead_per_tx`, storing line-item provenance in `cost_records`.
5. **Signed Business Value & ROI**: Maps the outcome to its configured value/penalty, computes `net_return` and `roi_pct`, and stores an append-only `roi_evaluations` record.
6. **Aggregation, Leakage & Simulation**: Aggregates ROI by `industry`, `channel`, `team`, `journey`, `outcome`, or `time`; ranks recurring value-destroying clusters; and models What-If savings before deploying changes.

---

## Financial Calculation Contract

$$\text{Total Cost} = \text{Infrastructure} + \text{Labour} + \text{Other Attributable Costs}$$

$$\text{Net Return} = \text{Signed Business Value} - \text{Total Cost}$$

$$\text{ROI (\%)} = \frac{\text{Net Return}}{\text{Total Cost}} \times 100$$

- **Zero-cost transactions** report ROI as `undefined` (`null`) rather than dividing by zero.
- **Aggregate ROI** uses $\frac{\sum \text{Net Return}}{\sum \text{Total Cost}} \times 100$, never an average of percentages.

---

## UI Pages & Features

| Route | Page | Key Capabilities |
| :--- | :--- | :--- |
| `/` | **Executive Dashboard** | KPI cards (Transactions, Cost, Business Value, Net Return, Overall ROI), Outcome Distribution bars, and ROI Breakdown table grouped by Industry, Channel, Team, Journey, Outcome, or Date. |
| `/transactions` | **Transactions & Digital Twin** | Filterable transaction list, **Ingest Live Transaction** form, **Transaction Digital Twin** (Event Timeline + Explainable Cost Ledger with provenance + Classification Evidence), and Human Review Override buttons. |
| `/configurations` | **Configuration Studio** | **Visual No-Code Studio** for editing Outcome Values/Penalties, Cost Drivers, Transaction Types, Rules, and Guardrails, plus a **Raw JSON** toggle and one-click immutable **Publish New Version**. |
| `/simulations` | **Leakage & Simulator** | Prioritized **Financial Leakage Clusters** ranked by cumulative loss with recommended safeguards, plus an interactive **What-If Simulator** projecting monthly and annualized net lift. |

---

## Project Structure

```text
traceroi-platform/
├── backend/
│   ├── app/
│   │   ├── core/
│   │   │   ├── config_engine.py      # Versioned policy validation & publishing
│   │   │   ├── outcome_engine.py     # Hybrid rules + optional Groq LLM classifier
│   │   │   ├── cost_engine.py        # Decimal activity-based cost ledger
│   │   │   ├── value_engine.py       # Signed business value & penalty mapping
│   │   │   └── roi_engine.py         # Financial Calculation Contract
│   │   ├── intelligence/
│   │   │   ├── leakage_detector.py   # Ranked failure-pattern clustering
│   │   │   └── simulator.py          # What-If optimization simulator
│   │   ├── services/
│   │   │   └── evaluator.py          # Ingestion, deduplication, evaluation & aggregation
│   │   ├── database.py               # SQLAlchemy ORM models (SQLite / PostgreSQL)
│   │   ├── demo_seed.py              # Auto-loads configs & 10 synthetic demo transactions
│   │   ├── main.py                   # FastAPI application & REST endpoints
│   │   └── schemas.py                # Pydantic v2 schemas
│   ├── tests/
│   │   └── test_traceroi_core.py     # Deterministic unit tests
│   ├── Dockerfile
│   ├── pytest.ini
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   │   ├── page.tsx              # Executive Dashboard
│   │   │   ├── transactions/page.tsx # Transactions & Digital Twin
│   │   │   ├── configurations/page.tsx # Visual & JSON Configuration Studio
│   │   │   ├── simulations/page.tsx  # Leakage Detector & What-If Simulator
│   │   │   ├── layout.tsx
│   │   │   └── globals.css
│   │   ├── components/
│   │   │   └── Sidebar.tsx
│   │   └── lib/
│   │       └── api.ts
│   ├── Dockerfile
│   └── package.json
├── configurations/
│   ├── chatbot.json
│   ├── ecommerce.json
│   ├── healthcare.json
│   ├── insurance.json
│   └── supply_chain.json
├── demo_data/
│   └── sample_events.csv
├── docs/
│   ├── one_page_solution.html        # Print-ready 1-page PDF solution brief
│   └── five_minute_demo_script.md    # Time-stamped 5-minute demo script
├── docker-compose.yml
├── record_demo.py                    # Playwright 1080p automated demo recorder
├── .env.example
├── .gitignore
└── README.md
```

---

## REST API Endpoints

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Health check |
| `POST` | `/api/v1/demo/seed` | Seed industry policies and synthetic demo transactions |
| `POST` | `/api/v1/transactions` | Register a transaction |
| `GET` | `/api/v1/transactions` | List transactions with latest evaluation summary |
| `GET` | `/api/v1/transactions/{id}/trace` | Retrieve Transaction Digital Twin (events, cost ledger, evidence) |
| `POST` | `/api/v1/events` | Ingest a transaction event (idempotent via `idempotency_key`) |
| `POST` | `/api/v1/ingest/batch` | Batch ingest transactions + events with optional auto-evaluation |
| `POST` | `/api/v1/ingest/csv` | Upload CSV events and evaluate transactions |
| `POST` | `/api/v1/transactions/{id}/evaluate` | Run evaluation pipeline and append immutable ROI record |
| `POST` | `/api/v1/transactions/{id}/review` | Human review override (appends immutable evaluation) |
| `GET` | `/api/v1/analytics/roi` | Aggregate ROI by `industry`, `channel`, `team`, `journey`, `outcome`, or `time` |
| `GET` | `/api/v1/analytics/leakage` | Detect and rank financial leakage clusters |
| `GET` | `/api/v1/configurations` | List all configuration versions |
| `POST` | `/api/v1/configurations` | Create (and optionally publish) a new policy version |
| `POST` | `/api/v1/configurations/{id}/publish` | Publish an existing draft policy version |
| `POST` | `/api/v1/simulations` | Run What-If optimization simulation |

---

## Quick Start

### 1. Backend (FastAPI)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

On first startup, the backend initializes `traceroi.db`, loads all policies from `configurations/`, and seeds 10 synthetic transactions across `chatbot`, `ecommerce`, `insurance`, and `healthcare`.

Run unit tests:

```powershell
cd backend
pytest -v
```

### 2. Frontend (Next.js)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

### 3. Docker Compose (Alternative)

```powershell
docker compose up --build
```

---

## Demo Deliverables & Recording

- **1-Page Solution Brief**: Open [docs/one_page_solution.html](docs/one_page_solution.html) in Chrome/Edge and press `Ctrl + P` → **Save as PDF** (A4, 1 page).
- **5-Minute Demo Script**: Follow [docs/five_minute_demo_script.md](docs/five_minute_demo_script.md) (`0:00–5:00` narration and clicks).
- **Automated Video Capture**:
  ```powershell
  pip install playwright
  playwright install chromium
  python record_demo.py
  ```
  Saves a 1080p `.webm` walkthrough in `demo_recordings/`.

---

## Assumptions & Limitations

- Prototype uses synthetic transactions and illustrative rates; production deployment requires reconciling allocated costs against actual cloud, API, and payroll billing, validating evaluator accuracy on labelled datasets, and enforcing human-approval guardrails for live interventions.
