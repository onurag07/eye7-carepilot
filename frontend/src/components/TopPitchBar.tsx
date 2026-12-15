"use client";

import React from "react";
import {
  Activity,
  AlertTriangle,
  CalendarCheck,
  Eye,
  FileCheck2,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { DashboardSummary } from "@/lib/api";

export interface DemoScenario {
  id: string;
  label: string;
  patientName: string;
  message: string;
  sampleDocName?: string;
  targetTab: "appointments" | "claims" | "lifecycle" | "escalations";
}

export const PITCH_SCENARIOS: DemoScenario[] = [
  {
    id: "sunday_lasik",
    label: "1. Sunday LASIK Booking (Hinglish)",
    patientName: "Priya Sharma",
    message:
      "Namaste! Mujhe is Sunday ko LASIK Pentacam evaluation book karni hai. Preet Vihar ya Indirapuram kaunsa open hoga?",
    targetTab: "appointments",
  },
  {
    id: "lasik_irdai",
    label: "2. -8.5D LASIK Insurance Check",
    patientName: "Aarav Mehta",
    message:
      "Please check my Star Health cashless eligibility for -8.5D WaveLight Plus InnovEyes LASIK using my uploaded prescription.",
    sampleDocName: "lasik_aarav_star_health.pdf",
    targetTab: "claims",
  },
  {
    id: "cataract_audit",
    label: "3. Cataract Reimbursement Audit",
    patientName: "Ramesh Verma",
    message:
      "Mere AI-LenSx Cataract Multifocal IOL reimbursement packet ka audit kar dijiye aur missing documents bataiye.",
    sampleDocName: "cataract_ramesh_discharge.pdf",
    targetTab: "claims",
  },
  {
    id: "red_flag",
    label: "4. Post-Op Red-Flag Alert",
    patientName: "Sunita Kapoor",
    message:
      "Doctor saab, surgery ke 2 din baad aaj meri aankh mein bahut lal ho gayi hai, severe pain aur achanak dhundhla dikh raha hai!",
    targetTab: "escalations",
  },
];

interface TopPitchBarProps {
  kpis?: DashboardSummary["kpis"];
  activeScenarioId: string | null;
  onRunScenario: (scenario: DemoScenario) => void;
  staffRole: "TPA Coordinator" | "On-Call MD";
  onToggleRole: () => void;
}

export default function TopPitchBar({
  kpis,
  activeScenarioId,
  onRunScenario,
  staffRole,
  onToggleRole,
}: TopPitchBarProps) {
  return (
    <header className="bg-gradient-to-r from-[#0B1424] via-[#0F172A] to-[#0B2230] text-white border-b border-slate-800 shadow-md shrink-0">
      <div className="max-w-[1640px] mx-auto px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
        {/* Left: Executive Brand Identity */}
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-[#0F4C5C] to-[#166D82] border border-teal-400/30 flex items-center justify-center shadow-sm">
            <Eye className="w-5 h-5 text-teal-100" />
          </div>
          <div>
            <div className="flex items-center gap-2.5 flex-wrap">
              <span className="font-bold tracking-tight text-base text-white">
                Eye7 CarePilot
              </span>
              <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2.5 py-0.5 rounded-full bg-teal-950/90 text-teal-200 border border-teal-500/30">
                <ShieldCheck className="w-3 h-3 text-teal-300" />
                Demo Sandbox — Synthetic Patient Data
              </span>
            </div>
            <p className="text-[11px] text-slate-400 mt-0.5">
              Delhi-NCR 6-Centre Ophthalmology Triage • IRDAI Deterministic TPA Co-Pilot
            </p>
          </div>
        </div>

        {/* Center: Clean Tabular KPI Strip */}
        <div className="flex items-center gap-2 flex-wrap tabular-nums">
          <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800/75 border border-slate-700/80 text-xs">
            <Activity className="w-3.5 h-3.5 text-emerald-400" />
            <span className="text-slate-400">Avg SLA:</span>
            <span className="font-semibold text-emerald-300">
              {kpis?.avg_response_time || "<3s vs 12h"}
            </span>
          </div>
          <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800/75 border border-slate-700/80 text-xs">
            <CalendarCheck className="w-3.5 h-3.5 text-teal-300" />
            <span className="text-slate-400">Slots:</span>
            <span className="font-bold text-white">{kpis?.active_appointments ?? 0}</span>
          </div>
          <div className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800/75 border border-slate-700/80 text-xs">
            <FileCheck2 className="w-3.5 h-3.5 text-amber-300" />
            <span className="text-slate-400">TPA Queue:</span>
            <span className="font-bold text-amber-300">{kpis?.pending_tpa_reviews ?? 0}</span>
          </div>
          <div
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg border text-xs ${
              (kpis?.clinical_alerts ?? 0) > 0
                ? "bg-rose-950 border-rose-500/70 text-rose-100 animate-pulse"
                : "bg-slate-800/75 border-slate-700/80 text-slate-300"
            }`}
          >
            <AlertTriangle className="w-3.5 h-3.5 text-rose-400" />
            <span>Alerts:</span>
            <span className="font-bold">{kpis?.clinical_alerts ?? 0}</span>
          </div>
        </div>

        {/* Right: Role Toggle */}
        <button
          onClick={onToggleRole}
          className="text-xs px-3.5 py-1.5 rounded-lg bg-[#0F4C5C] hover:bg-[#146276] border border-teal-400/30 text-teal-50 font-semibold transition cursor-pointer shadow-xs"
          title="Switch Staff View Role"
        >
          Role: {staffRole}
        </button>
      </div>

      {/* Sub-bar: 90s Pitch Triggers */}
      <div className="bg-slate-900/90 border-t border-slate-800/80">
        <div className="max-w-[1640px] mx-auto px-4 py-1.5 flex items-center gap-2 overflow-x-auto">
          <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-teal-300 shrink-0 mr-1">
            <Sparkles className="w-3.5 h-3.5" />
            Pitch Scenarios:
          </span>
          {PITCH_SCENARIOS.map((sc) => {
            const isActive = activeScenarioId === sc.id;
            return (
              <button
                key={sc.id}
                onClick={() => onRunScenario(sc)}
                className={`shrink-0 text-xs px-3 py-1 rounded-full font-medium transition cursor-pointer border ${
                  isActive
                    ? "bg-teal-600 text-white border-teal-400 shadow-sm"
                    : "bg-slate-800/90 hover:bg-slate-700 text-slate-200 border-slate-700/90"
                }`}
              >
                {sc.label}
              </button>
            );
          })}
        </div>
      </div>
    </header>
  );
}
