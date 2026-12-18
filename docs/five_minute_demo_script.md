# TraceROI — 5-Minute Prototype Recording Script

**Before recording:**
1. Start the backend: `cd backend && uvicorn app.main:app --reload --port 8000`
2. Start the frontend: `cd frontend && npm run dev`
3. Open `http://localhost:3000` in your browser (16:9 window).
4. Optional: keep a terminal ready to show `pytest -v` passing.

---

## 0:00 – 0:30 | Problem & Executive Dashboard (Multi-Dimensional Aggregation)
- **Screen:** **Executive Dashboard** (`http://localhost:3000`)
- **Action:**
  1. Point to the 5 KPI cards (**Total Transactions**, **Total Cost**, **Business Value**, **Net Return**, **Overall ROI** = `Sum(Net) / Sum(Cost)`).
  2. Switch the **Group by** dropdown across **Industry**, **Channel**, **Team**, **Journey**, and **Date** (`time`).
- **Narration:**
  > "Organizations track cloud and labour costs at the team level, but can't see the financial return of individual transactions. TraceROI evaluates every transaction, attributes infrastructure and labour costs, classifies outcomes, and computes true aggregate ROI—summed net return divided by summed cost—grouped by journey, channel, team, industry, or time period."

---

## 0:30 – 1:30 | Raw-Evidence Ingestion & Transaction Digital Twin
- **Screen:** Click **Transactions & Twin** (`/transactions`).
- **Action:**
  1. Click **Ingest Live Transaction**.
  2. Choose **Raw Evidence Scenario** → `Repeated query loop (3x)` (note: no manual outcome label is sent; the backend infers `looped` from 3 repeated raw events).
  3. Click **Ingest & Evaluate**, then inspect the **Transaction Digital Twin** on the right.
  4. Point to the **Explainable Cost Ledger** showing `Measured`, `Allocated` (shared overhead), and `Estimated` cost badges.
- **Narration:**
  > "In Transactions & Twin, every event is ingested with an idempotency key so duplicate events never create duplicate charges. When we submit raw events—like three repeated customer queries—the engine automatically classifies the outcome from raw evidence rather than a manual label. In the Digital Twin, the Explainable Cost Ledger separates measured usage, allocated shared infrastructure, and estimated costs with line-by-line provenance."

---

## 1:30 – 2:30 | Same Engine Across Chatbot, Insurance & Healthcare
- **Screen:** Still on **Transactions & Twin** (`/transactions`).
- **Action:**
  1. Click `tx_chat_001` (`success`), `tx_chat_002` (`looped` with `estimated` human escalation + `allocated` overhead), `tx_chat_003` (`wrong` QA failure), `tx_chat_004` (`errored` HTTP 504), `tx_chat_005` (`no_answer` abandoned).
  2. Click **Ingest Live Transaction**, switch **Industry** to `insurance`, **Type** to `claim_triage`, **Raw Evidence Scenario** to `Misrouted / QA failed`, and click **Ingest & Evaluate** — proving a newly ingested insurance transaction runs on the exact same engine as chatbot transactions.
  3. Switch filter to **Healthcare** (`tx_med_001` completed, `tx_med_002` prior-auth timeout).
  4. Click a **Human Review Override** button on one transaction to show append-only revision without double-counting costs.
- **Narration:**
  > "Now let's ingest a brand-new insurance claim triage transaction with misrouting evidence—it runs through the exact same evaluation engine as our chatbot transactions, alongside healthcare. And when an analyst revises an evaluation via human review, TraceROI appends an immutable audit record while preventing duplicate cost counting in aggregations."

---

## 2:30 – 3:30 | Immutable Versioning & Historical Comparison
- **Screen:** Click **Configuration Studio** (`/configurations`), then **Transactions & Twin** (`/transactions`).
- **Action:**
  1. In **Configuration Studio**, select **Chatbot**, edit `Success Value` from `20` to `25`, keep the auto-suggested version (`1.0.1`), and click **Publish New Version**. Note that `1.0.0` remains `PUBLISHED` (immutable).
  2. Go to **Transactions & Twin**, ingest a new `chatbot` transaction (`Healthy completion (HTTP 200)`), and compare its `Policy v1.0.1` evaluation (`+$25` value) against historical `tx_chat_001` (which still preserves `Policy v1.0.0` and `+$20` value).
- **Narration:**
  > "In Configuration Studio, admins configure transaction types, outcome categories, classification rules, cost drivers, and penalty values with zero code changes. After publishing version 1.0.1, a newly evaluated chatbot transaction uses v1.0.1, while historical tx_chat_001 preserves v1.0.0 untouched."

---

## 3:30 – 4:30 | Financial Leakage & What-If Simulator (Projected vs. Actual)
- **Screen:** Click **Leakage & Simulator** (`/simulations`).
- **Action:**
  1. Point to the **Prioritized Financial Leakage Clusters** ranked by loss.
  2. Adjust **Looped Failure Reduction** (`70%`), **Cache & Model Routing Cost Cut** (`30%`), and **Monthly Transaction Volume** (`10000`), then click **Run What-If Simulation**.
  3. Highlight **Actual Realized Savings: "Not measured — simulation only."** vs. **Projected Monthly/Annual Net Lift**.
- **Narration:**
  > "The Leakage Detector ranks recurring value-destroying patterns and recommends safeguards. In the What-If Simulator, we model reducing loops by 70% and cutting infrastructure cost by 30%. TraceROI explicitly labels Actual Realized Savings as 'Not measured — simulation only.' so projected scenario estimates are never confused with verified savings."

---

## 4:30 – 5:00 | Wrap-Up, Tests & Next Steps
- **Screen:** Return to **Executive Dashboard** (`/`) or show `pytest -v`.
- **Narration:**
  > "TraceROI proves that one configuration-driven engine can measure transaction economics across industries with deterministic decimal math, idempotent ingestion, and immutable versioning. Next steps for production include reconciling allocated costs against real billing data and running controlled rollout trials. Thank you."
