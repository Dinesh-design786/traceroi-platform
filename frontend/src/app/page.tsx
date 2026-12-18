"use client";

import { useEffect, useState } from "react";
import { apiFetch, formatCurrency, formatROI, ROIAnalyticsResponse } from "@/lib/api";
import { AlertCircle, RefreshCw, TrendingUp } from "lucide-react";

const OUTCOME_COLORS: Record<string, string> = {
  success: "bg-emerald-500",
  wrong: "bg-amber-500",
  looped: "bg-rose-600",
  errored: "bg-red-500",
  no_answer: "bg-slate-400",
};

export default function ExecutiveDashboard() {
  const [data, setData] = useState<ROIAnalyticsResponse | null>(null);
  const [industry, setIndustry] = useState<string>("");
  const [groupBy, setGroupBy] = useState<string>("industry");
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  async function loadDashboard() {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({ group_by: groupBy });
      if (industry) params.set("industry", industry);
      const res = await apiFetch<ROIAnalyticsResponse>(`/api/v1/analytics/roi?${params.toString()}`);
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadDashboard();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [industry, groupBy]);

  const totalTx = data?.summary.total_transactions ?? 0;

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Executive ROI Dashboard</h1>
          <p className="text-sm text-slate-500">
            Transaction-level cost attribution, outcome valuation, and net return across industries.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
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
            <option value="supply_chain">Supply Chain</option>
          </select>

          <select
            value={groupBy}
            onChange={(e) => setGroupBy(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            <option value="industry">Group by Industry</option>
            <option value="channel">Group by Channel</option>
            <option value="team">Group by Team</option>
            <option value="journey">Group by Journey</option>
            <option value="outcome">Group by Outcome</option>
            <option value="time">Group by Date</option>
          </select>

          <button
            onClick={loadDashboard}
            className="inline-flex items-center gap-2 rounded-lg bg-slate-900 text-white px-3.5 py-2 text-sm font-medium hover:bg-slate-800"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700 flex items-center gap-2">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>Backend unreachable or error: {error}. Ensure FastAPI is running on port 8000.</span>
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <div className="rounded-xl bg-white p-5 border border-slate-200 shadow-sm">
          <div className="text-xs font-medium uppercase text-slate-500">Total Transactions</div>
          <div className="mt-2 text-2xl font-bold text-slate-900">{totalTx}</div>
          <div className="mt-1 text-xs text-slate-500">
            {data?.summary.needs_review_count ?? 0} pending review
          </div>
        </div>

        <div className="rounded-xl bg-white p-5 border border-slate-200 shadow-sm">
          <div className="text-xs font-medium uppercase text-slate-500">Total Cost</div>
          <div className="mt-2 text-2xl font-bold text-slate-900">
            {formatCurrency(data?.summary.total_cost ?? 0)}
          </div>
          <div className="mt-1 text-xs text-slate-500">Infra + Labour + Overhead</div>
        </div>

        <div className="rounded-xl bg-white p-5 border border-slate-200 shadow-sm">
          <div className="text-xs font-medium uppercase text-slate-500">Business Value</div>
          <div className="mt-2 text-2xl font-bold text-slate-900">
            {formatCurrency(data?.summary.total_business_value ?? 0)}
          </div>
          <div className="mt-1 text-xs text-slate-500">Signed outcome impact</div>
        </div>

        <div className="rounded-xl bg-white p-5 border border-slate-200 shadow-sm">
          <div className="text-xs font-medium uppercase text-slate-500">Net Return</div>
          <div
            className={`mt-2 text-2xl font-bold ${
              (data?.summary.total_net_return ?? 0) >= 0 ? "text-emerald-600" : "text-rose-600"
            }`}
          >
            {formatCurrency(data?.summary.total_net_return ?? 0)}
          </div>
          <div className="mt-1 text-xs text-slate-500">Value minus Total Cost</div>
        </div>

        <div className="rounded-xl bg-indigo-950 p-5 text-white shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase text-indigo-200">Overall ROI</span>
            <TrendingUp className="h-4 w-4 text-indigo-300" />
          </div>
          <div className="mt-2 text-2xl font-bold">
            {formatROI(data?.summary.overall_roi_pct ?? null)}
          </div>
          <div className="mt-1 text-xs text-indigo-300">Sum(Net) / Sum(Cost)</div>
        </div>
      </div>

      {/* Outcome Distribution + Breakdown Table */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="rounded-xl bg-white p-5 border border-slate-200 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900 mb-4">Outcome Distribution</h2>
          <div className="space-y-3">
            {["success", "wrong", "looped", "errored", "no_answer"].map((outcome) => {
              const count = data?.outcome_distribution?.[outcome] ?? 0;
              const pct = totalTx > 0 ? Math.round((count / totalTx) * 100) : 0;
              return (
                <div key={outcome}>
                  <div className="flex justify-between text-xs font-medium mb-1">
                    <span className="capitalize text-slate-700">{outcome.replace("_", " ")}</span>
                    <span className="text-slate-600">
                      {count} ({pct}%)
                    </span>
                  </div>
                  <div className="h-2.5 w-full rounded-full bg-slate-100 overflow-hidden">
                    <div
                      className={`h-full rounded-full ${OUTCOME_COLORS[outcome] || "bg-slate-400"}`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="lg:col-span-2 rounded-xl bg-white p-5 border border-slate-200 shadow-sm overflow-x-auto">
          <h2 className="text-base font-semibold text-slate-900 mb-4 capitalize">
            ROI Breakdown by {groupBy}
          </h2>
          <table className="w-full text-sm text-left">
            <thead className="text-xs uppercase text-slate-500 border-b border-slate-200">
              <tr>
                <th className="py-2 pr-4">{groupBy}</th>
                <th className="py-2 px-3 text-right">Tx</th>
                <th className="py-2 px-3 text-right">Cost</th>
                <th className="py-2 px-3 text-right">Value</th>
                <th className="py-2 px-3 text-right">Net Return</th>
                <th className="py-2 pl-3 text-right">ROI</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(data?.breakdown ?? []).map((row) => (
                <tr key={row.group} className="hover:bg-slate-50">
                  <td className="py-2.5 pr-4 font-medium text-slate-900">{row.group}</td>
                  <td className="py-2.5 px-3 text-right text-slate-600">{row.transactions}</td>
                  <td className="py-2.5 px-3 text-right text-slate-700">
                    {formatCurrency(row.total_cost)}
                  </td>
                  <td className="py-2.5 px-3 text-right text-slate-700">
                    {formatCurrency(row.business_value)}
                  </td>
                  <td
                    className={`py-2.5 px-3 text-right font-semibold ${
                      row.net_return >= 0 ? "text-emerald-600" : "text-rose-600"
                    }`}
                  >
                    {formatCurrency(row.net_return)}
                  </td>
                  <td className="py-2.5 pl-3 text-right font-medium text-slate-800">
                    {formatROI(row.roi_pct)}
                  </td>
                </tr>
              ))}
              {!loading && (data?.breakdown?.length ?? 0) === 0 && (
                <tr>
                  <td colSpan={6} className="py-6 text-center text-slate-400">
                    No evaluated transactions found.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
