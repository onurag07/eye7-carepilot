"use client";

import React from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  CalendarCheck,
  Columns2,
  Eye,
  FileCheck2,
  Lock,
  LogOut,
  MessageSquare,
  Shield,
  ShieldCheck,
  Sparkles,
  Users,
} from "lucide-react";
import { DashboardSummary, StaffProfile, TenantBranding } from "@/lib/api";

export type ViewMode = "split" | "patient" | "staff";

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
  branding: TenantBranding | null;
  kpis?: DashboardSummary["kpis"];
  activeScenarioId: string | null;
  onRunScenario: (scenario: DemoScenario) => void;
  staff: StaffProfile | null;
  onLogout: () => void;
  viewMode: ViewMode;
  onViewModeChange: (mode: ViewMode) => void;
}

export default function TopPitchBar({
  branding,
  kpis,
  activeScenarioId,
  onRunScenario,
  staff,
  onLogout,
  viewMode,
  onViewModeChange,
}: TopPitchBarProps) {
  const clinicName = branding?.name || "Eye7 CarePilot";
  const clinicTagline = branding?.tagline || "Delhi-NCR 6-Centre Ophthalmology Triage • IRDAI Deterministic TPA Co-Pilot";
  const brandColor = branding?.primary_color || "#0F4C5C";

  return (
    <header className="bg-gradient-to-r from-[#0B1424] via-[#0F172A] to-[#0B2230] text-white border-b border-slate-800 shadow-md shrink-0">
      <div className="max-w-[1640px] mx-auto px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
        {/* Left: Dynamic Clinic Brand Identity */}
        <div className="flex items-center gap-3">
          <div
            className="w-10 h-10 rounded-xl border border-white/25 flex items-center justify-center shadow-sm"
            style={{ backgroundColor: brandColor }}
          >
            <Eye className="w-5 h-5 text-white" />
          </div>
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <span className="font-bold tracking-tight text-base text-white">
                {clinicName}
              </span>
              <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2.5 py-0.5 rounded-full bg-teal-950/90 text-teal-200 border border-teal-500/30">
                <ShieldCheck className="w-3 h-3 text-teal-300" />
                Demo Sandbox — Synthetic Patient Data
              </span>
            </div>
            <p className="text-[11px] text-slate-400 mt-0.5">{clinicTagline}</p>
          </div>
        </div>

        {/* Center: View Mode Switcher + KPI Strip */}
        <div className="flex items-center gap-2 flex-wrap tabular-nums">
          <div className="inline-flex rounded-lg bg-slate-800/90 p-0.5 border border-slate-700">
            <button
              onClick={() => onViewModeChange("split")}
              className={`px-2.5 py-1 rounded-md text-[11px] font-semibold flex items-center gap-1 cursor-pointer transition ${
                viewMode === "split"
                  ? "bg-[#0F4C5C] text-white"
                  : "text-slate-300 hover:text-white"
              }`}
            >
              <Columns2 className="w-3 h-3" />
              Split View
            </button>
            <button
              onClick={() => onViewModeChange("patient")}
              className={`px-2.5 py-1 rounded-md text-[11px] font-semibold flex items-center gap-1 cursor-pointer transition ${
                viewMode === "patient"
                  ? "bg-[#0F4C5C] text-white"
                  : "text-slate-300 hover:text-white"
              }`}
            >
              <MessageSquare className="w-3 h-3" />
              Patient Chat
            </button>
            <button
              onClick={() => onViewModeChange("staff")}
              className={`px-2.5 py-1 rounded-md text-[11px] font-semibold flex items-center gap-1 cursor-pointer transition ${
                viewMode === "staff"
                  ? "bg-[#0F4C5C] text-white"
                  : "text-slate-300 hover:text-white"
              }`}
            >
              <Users className="w-3 h-3" />
              Staff Portal
            </button>
          </div>

          {staff && kpis && (
            <>
              <div className="hidden xl:flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-800/75 border border-slate-700/80 text-xs">
                <Activity className="w-3.5 h-3.5 text-emerald-400" />
                <span className="font-semibold text-emerald-300">{kpis.avg_response_time}</span>
              </div>
              <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-800/75 border border-slate-700/80 text-xs">
                <CalendarCheck className="w-3.5 h-3.5 text-teal-300" />
                <span className="text-slate-400">Slots:</span>
                <span className="font-bold text-white">{kpis.active_appointments}</span>
              </div>
              <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-800/75 border border-slate-700/80 text-xs">
                <FileCheck2 className="w-3.5 h-3.5 text-amber-300" />
                <span className="text-slate-400">TPA:</span>
                <span className="font-bold text-amber-300">{kpis.pending_tpa_reviews}</span>
              </div>
              <div
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-xs ${
                  kpis.clinical_alerts > 0
                    ? "bg-rose-950 border-rose-500/70 text-rose-100 animate-pulse"
                    : "bg-slate-800/75 border-slate-700/80 text-slate-300"
                }`}
              >
                <AlertTriangle className="w-3.5 h-3.5 text-rose-400" />
                <span className="font-bold">{kpis.clinical_alerts}</span>
              </div>
            </>
          )}
        </div>

        {/* Right: Authenticated Staff Profile + Subtle Super Admin Link */}
        <div className="flex items-center gap-2">
          <Link
            href="/super-admin"
            className="inline-flex items-center gap-1 text-[11px] px-2.5 py-1.5 rounded-lg bg-indigo-950/80 hover:bg-indigo-900 border border-indigo-500/40 text-indigo-200 font-semibold transition"
            title="Platform Super Admin Control Plane"
          >
            <Shield className="w-3.5 h-3.5 text-indigo-300" />
            Super Admin
          </Link>

          {staff ? (
            <>
              <div className="text-right">
                <div className="text-xs font-semibold text-white">{staff.full_name}</div>
                <div className="text-[10px] text-teal-300">{staff.role.replace("_", " ")}</div>
              </div>
              <button
                onClick={onLogout}
                title="Sign Out Staff Session"
                className="inline-flex items-center gap-1 text-xs px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-rose-950 hover:border-rose-500/50 border border-slate-700 text-slate-200 font-semibold transition cursor-pointer"
              >
                <LogOut className="w-3.5 h-3.5" />
                Sign Out
              </button>
            </>
          ) : (
            <button
              onClick={() => onViewModeChange("staff")}
              className="inline-flex items-center gap-1.5 text-xs px-3.5 py-1.5 rounded-lg bg-amber-500/20 border border-amber-400/40 text-amber-200 font-semibold cursor-pointer"
            >
              <Lock className="w-3.5 h-3.5" />
              Staff Login
            </button>
          )}
        </div>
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
