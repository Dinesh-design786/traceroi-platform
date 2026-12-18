const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export async function apiFetch<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options?.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `API error ${res.status}`);
  }
  return res.json();
}

export interface ROISummary {
  total_transactions: number;
  total_cost: number;
  total_business_value: number;
  total_net_return: number;
  overall_roi_pct: number | null;
  needs_review_count: number;
}

export interface ROIBreakdownItem {
  group: string;
  transactions: number;
  total_cost: number;
  business_value: number;
  net_return: number;
  roi_pct: number | null;
}

export interface ROIAnalyticsResponse {
  summary: ROISummary;
  outcome_distribution: Record<string, number>;
  breakdown: ROIBreakdownItem[];
}

export function formatCurrency(val: number): string {
  const sign = val < 0 ? "-" : "";
  return `${sign}$${Math.abs(val).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function formatROI(val: number | null): string {
  if (val === null || val === undefined) return "Undefined (0 cost)";
  const sign = val > 0 ? "+" : "";
  return `${sign}${val.toFixed(1)}%`;
}
