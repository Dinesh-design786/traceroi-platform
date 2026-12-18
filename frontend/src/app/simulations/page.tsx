"use client";

import { useEffect, useState } from "react";
import { apiFetch, formatCurrency, formatROI } from "@/lib/api";
import { AlertTriangle, Sparkles } from "lucide-react";

interface LeakageResponse {
  total_evaluated: number;
  leaking_transactions: number;
  total_leakage_loss: number;
  total_wasted_cost: number;
  clusters: Array<{
    industry: string;
    transaction_type: string;
    channel: string;
    outcome: string;
    occurrences: number;
    total_cost: number;
    cumulative_net_return: number;
    leakage_impact: number;
    recommended_action: string;
  }>;
}

interface SimulationResponse {
  baseline: { transactions: number; total_cost: number; total_net_return: number; roi_pct: number | null };
  projected: { transactions: number; total_cost: number; total_net_return: number; roi_pct: number | null };
  delta: {
    actual_realized_savings: number | null;
    actual_realized_savings_label?: string;
    savings_classification: string;
    sample_cost_savings: number;
    sample_net_return_lift: number;
    projected_monthly_lift: number;
    projected_annual_lift: number;
  };
  note: string;
}

export default function LeakageAndSimulatorPage() {
  const [leakage, setLeakage] = useState<LeakageResponse | null>(null);
  const [sim, setSim] = useState<SimulationResponse | null>(null);

  const [industry, setIndustry] = useState<string>("");
  const [loopReduction, setLoopReduction] = useState<number>(60);
  const [wrongReduction, setWrongReduction] = useState<number>(30);
  const [cacheCostCut, setCacheCostCut] = useState<number>(25);
  const [monthlyVolume, setMonthlyVolume] = useState<number>(10000);
  const [error, setError] = useState<string | null>(null);

  async function loadLeakage() {
    try {
      const params = new URLSearchParams();
      if (industry) params.set("industry", industry);
      const res = await apiFetch<LeakageResponse>(`/api/v1/analytics/leakage?${params.toString()}`);
      setLeakage(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load leakage data");
    }
  }

  async function runSimulation() {
    setError(null);
    try {
      const res = await apiFetch<SimulationResponse>("/api/v1/simulations", {
        method: "POST",
        body: JSON.stringify({
          organization_id: "default-org",
          industry: industry || null,
          loop_reduction_pct: loopReduction,
          wrong_reduction_pct: wrongReduction,
          cache_hit_cost_reduction_pct: cacheCostCut,
          monthly_transaction_volume: monthlyVolume,
        }),
      });
      setSim(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run simulation");
    }
  }

  useEffect(() => {
    loadLeakage();
    runSimulation();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [industry]);

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Financial Leakage & What-If Simulator</h1>
          <p className="text-sm text-slate-500">
            Identify value-destroying failure clusters and model projected savings before deploying changes.
          </p>
        </div>

        <select
          value={industry}
          onChange={(e) => setIndustry(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">All Industries</option>
          <option value="chatbot">Chatbot</option>
          <option value="ecommerce">E-commerce</option>
          <option value="insurance">Insurance</option>
          <option value="healthcare">Healthcare</option>
        </select>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          Backend unreachable or error: {error}. Ensure FastAPI is running on port 8000.
        </div>
      )}

      {/* Leakage Clusters */}
      <div className="rounded-xl bg-white border border-slate-200 shadow-sm p-5">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-5 w-5 text-rose-600" />
            <h2 className="text-base font-semibold text-slate-900">
              Prioritized Financial Leakage Clusters
            </h2>
          </div>
          <div className="text-sm text-slate-600">
            Total Leakage Loss:{" "}
            <span className="font-bold text-rose-600">
              {formatCurrency(leakage?.total_leakage_loss ?? 0)}
            </span>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="text-xs uppercase text-slate-500 border-b border-slate-200">
              <tr>
                <th className="py-2 pr-3">Industry / Type</th>
                <th className="py-2 px-3">Channel</th>
                <th className="py-2 px-3">Outcome</th>
                <th className="py-2 px-3 text-right">Count</th>
                <th className="py-2 px-3 text-right">Leakage Impact</th>
                <th className="py-2 pl-3">Recommended Safeguard</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(leakage?.clusters ?? []).map((c, idx) => (
                <tr key={idx} className="hover:bg-slate-50">
                  <td className="py-3 pr-3 font-medium text-slate-900">
                    {c.industry} / {c.transaction_type}
                  </td>
                  <td className="py-3 px-3 text-slate-600">{c.channel}</td>
                  <td className="py-3 px-3">
                    <span className="px-2 py-0.5 rounded-full bg-rose-100 text-rose-800 text-xs font-semibold uppercase">
                      {c.outcome}
                    </span>
                  </td>
                  <td className="py-3 px-3 text-right">{c.occurrences}</td>
                  <td className="py-3 px-3 text-right font-bold text-rose-600">
                    {formatCurrency(c.leakage_impact)}
                  </td>
                  <td className="py-3 pl-3 text-xs text-slate-600 max-w-md">{c.recommended_action}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* What-If Simulator */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5 rounded-xl bg-white border border-slate-200 shadow-sm p-5 space-y-4">
          <div className="flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-indigo-600" />
            <h2 className="text-base font-semibold text-slate-900">Scenario Controls</h2>
          </div>

          <div>
            <div className="flex justify-between text-xs font-medium mb-1">
              <span>Looped Failure Reduction</span>
              <span>{loopReduction}%</span>
            </div>
            <input
              type="range"
              min={0}
              max={100}
              value={loopReduction}
              onChange={(e) => setLoopReduction(Number(e.target.value))}
              className="w-full"
            />
          </div>

          <div>
            <div className="flex justify-between text-xs font-medium mb-1">
              <span>Wrong Outcome Reduction</span>
              <span>{wrongReduction}%</span>
            </div>
            <input
              type="range"
              min={0}
              max={100}
              value={wrongReduction}
              onChange={(e) => setWrongReduction(Number(e.target.value))}
              className="w-full"
            />
          </div>

          <div>
            <div className="flex justify-between text-xs font-medium mb-1">
              <span>Cache & Model Routing Cost Cut</span>
              <span>{cacheCostCut}%</span>
            </div>
            <input
              type="range"
              min={0}
              max={80}
              value={cacheCostCut}
              onChange={(e) => setCacheCostCut(Number(e.target.value))}
              className="w-full"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              Monthly Transaction Volume
            </label>
            <input
              type="number"
              min={100}
              step={500}
              value={monthlyVolume}
              onChange={(e) => setMonthlyVolume(Number(e.target.value))}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <button
            onClick={runSimulation}
            className="w-full rounded-lg bg-indigo-600 text-white py-2.5 text-sm font-semibold hover:bg-indigo-500"
          >
            Run What-If Simulation
          </button>
        </div>

        <div className="lg:col-span-7 rounded-xl bg-slate-950 text-white p-6 shadow-sm flex flex-col justify-between space-y-6">
          <div>
            <div className="text-xs uppercase tracking-wider text-indigo-300 font-semibold">
              Projected Optimization Impact
            </div>
            <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="rounded-lg bg-slate-900 p-4 border border-slate-800">
                <div className="text-xs text-slate-400">Baseline Aggregate ROI</div>
                <div className="mt-1 text-2xl font-bold">
                  {formatROI(sim?.baseline.roi_pct ?? null)}
                </div>
                <div className="mt-1 text-xs text-slate-400">
                  Net: {formatCurrency(sim?.baseline.total_net_return ?? 0)}
                </div>
              </div>
              <div className="rounded-lg bg-indigo-950/80 p-4 border border-indigo-700">
                <div className="text-xs text-indigo-200">Projected Aggregate ROI</div>
                <div className="mt-1 text-2xl font-bold text-emerald-400">
                  {formatROI(sim?.projected.roi_pct ?? null)}
                </div>
                <div className="mt-1 text-xs text-indigo-200">
                  Net: {formatCurrency(sim?.projected.total_net_return ?? 0)}
                </div>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 border-t border-slate-800 pt-4">
            <div>
              <div className="text-xs text-slate-400">Actual Realized Savings</div>
              <div className="text-sm font-semibold text-amber-300 mt-2">
                {sim?.delta.actual_realized_savings_label ?? "Not measured — simulation only."}
              </div>
            </div>
            <div>
              <div className="text-xs text-slate-400">Projected Monthly Net Lift</div>
              <div className="text-3xl font-bold text-emerald-400 mt-1">
                {formatCurrency(sim?.delta.projected_monthly_lift ?? 0)}
              </div>
            </div>
            <div>
              <div className="text-xs text-slate-400">Projected Annual Net Lift</div>
              <div className="text-3xl font-bold text-emerald-300 mt-1">
                {formatCurrency(sim?.delta.projected_annual_lift ?? 0)}
              </div>
            </div>
          </div>

          <div className="text-xs text-slate-400">{sim?.note}</div>
        </div>
      </div>
    </div>
  );
}
