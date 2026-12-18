"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BarChart3,
  FlaskConical,
  GitBranch,
  Settings2,
} from "lucide-react";

const NAV_ITEMS = [
  { href: "/", label: "Executive Dashboard", icon: BarChart3 },
  { href: "/transactions", label: "Transactions & Twin", icon: GitBranch },
  { href: "/configurations", label: "Configuration Studio", icon: Settings2 },
  { href: "/simulations", label: "Leakage & Simulator", icon: FlaskConical },
];

export function Sidebar() {
  const pathname = usePathname();

  return (
    <aside className="w-64 shrink-0 bg-slate-950 text-slate-100 min-h-screen flex flex-col border-r border-slate-800">
      <div className="p-5 border-b border-slate-800">
        <div className="flex items-center gap-2.5">
          <div className="h-9 w-9 rounded-lg bg-indigo-600 flex items-center justify-center">
            <Activity className="h-5 w-5 text-white" />
          </div>
          <div>
            <div className="font-bold text-lg tracking-tight">TraceROI</div>
            <div className="text-[11px] text-slate-400">Universal Transaction ROI</div>
          </div>
        </div>
      </div>

      <nav className="flex-1 p-3 space-y-1">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = pathname === item.href;
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                active
                  ? "bg-indigo-600 text-white"
                  : "text-slate-300 hover:bg-slate-900 hover:text-white"
              }`}
            >
              <Icon className="h-4 w-4" />
              {item.label}
            </Link>
          );
        })}
      </nav>

      <div className="p-4 border-t border-slate-800 text-xs text-slate-400 space-y-1">
        <div className="font-semibold text-slate-300">Industry-Agnostic Engine</div>
        <div>Versioned Policies • Decimal Ledger</div>
      </div>
    </aside>
  );
}
