# TraceROI — 5-Minute Prototype Recording Script

**Before recording:**
1. Start the backend: `cd backend && uvicorn app.main:app --reload --port 8000`
2. Start the frontend: `cd frontend && npm run dev`
3. Open `http://localhost:3000` in your browser (full-screen or clean 16:9 window).
4. Keep a terminal tab ready if you want to show `pytest -v` passing.

---

## 0:00 – 0:30 | The Problem & Executive Dashboard
- **Screen:** **Executive Dashboard** (`http://localhost:3000`)
- **Action:** Point to the 5 KPI cards (**Total Transactions**, **Total Cost**, **Business Value**, **Net Return**, **Overall ROI**) and the **Outcome Distribution** bars.
- **Narration:**
  > "Organizations track cloud and labour costs at the team level, but they don't know the financial return of an individual transaction. A successful interaction might generate $20 in value, while a looped chatbot conversation or misrouted insurance claim destroys $10 to $45 plus wasted compute and human escalation time. TraceROI solves this by attributing cost, classifying outcomes, and computing ROI per transaction—and aggregating it by industry, channel, team, journey, and time."

---

## 0:30 – 1:30 | Live Ingestion & Transaction Digital Twin
- **Screen:** Click **Transactions & Twin** (`/transactions`).
- **Action:**
  1. Click **Ingest Live Transaction**.
  2. Select `chatbot`, type `order_query`, outcome signal `looped` (or `resolved`), tokens `1500`, human hours `0.1`, and click **Ingest & Evaluate**.
  3. Click the newly created transaction in the left list to open its **Transaction Digital Twin** on the right.
- **Narration:**
  > "Here in Transactions & Twin, every request is tracked with a unique transaction ID, journey ID, and idempotency key so duplicate events never create duplicate charges. Let's ingest a live transaction right now. As soon as it's submitted, TraceROI evaluates it and builds its Digital Twin—showing the exact event timeline, the classification method and confidence, and the Explainable Cost Ledger with line-by-line provenance for every token, API call, and human minute."

---

## 1:30 – 2:30 | Five Outcome Classes & Financial Calculation Contract
- **Screen:** Still on **Transactions & Twin** (`/transactions`).
- **Action:**
  1. Filter by **Chatbot** and click through `tx_chat_001` (`success`), `tx_chat_002` (`looped`), `tx_chat_003` (`wrong`), `tx_chat_004` (`errored`), and `tx_chat_005` (`no_answer`).
  2. Show how `tx_chat_002` (`looped`) has repeated queries + human escalation cost, resulting in a negative net return and negative ROI.
  3. Briefly point out the **Human Review Override** buttons at the bottom of the Digital Twin.
- **Narration:**
  > "TraceROI classifies every transaction into five canonical outcomes: success, wrong, looped, errored, and no answer. For example, this looped chatbot transaction triggered our repeated-response rule and escalated to a human agent, combining a $10 business penalty with token and labour costs. If any case is ambiguous, it's queued for human review, and overriding it appends a new immutable evaluation record without erasing history."

---

## 2:30 – 3:30 | Industry-Agnostic Configuration Studio (Zero Code Changes)
- **Screen:** Click **Configuration Studio** (`/configurations`).
- **Action:**
  1. Click **chatbot**, then **insurance**, then **healthcare** to show how different `outcome_values`, `cost_drivers` (`adjuster_hour`, `clinician_hour`), and `rules` are defined purely in JSON.
  2. Change a value (e.g., `outcome_values.success` in `chatbot` from `20` to `25`), set **New Version** to `1.1.0`, and click **Publish New Version**.
- **Narration:**
  > "The key requirement is that the engine must be industry-agnostic. In Configuration Studio, every industry—chatbot, e-commerce, insurance, healthcare, supply chain—defines its own transaction types, cost drivers, outcome values, and rules as versioned JSON policies. I can publish version 1.1.0 right here with zero code changes, while historical evaluations remain tied to the exact policy version active at the time."

---

## 3:30 – 4:30 | Financial Leakage Detector & What-If Simulator
- **Screen:** Click **Leakage & Simulator** (`/simulations`).
- **Action:**
  1. Point to the **Prioritized Financial Leakage Clusters** table ranked by `Leakage Impact`.
  2. In **Scenario Controls**, drag **Looped Failure Reduction** to `70%`, **Cache & Model Routing Cost Cut** to `30%`, set **Monthly Transaction Volume** to `10000`, and click **Run What-If Simulation**.
- **Narration:**
  > "Calculating ROI is only half the story—we also need to stop losing money. The Financial Leakage Detector clusters recurring failures and ranks them by cumulative financial impact, recommending safeguards like semantic caching and loop circuit breakers. In the What-If Simulator, we can model reducing looped failures by 70% and cutting infrastructure cost by 30% across 10,000 monthly transactions—immediately projecting the baseline vs. optimized ROI and annualized net lift."

---

## 4:30 – 5:00 | Wrap-Up, Limitations & Next Steps
- **Screen:** Switch back to **Executive Dashboard** (`/`) (or show `pytest -v` in terminal).
- **Narration:**
  > "To summarize: TraceROI delivers end-to-end transaction tracking, idempotent ingestion, hybrid outcome classification, deterministic decimal cost attribution, multi-industry versioned configuration, and leakage simulation in one modular platform. Today's prototype runs on synthetic transactions and illustrative rates; moving to production involves reconciling allocated costs against real cloud and payroll billing, validating evaluator accuracy on labelled data, and rolling out automated circuit breakers under human-approval guardrails. Thank you."
