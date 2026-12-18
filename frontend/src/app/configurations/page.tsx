"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import {
  CheckCircle2,
  Code2,
  Plus,
  ShieldCheck,
  Sliders,
  Trash2,
  UploadCloud,
} from "lucide-react";

interface ConfigRecord {
  id: string;
  industry: string;
  version: string;
  currency: string;
  status: string;
  is_active: boolean;
  config: IndustryConfig;
}

interface IndustryConfig {
  industry: string;
  version: string;
  currency: string;
  transaction_types: string[];
  outcome_values: {
    success: number | string;
    wrong: number | string;
    looped: number | string;
    errored: number | string;
    no_answer: number | string;
  };
  cost_drivers: Record<string, number | string>;
  driver_categories?: Record<string, string>;
  shared_overhead_per_tx?: number | string;
  rules: {
    max_repeated_responses: number;
    timeout_seconds: number;
    min_confidence_for_auto: number;
    error_event_types?: string[];
    wrong_flags?: string[];
    no_answer_flags?: string[];
    success_flags?: string[];
  };
  guardrails: {
    max_transaction_cost: number | string;
    human_approval_required: boolean;
    protect_safety_critical: boolean;
  };
}

function suggestNextVersion(current: string): string {
  const parts = current.split(".").map((n) => Number(n));
  if (parts.length === 3 && parts.every((n) => !Number.isNaN(n))) {
    return `${parts[0]}.${parts[1]}.${parts[2] + 1}`;
  }
  return `${current}-next`;
}

const OUTCOME_META: Array<{
  key: keyof IndustryConfig["outcome_values"];
  label: string;
  hint: string;
}> = [
  { key: "success", label: "Success Value", hint: "Positive business return" },
  { key: "wrong", label: "Wrong Outcome", hint: "Penalty for incorrect result" },
  { key: "looped", label: "Looped Interaction", hint: "Penalty for repeated loop" },
  { key: "errored", label: "Errored", hint: "Penalty for system/API failure" },
  { key: "no_answer", label: "No Answer", hint: "Penalty for unanswered request" },
];

export default function ConfigurationStudio() {
  const [configs, setConfigs] = useState<ConfigRecord[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [draft, setDraft] = useState<IndustryConfig | null>(null);
  const [rawJson, setRawJson] = useState<string>("");
  const [mode, setMode] = useState<"visual" | "json">("visual");
  const [newVersion, setNewVersion] = useState<string>("1.0.1");
  const [newTxType, setNewTxType] = useState<string>("");
  const [newDriverName, setNewDriverName] = useState<string>("");
  const [newDriverRate, setNewDriverRate] = useState<string>("0.01");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  function selectConfig(cfg: ConfigRecord) {
    setSelectedId(cfg.id);
    const cloned: IndustryConfig = JSON.parse(JSON.stringify(cfg.config));
    setDraft(cloned);
    setRawJson(JSON.stringify(cloned, null, 2));
    setNewVersion(suggestNextVersion(cfg.version));
    setMessage(null);
    setError(null);
  }

  async function loadConfigs(preserveSelection = false) {
    try {
      const res = await apiFetch<{ configurations: ConfigRecord[] }>("/api/v1/configurations");
      setConfigs(res.configurations);
      if (res.configurations.length > 0 && (!preserveSelection || !selectedId)) {
        selectConfig(res.configurations[0]);
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? `Backend unreachable or error: ${err.message}. Ensure FastAPI is running on port 8000.`
          : "Failed to load configurations"
      );
    }
  }

  useEffect(() => {
    loadConfigs();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function updateDraft(updater: (prev: IndustryConfig) => IndustryConfig) {
    setDraft((prev) => {
      if (!prev) return prev;
      const next = updater(prev);
      setRawJson(JSON.stringify(next, null, 2));
      return next;
    });
  }

  function handleModeSwitch(target: "visual" | "json") {
    setError(null);
    if (target === "visual" && mode === "json") {
      try {
        const parsed = JSON.parse(rawJson) as IndustryConfig;
        setDraft(parsed);
      } catch {
        setError("Fix invalid JSON syntax before switching back to Visual Editor.");
        return;
      }
    } else if (target === "json" && draft) {
      setRawJson(JSON.stringify(draft, null, 2));
    }
    setMode(target);
  }

  async function handlePublishNewVersion() {
    setMessage(null);
    setError(null);
    try {
      const payloadConfig: IndustryConfig =
        mode === "json" ? JSON.parse(rawJson) : JSON.parse(JSON.stringify(draft));
      payloadConfig.version = newVersion.trim();

      await apiFetch("/api/v1/configurations", {
        method: "POST",
        body: JSON.stringify({
          organization_id: "default-org",
          config: payloadConfig,
          publish_immediately: true,
        }),
      });
      setMessage(`Published ${payloadConfig.industry} v${payloadConfig.version} as the active policy.`);
      await loadConfigs(true);
      setNewVersion(suggestNextVersion(payloadConfig.version));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to publish policy");
    }
  }

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Configuration Studio</h1>
          <p className="text-sm text-slate-500">
            Versioned no-code industry policies. Configure outcome values, cost drivers, and guardrails without code changes.
          </p>
        </div>

        <div className="inline-flex rounded-lg border border-slate-300 bg-white p-1 self-start">
          <button
            onClick={() => handleModeSwitch("visual")}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold transition-colors ${
              mode === "visual" ? "bg-indigo-600 text-white" : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <Sliders className="h-3.5 w-3.5" />
            Visual Studio
          </button>
          <button
            onClick={() => handleModeSwitch("json")}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold transition-colors ${
              mode === "json" ? "bg-indigo-600 text-white" : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <Code2 className="h-3.5 w-3.5" />
            Raw JSON
          </button>
        </div>
      </div>

      {message && (
        <div className="rounded-lg bg-emerald-50 border border-emerald-200 p-3 text-sm text-emerald-800 flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-lg bg-red-50 border border-red-200 p-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Policy Version List */}
        <div className="lg:col-span-4 rounded-xl bg-white border border-slate-200 shadow-sm overflow-hidden self-start">
          <div className="px-4 py-3 border-b border-slate-200 text-sm font-semibold text-slate-800">
            Policy Versions ({configs.length})
          </div>
          <div className="divide-y divide-slate-100 max-h-[680px] overflow-y-auto">
            {configs.map((cfg) => (
              <button
                key={cfg.id}
                onClick={() => selectConfig(cfg)}
                className={`w-full text-left p-4 hover:bg-slate-50 transition-colors ${
                  cfg.id === selectedId ? "bg-indigo-50/70 border-l-4 border-indigo-600" : ""
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-sm text-slate-900 capitalize">
                    {cfg.industry.replace("_", " ")}
                  </span>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                      cfg.is_active
                        ? "bg-emerald-100 text-emerald-800"
                        : "bg-slate-100 text-slate-600"
                    }`}
                  >
                    {cfg.is_active ? "ACTIVE" : cfg.status.toUpperCase()}
                  </span>
                </div>
                <div className="mt-1 text-xs text-slate-500">
                  Version {cfg.version} • Currency {cfg.currency}
                </div>
              </button>
            ))}
          </div>
        </div>

        {/* Right Studio Editor */}
        <div className="lg:col-span-8 rounded-xl bg-white border border-slate-200 shadow-sm p-6 space-y-6">
          {/* Publish Header Bar */}
          <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-slate-200">
            <div>
              <h2 className="text-base font-bold text-slate-900 capitalize">
                {draft ? `${draft.industry.replace("_", " ")} Policy` : "Select a Policy"}
              </h2>
              <p className="text-xs text-slate-500">
                Changes publish as a new immutable version; historical evaluations remain unchanged.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <label className="text-xs font-medium text-slate-600">New Version:</label>
              <input
                value={newVersion}
                onChange={(e) => setNewVersion(e.target.value)}
                className="w-24 rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm font-mono"
              />
              <button
                onClick={handlePublishNewVersion}
                disabled={!draft}
                className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 text-white px-4 py-1.5 text-sm font-medium hover:bg-indigo-500 disabled:opacity-50"
              >
                <UploadCloud className="h-4 w-4" />
                Publish New Version
              </button>
            </div>
          </div>

          {draft && mode === "visual" && (
            <div className="space-y-6">
              {/* 1. Outcome Values & Penalties */}
              <div>
                <h3 className="text-sm font-semibold text-slate-900 mb-3">
                  Outcome Values &amp; Penalties ({draft.currency})
                </h3>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                  {OUTCOME_META.map(({ key, label, hint }) => {
                    const num = Number(draft.outcome_values[key]);
                    const isPositive = num >= 0;
                    return (
                      <div
                        key={key}
                        className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 space-y-1.5"
                      >
                        <div className="flex items-center justify-between">
                          <label className="text-xs font-semibold text-slate-800">{label}</label>
                          <span
                            className={`text-[11px] font-bold ${
                              isPositive ? "text-emerald-600" : "text-rose-600"
                            }`}
                          >
                            {isPositive ? "Value" : "Penalty"}
                          </span>
                        </div>
                        <input
                          type="number"
                          step="0.5"
                          value={draft.outcome_values[key]}
                          onChange={(e) =>
                            updateDraft((p) => ({
                              ...p,
                              outcome_values: { ...p.outcome_values, [key]: Number(e.target.value) },
                            }))
                          }
                          className="w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm font-semibold text-slate-900"
                        />
                        <div className="text-[11px] text-slate-500">{hint}</div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* 2. Cost Drivers */}
              <div>
                <div className="flex items-center justify-between mb-3">
                  <h3 className="text-sm font-semibold text-slate-900">
                    Cost Drivers &amp; Unit Rates ({draft.currency})
                  </h3>
                  <div className="flex items-center gap-2 text-xs">
                    <span className="text-slate-500">Shared Overhead / Tx:</span>
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      value={draft.shared_overhead_per_tx ?? 0}
                      onChange={(e) =>
                        updateDraft((p) => ({ ...p, shared_overhead_per_tx: Number(e.target.value) }))
                      }
                      className="w-20 rounded-md border border-slate-300 px-2 py-1 text-xs font-semibold"
                    />
                  </div>
                </div>

                <div className="rounded-lg border border-slate-200 overflow-hidden">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-slate-50 text-slate-500 uppercase border-b border-slate-200">
                      <tr>
                        <th className="p-2.5">Driver Key</th>
                        <th className="p-2.5">Category</th>
                        <th className="p-2.5">Unit Rate ({draft.currency})</th>
                        <th className="p-2.5 text-right">Remove</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {Object.entries(draft.cost_drivers).map(([driver, rate]) => (
                        <tr key={driver}>
                          <td className="p-2.5 font-mono font-medium text-slate-800">{driver}</td>
                          <td className="p-2.5 capitalize text-slate-600">
                            {draft.driver_categories?.[driver] ??
                              (driver.includes("hour") ? "labour" : "infrastructure")}
                          </td>
                          <td className="p-2.5">
                            <input
                              type="number"
                              step="0.000001"
                              min="0"
                              value={rate}
                              onChange={(e) =>
                                updateDraft((p) => ({
                                  ...p,
                                  cost_drivers: {
                                    ...p.cost_drivers,
                                    [driver]: Number(e.target.value),
                                  },
                                }))
                              }
                              className="w-32 rounded border border-slate-300 px-2 py-1 text-xs font-mono"
                            />
                          </td>
                          <td className="p-2.5 text-right">
                            <button
                              type="button"
                              onClick={() =>
                                updateDraft((p) => {
                                  const nextDrivers = { ...p.cost_drivers };
                                  delete nextDrivers[driver];
                                  return { ...p, cost_drivers: nextDrivers };
                                })
                              }
                              className="text-slate-400 hover:text-rose-600"
                              title="Remove driver"
                            >
                              <Trash2 className="h-4 w-4 inline" />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>

                  <div className="bg-slate-50 p-2.5 border-t border-slate-200 flex flex-wrap items-center gap-2">
                    <input
                      placeholder="New driver (e.g. voice_minute)"
                      value={newDriverName}
                      onChange={(e) => setNewDriverName(e.target.value)}
                      className="flex-1 min-w-[160px] rounded border border-slate-300 bg-white px-2.5 py-1 text-xs"
                    />
                    <input
                      type="number"
                      step="0.0001"
                      min="0"
                      value={newDriverRate}
                      onChange={(e) => setNewDriverRate(e.target.value)}
                      className="w-28 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs"
                    />
                    <button
                      type="button"
                      onClick={() => {
                        const key = newDriverName.trim();
                        if (!key) return;
                        updateDraft((p) => ({
                          ...p,
                          cost_drivers: { ...p.cost_drivers, [key]: Number(newDriverRate) || 0 },
                        }));
                        setNewDriverName("");
                      }}
                      className="inline-flex items-center gap-1 rounded bg-slate-900 text-white px-3 py-1 text-xs font-medium hover:bg-slate-800"
                    >
                      <Plus className="h-3.5 w-3.5" />
                      Add Driver
                    </button>
                  </div>
                </div>
              </div>

              {/* 3. Transaction Types */}
              <div>
                <h3 className="text-sm font-semibold text-slate-900 mb-2">
                  Supported Transaction Types
                </h3>
                <div className="flex flex-wrap gap-2 mb-2">
                  {draft.transaction_types.map((t) => (
                    <span
                      key={t}
                      className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 border border-indigo-200 px-3 py-1 text-xs font-medium text-indigo-800"
                    >
                      {t}
                      <button
                        type="button"
                        onClick={() =>
                          updateDraft((p) => ({
                            ...p,
                            transaction_types: p.transaction_types.filter((item) => item !== t),
                          }))
                        }
                        className="text-indigo-400 hover:text-rose-600"
                      >
                        ×
                      </button>
                    </span>
                  ))}
                </div>
                <div className="flex gap-2">
                  <input
                    placeholder="Add transaction type (e.g. account_recovery)"
                    value={newTxType}
                    onChange={(e) => setNewTxType(e.target.value)}
                    className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                  />
                  <button
                    type="button"
                    onClick={() => {
                      const val = newTxType.trim();
                      if (!val || draft.transaction_types.includes(val)) return;
                      updateDraft((p) => ({
                        ...p,
                        transaction_types: [...p.transaction_types, val],
                      }));
                      setNewTxType("");
                    }}
                    className="rounded-lg bg-slate-900 text-white px-3 py-1.5 text-xs font-medium hover:bg-slate-800"
                  >
                    Add Type
                  </button>
                </div>
              </div>

              {/* 4. Classification Rules & Guardrails */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="rounded-lg border border-slate-200 p-4 space-y-3">
                  <h3 className="text-sm font-semibold text-slate-900">Classification Rules</h3>
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-slate-600">Max Repeated Responses (Loop)</span>
                    <input
                      type="number"
                      min="1"
                      value={draft.rules.max_repeated_responses}
                      onChange={(e) =>
                        updateDraft((p) => ({
                          ...p,
                          rules: { ...p.rules, max_repeated_responses: Number(e.target.value) },
                        }))
                      }
                      className="w-20 rounded border border-slate-300 px-2 py-1 text-right font-semibold"
                    />
                  </div>
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-slate-600">Timeout Threshold (seconds)</span>
                    <input
                      type="number"
                      min="1"
                      value={draft.rules.timeout_seconds}
                      onChange={(e) =>
                        updateDraft((p) => ({
                          ...p,
                          rules: { ...p.rules, timeout_seconds: Number(e.target.value) },
                        }))
                      }
                      className="w-20 rounded border border-slate-300 px-2 py-1 text-right font-semibold"
                    />
                  </div>
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-slate-600">Min Auto-Eval Confidence</span>
                    <input
                      type="number"
                      step="0.05"
                      min="0"
                      max="1"
                      value={draft.rules.min_confidence_for_auto}
                      onChange={(e) =>
                        updateDraft((p) => ({
                          ...p,
                          rules: { ...p.rules, min_confidence_for_auto: Number(e.target.value) },
                        }))
                      }
                      className="w-20 rounded border border-slate-300 px-2 py-1 text-right font-semibold"
                    />
                  </div>
                </div>

                <div className="rounded-lg border border-slate-200 p-4 space-y-3">
                  <div className="flex items-center gap-1.5">
                    <ShieldCheck className="h-4 w-4 text-indigo-600" />
                    <h3 className="text-sm font-semibold text-slate-900">Safety &amp; Cost Guardrails</h3>
                  </div>
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-slate-600">Max Transaction Cost ({draft.currency})</span>
                    <input
                      type="number"
                      min="0"
                      step="0.5"
                      value={draft.guardrails.max_transaction_cost}
                      onChange={(e) =>
                        updateDraft((p) => ({
                          ...p,
                          guardrails: {
                            ...p.guardrails,
                            max_transaction_cost: Number(e.target.value),
                          },
                        }))
                      }
                      className="w-20 rounded border border-slate-300 px-2 py-1 text-right font-semibold"
                    />
                  </div>
                  <label className="flex items-center justify-between text-xs cursor-pointer">
                    <span className="text-slate-600">Human Approval Required</span>
                    <input
                      type="checkbox"
                      checked={draft.guardrails.human_approval_required}
                      onChange={(e) =>
                        updateDraft((p) => ({
                          ...p,
                          guardrails: {
                            ...p.guardrails,
                            human_approval_required: e.target.checked,
                          },
                        }))
                      }
                      className="h-4 w-4 rounded text-indigo-600"
                    />
                  </label>
                  <label className="flex items-center justify-between text-xs cursor-pointer">
                    <span className="text-slate-600">Protect Safety-Critical Flows</span>
                    <input
                      type="checkbox"
                      checked={draft.guardrails.protect_safety_critical}
                      onChange={(e) =>
                        updateDraft((p) => ({
                          ...p,
                          guardrails: {
                            ...p.guardrails,
                            protect_safety_critical: e.target.checked,
                          },
                        }))
                      }
                      className="h-4 w-4 rounded text-indigo-600"
                    />
                  </label>
                </div>
              </div>
            </div>
          )}

          {draft && mode === "json" && (
            <textarea
              value={rawJson}
              onChange={(e) => setRawJson(e.target.value)}
              rows={22}
              className="w-full rounded-lg border border-slate-300 bg-slate-950 text-slate-100 font-mono text-xs p-4 focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          )}
        </div>
      </div>
    </div>
  );
}
