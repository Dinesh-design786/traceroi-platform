# TraceROI — Universal Transaction Economics & Optimization Prototype

TraceROI is an **industry-agnostic, configuration-driven** platform that evaluates every digital or human-assisted transaction, classifies its outcome (`success`, `wrong`, `looped`, `errored`, `no_answer`), attributes infrastructure and labour costs with full provenance, applies configured business values/penalties, computes transaction and aggregate ROI, detects financial leakage, and simulates optimization scenarios.

## Architecture

- **Backend (`backend/`)**: Python + FastAPI modular monolith with SQLAlchemy (SQLite by default; PostgreSQL/Supabase-ready via `DATABASE_URL`).
  - `app/core/config_engine.py`: Versioned, immutable industry policy management (`chatbot`, `ecommerce`, `insurance`, `healthcare`, `supply_chain`).
  - `app/core/outcome_engine.py`: Hybrid outcome classification (deterministic configurable rules + optional Groq LLM fallback + human review queue).
  - `app/core/cost_engine.py`: `Decimal`-based activity-based cost attribution with Explainable Cost Ledger provenance.
  - `app/core/value_engine.py`: Signed business value / penalty mapping.
  - `app/core/roi_engine.py`: Financial Calculation Contract (`net_return = business_value - total_cost`, `roi_pct = 100 * net_return / total_cost`, undefined ROI when `total_cost == 0`, aggregate ROI = `sum(net_return) / sum(total_cost) * 100`).
  - `app/intelligence/leakage_detector.py` & `simulator.py`: Prioritized leakage clusters and What-If Simulator.
- **Frontend (`frontend/`)**: Next.js (App Router) + TypeScript + Tailwind CSS.
  - Executive Dashboard (`/`)
  - Transactions & Digital Twin (`/transactions`)
  - Configuration Studio (`/configurations`)
  - Financial Leakage & What-If Simulator (`/simulations`)

## Quick Start (Local)

### 1. Backend (FastAPI)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

The backend automatically initializes the database, loads all policies from `configurations/`, and seeds synthetic multi-industry demo transactions on first startup.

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

### Or with Docker Compose

```powershell
docker compose up --build
```

## 5-Minute Demo Walkthrough

1. **0:00–0:30 (Problem)**: Show how teams lack transaction-level cost, outcome, and ROI visibility on the **Executive Dashboard** (`/`).
2. **0:30–1:30 (Ingest & Trace)**: Open **Transactions & Twin** (`/transactions`), click **Ingest Live Transaction**, submit a transaction, and inspect its **Transaction Digital Twin** (Event Timeline + Explainable Cost Ledger).
3. **1:30–2:30 (Classify & Calculate ROI)**: Filter by `chatbot` and show all 5 outcomes (`success`, `wrong`, `looped`, `errored`, `no_answer`) and how `looped` triggers a `-$10` penalty + high cost.
4. **2:30–3:30 (Switch Industry & Policy)**: Open **Configuration Studio** (`/configurations`), switch from `chatbot` to `insurance` or `healthcare`, update a value/rate, and click **Publish New Version** — zero code changes.
5. **3:30–4:30 (Leakage & Simulate Savings)**: Open **Leakage & Simulator** (`/simulations`), show the ranked leakage clusters, adjust the sliders (e.g., 60% loop reduction, 25% cache cost cut), and run the **What-If Simulation** to project monthly and annual savings.
6. **4:30–5:00 (Limitations & Next Steps)**: Note that rates/transactions are synthetic demo data and production requires billing reconciliation and controlled rollout.
