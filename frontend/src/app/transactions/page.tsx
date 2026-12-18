"use client";

import { useEffect, useState } from "react";
import { apiFetch, formatCurrency, formatROI } from "@/lib/api";
import { Plus, Search } from "lucide-react";

interface TxItem {
  id: string;
  journey_id: string;
  industry: string;
  transaction_type: string;
  channel: string;
  team: string;
  status: string;
  event_count: number;
  latest_evaluation: {
    outcome: string;
    policy_version: string;
    needs_review: boolean;
    total_cost: number;
    business_value: number;
    net_return: number;
    roi_pct: number | null;
  } | null;
}

interface TraceDetail {
  transaction: Record<string, any>;
  events: Array<Record<string, any>>;
  latest_evaluation: {
    id: string;
    policy_version: string;
    outcome: string;
    classification_method: string;
    confidence: number;
    needs_review: boolean;
    evidence: Record<string, any>;
    infrastructure_cost: number;
    labour_cost: number;
    other_cost: number;
    measured_cost: number;
    allocated_cost: number;
    estimated_cost: number;
    total_cost: number;
    business_value: number;
    net_return: number;
    roi_pct: number | null;
    cost_records: Array<{
      id: string;
      driver: string;
      category: string;
      cost_basis: string;
      quantity: number;
      unit_rate: number;
      amount: number;
      provenance: string;
    }>;
  } | null;
}

const BADGE_STYLE: Record<string, string> = {
  success: "bg-emerald-100 text-emerald-800",
  wrong: "bg-amber-100 text-amber-800",
  looped: "bg-rose-100 text-rose-800",
  errored: "bg-red-100 text-red-800",
  no_answer: "bg-slate-200 text-slate-700",
};

export default function TransactionsPage() {
  const [items, setItems] = useState<TxItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [trace, setTrace] = useState<TraceDetail | null>(null);
  const [industryFilter, setIndustryFilter] = useState<string>("");
  const [showIngest, setShowIngest] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // Live ingestion form state
  const [newIndustry, setNewIndustry] = useState("chatbot");
  const [newType, setNewType] = useState("order_query");
  const [newChannel, setNewChannel] = useState("web_chat");
  const [newTeam, setNewTeam] = useState("support_ai");
  const [newScenario, setNewScenario] = useState("resolved_200");
  const [newTokens, setNewTokens] = useState(1200);
  const [newHumanHours, setNewHumanHours] = useState(0);

  async function loadList() {
    setError(null);
    try {
      const params = new URLSearchParams();
      if (industryFilter) params.set("industry", industryFilter);
      const res = await apiFetch<{ transactions: TxItem[] }>(`/api/v1/transactions?${params.toString()}`);
      setItems(res.transactions);
      if (!selectedId && res.transactions.length > 0) {
        setSelectedId(res.transactions[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load transactions");
    }
  }

  async function loadTrace(txId: string) {
    try {
      const res = await apiFetch<TraceDetail>(`/api/v1/transactions/${txId}/trace`);
      setTrace(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load transaction trace");
    }
  }

  useEffect(() => {
    loadList();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [industryFilter]);

  useEffect(() => {
    if (selectedId) loadTrace(selectedId);
  }, [selectedId]);

  async function handleIngestSubmit(e: React.FormEvent) {
    e.preventDefault();
    const txId = `tx_live_${Date.now().toString().slice(-6)}`;
    const outTokens = Math.round(newTokens * 0.3);
    const baseUsage = {
      input_token: newTokens,
      output_token: outTokens,
      api_request: 1,
      ...(newHumanHours > 0 ? { human_hour: newHumanHours } : {}),
    };

    let events: Array<Record<string, unknown>> = [];
    if (newScenario === "repeated_loop") {
      events = [1, 2, 3].map((idx) => ({
        transaction_id: txId,
        idempotency_key: `key_${txId}_${idx}`,
        event_type: idx === 1 ? "user_message" : "ai_response",
        actor_type: idx === 1 ? "customer" : "ai",
        usage: idx === 1 ? {} : baseUsage,
        payload: { query: "Cancel my subscription and issue refund", http_status: 200 },
      }));
    } else if (newScenario === "timeout_504") {
      events = [
        {
          transaction_id: txId,
          idempotency_key: `key_${txId}_1`,
          event_type: "error",
          actor_type: "system",
          usage: baseUsage,
          payload: { http_status: 504, error: "Upstream service timeout" },
        },
      ];
    } else if (newScenario === "misrouted_mismatch") {
      events = [
        {
          transaction_id: txId,
          idempotency_key: `key_${txId}_1`,
          event_type: "ai_response",
          actor_type: "ai",
          usage: baseUsage,
          payload: { http_status: 200, misrouted: true, qa_passed: false },
        },
      ];
    } else if (newScenario === "abandoned_no_response") {
      events = [
        {
          transaction_id: txId,
          idempotency_key: `key_${txId}_1`,
          event_type: "user_message",
          actor_type: "customer",
          usage: { api_request: 1 },
          payload: { query: "Can I update my policy?", abandoned: true },
        },
      ];
    } else {
      events = [
        {
          transaction_id: txId,
          idempotency_key: `key_${txId}_1`,
          event_type: "ai_response",
          actor_type: newHumanHours > 0 ? "human" : "ai",
          usage: baseUsage,
          payload: { http_status: 200, resolved: true },
        },
      ];
    }

    await apiFetch("/api/v1/ingest/batch", {
      method: "POST",
      body: JSON.stringify({
        items: [
          {
            transaction: {
              id: txId,
              journey_id: `jrn_${txId}`,
              industry: newIndustry,
              transaction_type: newType,
              channel: newChannel,
              team: newTeam,
            },
            events,
            auto_evaluate: true,
          },
        ],
      }),
    });
    setShowIngest(false);
    await loadList();
    setSelectedId(txId);
  }

  async function handleReviewOverride(outcome: string) {
    if (!selectedId) return;
    await apiFetch(`/api/v1/transactions/${selectedId}/review`, {
      method: "POST",
      body: JSON.stringify({ outcome, reviewer: "ops-analyst", notes: "Verified in Digital Twin" }),
    });
    await loadList();
    await loadTrace(selectedId);
  }

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Transactions & Digital Twin</h1>
          <p className="text-sm text-slate-500">
            Inspect event timelines, explainable cost ledgers, classification evidence, and ROI.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <select
            value={industryFilter}
            onChange={(e) => setIndustryFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            <option value="">All Industries</option>
            <option value="chatbot">Chatbot</option>
            <option value="ecommerce">E-commerce</option>
            <option value="insurance">Insurance</option>
            <option value="healthcare">Healthcare</option>
            <option value="supply_chain">Supply Chain</option>
          </select>

          <button
            onClick={() => setShowIngest(!showIngest)}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 text-white px-3.5 py-2 text-sm font-medium hover:bg-indigo-500"
          >
            <Plus className="h-4 w-4" />
            Ingest Live Transaction
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          Backend unreachable or error: {error}. Ensure FastAPI is running on port 8000.
        </div>
      )}

      {showIngest && (
        <form
          onSubmit={handleIngestSubmit}
          className="rounded-xl bg-white p-5 border border-indigo-200 shadow-sm grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-6 gap-4 items-end"
        >
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Industry</label>
            <select
              value={newIndustry}
              onChange={(e) => setNewIndustry(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-2.5 py-2 text-sm"
            >
              <option value="chatbot">chatbot</option>
              <option value="ecommerce">ecommerce</option>
              <option value="insurance">insurance</option>
              <option value="healthcare">healthcare</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Type</label>
            <input
              value={newType}
              onChange={(e) => setNewType(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-2.5 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Channel / Team</label>
            <input
              value={newChannel}
              onChange={(e) => setNewChannel(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-2.5 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Raw Evidence Scenario</label>
            <select
              value={newScenario}
              onChange={(e) => setNewScenario(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-2.5 py-2 text-sm"
            >
              <option value="resolved_200">Healthy completion (HTTP 200)</option>
              <option value="misrouted_mismatch">Misrouted / QA failed</option>
              <option value="repeated_loop">Repeated query loop (3x)</option>
              <option value="timeout_504">Upstream timeout (HTTP 504)</option>
              <option value="abandoned_no_response">Abandoned (no response)</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Tokens / Human Hr</label>
            <div className="flex gap-1">
              <input
                type="number"
                value={newTokens}
                onChange={(e) => setNewTokens(Number(e.target.value))}
                className="w-1/2 rounded-lg border border-slate-300 px-2 py-2 text-sm"
                title="Input tokens"
              />
              <input
                type="number"
                step="0.05"
                value={newHumanHours}
                onChange={(e) => setNewHumanHours(Number(e.target.value))}
                className="w-1/2 rounded-lg border border-slate-300 px-2 py-2 text-sm"
                title="Human hours"
              />
            </div>
          </div>
          <button
            type="submit"
            className="rounded-lg bg-slate-900 text-white px-4 py-2 text-sm font-medium hover:bg-slate-800"
          >
            Ingest & Evaluate
          </button>
        </form>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left List */}
        <div className="lg:col-span-5 rounded-xl bg-white border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
            <span className="text-sm font-semibold text-slate-800">
              Evaluated Transactions ({items.length})
            </span>
            <Search className="h-4 w-4 text-slate-400" />
          </div>
          <div className="divide-y divide-slate-100 max-h-[640px] overflow-y-auto">
            {items.map((tx) => {
              const ev = tx.latest_evaluation;
              const isSelected = tx.id === selectedId;
              return (
                <button
                  key={tx.id}
                  onClick={() => setSelectedId(tx.id)}
                  className={`w-full text-left p-4 transition-colors ${
                    isSelected ? "bg-indigo-50/70 border-l-4 border-indigo-600" : "hover:bg-slate-50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-semibold text-slate-900">{tx.id}</span>
                    {ev && (
                      <span
                        className={`px-2 py-0.5 rounded-full text-[11px] font-semibold uppercase ${
                          BADGE_STYLE[ev.outcome] || "bg-slate-100"
                        }`}
                      >
                        {ev.outcome}
                      </span>
                    )}
                  </div>
                  <div className="mt-1 text-xs text-slate-500">
                    {tx.industry} • {tx.transaction_type} • {tx.channel}
                  </div>
                  {ev && (
                    <div className="mt-2 flex items-center justify-between text-xs">
                      <span className="text-slate-600">Cost: {formatCurrency(ev.total_cost)}</span>
                      <span
                        className={`font-semibold ${
                          ev.net_return >= 0 ? "text-emerald-600" : "text-rose-600"
                        }`}
                      >
                        Net: {formatCurrency(ev.net_return)} ({formatROI(ev.roi_pct)})
                      </span>
                    </div>
                  )}
                </button>
              );
            })}
          </div>
        </div>

        {/* Right Digital Twin */}
        <div className="lg:col-span-7 rounded-xl bg-white border border-slate-200 shadow-sm p-6 space-y-6">
          {!trace ? (
            <div className="text-sm text-slate-400">Select a transaction to inspect its Digital Twin.</div>
          ) : (
            <>
              <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-200 pb-4">
                <div>
                  <div className="font-mono text-sm font-bold text-slate-900">
                    {trace.transaction.id}
                  </div>
                  <div className="text-xs text-slate-500 mt-0.5">
                    Journey: {trace.transaction.journey_id} • Industry: {trace.transaction.industry} •
                    Policy v{trace.latest_evaluation?.policy_version}
                  </div>
                </div>
                {trace.latest_evaluation && (
                  <div className="text-right">
                    <div
                      className={`text-lg font-bold ${
                        trace.latest_evaluation.net_return >= 0 ? "text-emerald-600" : "text-rose-600"
                      }`}
                    >
                      Net {formatCurrency(trace.latest_evaluation.net_return)} (
                      {formatROI(trace.latest_evaluation.roi_pct)})
                    </div>
                    <div className="text-xs text-slate-500">
                      Method: {trace.latest_evaluation.classification_method} (conf{" "}
                      {(trace.latest_evaluation.confidence * 100).toFixed(0)}%)
                    </div>
                  </div>
                )}
              </div>

              {/* Explainable Cost Ledger */}
              <div>
                <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                  <h3 className="text-sm font-semibold text-slate-900">Explainable Cost Ledger</h3>
                  {trace.latest_evaluation && (
                    <div className="flex flex-wrap gap-2 text-[11px]">
                      <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                        Measured: {formatCurrency(trace.latest_evaluation.measured_cost ?? 0)}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 border border-indigo-200">
                        Allocated: {formatCurrency(trace.latest_evaluation.allocated_cost ?? 0)}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-amber-50 text-amber-700 border border-amber-200">
                        Estimated: {formatCurrency(trace.latest_evaluation.estimated_cost ?? 0)}
                      </span>
                    </div>
                  )}
                </div>
                <div className="rounded-lg border border-slate-200 overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-slate-50 text-slate-500 uppercase">
                      <tr>
                        <th className="p-2.5">Driver</th>
                        <th className="p-2.5">Category</th>
                        <th className="p-2.5">Basis</th>
                        <th className="p-2.5 text-right">Qty</th>
                        <th className="p-2.5 text-right">Rate</th>
                        <th className="p-2.5 text-right">Amount</th>
                        <th className="p-2.5">Provenance</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {(trace.latest_evaluation?.cost_records ?? []).map((c) => (
                        <tr key={c.id}>
                          <td className="p-2.5 font-medium text-slate-800">{c.driver}</td>
                          <td className="p-2.5 capitalize text-slate-600">{c.category}</td>
                          <td className="p-2.5">
                            <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 capitalize font-medium">
                              {c.cost_basis || "measured"}
                            </span>
                          </td>
                          <td className="p-2.5 text-right">{c.quantity}</td>
                          <td className="p-2.5 text-right">${c.unit_rate}</td>
                          <td className="p-2.5 text-right font-semibold">{formatCurrency(c.amount)}</td>
                          <td className="p-2.5 text-slate-500 font-mono text-[11px]">{c.provenance}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Event Timeline */}
              <div>
                <h3 className="text-sm font-semibold text-slate-900 mb-2">
                  Event Timeline ({trace.events.length})
                </h3>
                <div className="space-y-2">
                  {trace.events.map((ev) => (
                    <div key={ev.id} className="rounded-lg bg-slate-50 border border-slate-200 p-3 text-xs">
                      <div className="flex justify-between font-medium text-slate-800">
                        <span>
                          {ev.event_type} ({ev.actor_type})
                        </span>
                        <span className="font-mono text-[11px] text-slate-500">
                          key: {ev.idempotency_key}
                        </span>
                      </div>
                      <pre className="mt-1.5 text-[11px] text-slate-600 overflow-x-auto">
                        {JSON.stringify(ev.payload, null, 2)}
                      </pre>
                    </div>
                  ))}
                </div>
              </div>

              {/* Human Review Override */}
              <div className="pt-2 border-t border-slate-200 flex flex-wrap items-center justify-between gap-3">
                <span className="text-xs text-slate-500">
                  Human Review Override (appends immutable evaluation):
                </span>
                <div className="flex flex-wrap gap-1.5">
                  {["success", "wrong", "looped", "errored", "no_answer"].map((o) => (
                    <button
                      key={o}
                      onClick={() => handleReviewOverride(o)}
                      className="px-2.5 py-1 rounded border border-slate-300 text-xs font-medium hover:bg-slate-100"
                    >
                      Mark {o}
                    </button>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
