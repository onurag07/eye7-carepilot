"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  Building2,
  Calendar,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Download,
  FileCheck2,
  History,
  MessageSquarePlus,
  Search,
  UserCheck,
} from "lucide-react";
import {
  ClaimItem,
  DashboardSummary,
  getFullApiUrl,
  resolveEscalation,
} from "@/lib/api";
import ClaimReviewModal from "./ClaimReviewModal";
import PatientTimeline from "./PatientTimeline";
import WhatsAppTemplateDesigner from "./WhatsAppTemplateDesigner";

export type DashboardTab =
  | "appointments"
  | "claims"
  | "lifecycle"
  | "escalations"
  | "templates";

interface StaffDashboardProps {
  data: DashboardSummary | null;
  activeTab: DashboardTab;
  onTabChange: (tab: DashboardTab) => void;
  selectedPatientId: number | null;
  onSelectPatient: (id: number) => void;
  onRefresh: () => void;
  pulseSync: boolean;
  staffRole?: string;
  clinicName?: string;
}

function ClaimPipelineStepper({ status }: { status: string }) {
  const stepIndex =
    status === "CLAIM_SETTLED"
      ? 4
      : status === "PRE_AUTH_APPROVED" || status === "APPROVED"
      ? 3
      : status === "FORWARDED_TO_INSURER"
      ? 2
      : 1;
  const steps = ["IRDAI Audit", "TPA HITL", "Insurer Autofill", "Settled"];

  return (
    <div className="grid grid-cols-4 gap-1.5 pt-1">
      {steps.map((label, idx) => {
        const activeOrDone = idx < stepIndex;
        return (
          <div key={label} className="flex flex-col gap-1">
            <div
              className={`h-1.5 rounded-full ${
                status === "REJECTED" && idx === 1
                  ? "bg-rose-500"
                  : activeOrDone
                  ? "bg-[#0F4C5C]"
                  : "bg-slate-200"
              }`}
            />
            <span
              className={`text-[10px] font-medium ${
                activeOrDone ? "text-[#0F4C5C] font-semibold" : "text-slate-400"
              }`}
            >
              {idx + 1}. {label}
            </span>
          </div>
        );
      })}
    </div>
  );
}

export default function StaffDashboard({
  data,
  activeTab,
  onTabChange,
  selectedPatientId,
  onSelectPatient,
  onRefresh,
  pulseSync,
  staffRole = "TPA_COORDINATOR",
  clinicName = "Eye7 Eye Hospitals",
}: StaffDashboardProps) {
  const [branchFilter, setBranchFilter] = useState<string>("ALL");
  const [claimFilter, setClaimFilter] = useState<string>("ALL");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [showBranchSchedules, setShowBranchSchedules] = useState<boolean>(false);
  const [reviewClaim, setReviewClaim] = useState<ClaimItem | null>(null);
  const [resolvingId, setResolvingId] = useState<number | null>(null);

  if (!data) {
    return (
      <section className="flex-1 bg-white rounded-2xl border border-slate-200 p-8 flex items-center justify-center text-sm text-slate-500">
        Loading Eye7 Staff Command Center...
      </section>
    );
  }

  const q = searchQuery.trim().toLowerCase();

  const filteredAppointments = data.appointments.filter((a) => {
    const matchBranch = branchFilter === "ALL" || a.branch_code === branchFilter;
    const matchSearch =
      !q ||
      a.patient_name.toLowerCase().includes(q) ||
      a.patient_code.toLowerCase().includes(q) ||
      a.doctor_name.toLowerCase().includes(q) ||
      a.procedure.toLowerCase().includes(q);
    return matchBranch && matchSearch;
  });

  const filteredClaims = data.claims.filter((c) => {
    const matchStatus =
      claimFilter === "ALL" ||
      (claimFilter === "ACTION_NEEDED" && c.status === "AWAITING_TPA_APPROVAL") ||
      (claimFilter === "FORWARDED" &&
        (c.status === "FORWARDED_TO_INSURER" || c.status === "PRE_AUTH_APPROVED")) ||
      (claimFilter === "SETTLED" && c.status === "CLAIM_SETTLED");
    const matchSearch =
      !q ||
      c.patient_name.toLowerCase().includes(q) ||
      c.claim_ref.toLowerCase().includes(q) ||
      c.insurer_name.toLowerCase().includes(q);
    return matchStatus && matchSearch;
  });

  const selectedPatient =
    data.patients.find((p) => p.id === selectedPatientId) || data.patients[0];

  const handleAcknowledgeEscalation = async (escId: number) => {
    setResolvingId(escId);
    try {
      await resolveEscalation(escId, "Dr. Rahil Chaudhary (On-Call MD)", "ACKNOWLEDGED");
      onRefresh();
    } finally {
      setResolvingId(null);
    }
  };

  const openAlertsCount = data.escalations.filter((e) => e.status === "OPEN").length;

  return (
    <section
      className={`flex flex-col flex-1 min-h-0 bg-white rounded-2xl border shadow-sm overflow-hidden h-[640px] lg:h-full transition-all ${
        pulseSync ? "border-teal-500 ring-2 ring-teal-400/30" : "border-slate-200/90"
      }`}
    >
      {/* 4-Tab Executive Header */}
      <div className="bg-slate-50/90 border-b border-slate-200 px-3 pt-2.5 flex items-center justify-between gap-2 overflow-x-auto shrink-0">
        <div className="flex items-center gap-1">
          <button
            onClick={() => onTabChange("appointments")}
            className={`px-3 py-2 text-xs font-semibold rounded-t-xl border-b-2 transition cursor-pointer flex items-center gap-1.5 whitespace-nowrap ${
              activeTab === "appointments"
                ? "border-[#0F4C5C] text-[#0F4C5C] bg-white"
                : "border-transparent text-slate-600 hover:text-slate-900"
            }`}
          >
            <Calendar className="w-3.5 h-3.5" />
            Appointments ({data.appointments.length})
          </button>

          <button
            onClick={() => onTabChange("claims")}
            className={`px-3 py-2 text-xs font-semibold rounded-t-xl border-b-2 transition cursor-pointer flex items-center gap-1.5 whitespace-nowrap ${
              activeTab === "claims"
                ? "border-[#0F4C5C] text-[#0F4C5C] bg-white"
                : "border-transparent text-slate-600 hover:text-slate-900"
            }`}
          >
            <FileCheck2 className="w-3.5 h-3.5" />
            TPA & Claims ({data.claims.length})
          </button>

          <button
            onClick={() => onTabChange("lifecycle")}
            className={`px-3 py-2 text-xs font-semibold rounded-t-xl border-b-2 transition cursor-pointer flex items-center gap-1.5 whitespace-nowrap ${
              activeTab === "lifecycle"
                ? "border-[#0F4C5C] text-[#0F4C5C] bg-white"
                : "border-transparent text-slate-600 hover:text-slate-900"
            }`}
          >
            <History className="w-3.5 h-3.5" />
            7-Stage Lifecycle
          </button>

          <button
            onClick={() => onTabChange("escalations")}
            className={`px-3 py-2 text-xs font-semibold rounded-t-xl border-b-2 transition cursor-pointer flex items-center gap-1.5 whitespace-nowrap ${
              activeTab === "escalations"
                ? "border-rose-600 text-rose-700 bg-white"
                : "border-transparent text-slate-600 hover:text-slate-900"
            }`}
          >
            <AlertTriangle className="w-3.5 h-3.5 text-rose-600" />
            Escalations
            {openAlertsCount > 0 && (
              <span className="px-1.5 py-0.2 rounded-full bg-rose-600 text-white text-[10px]">
                {openAlertsCount}
              </span>
            )}
          </button>

          <button
            onClick={() => onTabChange("templates")}
            className={`px-3 py-2 text-xs font-semibold rounded-t-xl border-b-2 transition cursor-pointer flex items-center gap-1.5 whitespace-nowrap ${
              activeTab === "templates"
                ? "border-[#0F4C5C] text-[#0F4C5C] bg-white"
                : "border-transparent text-slate-600 hover:text-slate-900"
            }`}
          >
            <MessageSquarePlus className="w-3.5 h-3.5" />
            WA Templates
          </button>
        </div>

        <span className="hidden sm:inline-flex items-center gap-1.5 text-[10px] font-medium text-emerald-700 bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded-full mb-1.5 shrink-0">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
          Live Sync
        </span>
      </div>

      {/* Search & Quick Filter Strip */}
      <div className="px-4 py-2 bg-white border-b border-slate-200/80 flex flex-wrap items-center justify-between gap-2 shrink-0">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search patient, UHID, doctor, claim ref, or insurer..."
            className="w-full pl-8 pr-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0F4C5C]"
          />
        </div>
        {activeTab === "claims" && (
          <div className="flex items-center gap-1 flex-wrap">
            {[
              { id: "ALL", label: "All Claims" },
              { id: "ACTION_NEEDED", label: "Needs TPA" },
              { id: "FORWARDED", label: "Forwarded" },
              { id: "SETTLED", label: "Settled" },
            ].map((f) => (
              <button
                key={f.id}
                onClick={() => setClaimFilter(f.id)}
                className={`px-2.5 py-1 rounded-md text-[11px] font-semibold cursor-pointer transition ${
                  claimFilter === f.id
                    ? "bg-[#0F4C5C] text-white"
                    : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Tab Body */}
      <div className="flex-1 min-h-0 overflow-y-auto p-4">
        {/* TAB 1: BRANCH APPOINTMENTS */}
        {activeTab === "appointments" && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  onClick={() => setBranchFilter("ALL")}
                  className={`px-2.5 py-1 rounded-full text-[11px] font-semibold border cursor-pointer transition ${
                    branchFilter === "ALL"
                      ? "bg-[#0F4C5C] text-white border-[#0F4C5C]"
                      : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100"
                  }`}
                >
                  All 6 Centres
                </button>
                {data.branches.map((b) => {
                  const closedNote =
                    b.closed_days.length > 0 ? ` • ${b.closed_days[0]} Off` : "";
                  return (
                    <button
                      key={b.code}
                      onClick={() => setBranchFilter(b.code)}
                      className={`px-2.5 py-1 rounded-full text-[11px] font-medium border cursor-pointer transition ${
                        branchFilter === b.code
                          ? "bg-[#0F4C5C] text-white border-[#0F4C5C]"
                          : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100"
                      }`}
                    >
                      {b.code.replace("_", " ")}
                      <span className="opacity-70">{closedNote}</span>
                    </button>
                  );
                })}
              </div>

              <button
                onClick={() => setShowBranchSchedules((s) => !s)}
                className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#0F4C5C] hover:underline cursor-pointer shrink-0"
              >
                <Building2 className="w-3.5 h-3.5" />
                {showBranchSchedules ? "Hide" : "Centre Rules"}
                {showBranchSchedules ? (
                  <ChevronUp className="w-3.5 h-3.5" />
                ) : (
                  <ChevronDown className="w-3.5 h-3.5" />
                )}
              </button>
            </div>

            {showBranchSchedules && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2 bg-slate-50 p-2.5 rounded-xl border border-slate-200">
                {data.branches.map((b) => (
                  <div
                    key={b.code}
                    className="p-2.5 rounded-lg bg-white border border-slate-200 text-[11px]"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-slate-800">{b.name}</span>
                      {b.closed_days.length > 0 && (
                        <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-[10px] font-semibold shrink-0">
                          Closed: {b.closed_days.join(", ")}
                        </span>
                      )}
                    </div>
                    <div className="text-slate-500 mt-0.5">{b.timings}</div>
                  </div>
                ))}
              </div>
            )}

            {/* Appointments List (Immediately Above the Fold) */}
            <div className="border border-slate-200 rounded-xl divide-y divide-slate-100 overflow-hidden">
              {filteredAppointments.map((a) => (
                <div
                  key={a.id}
                  className="p-3.5 flex flex-wrap items-center justify-between gap-2 text-xs hover:bg-slate-50/70 transition"
                >
                  <div className="space-y-0.5">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-bold text-slate-900 text-sm">{a.patient_name}</span>
                      <span className="text-[10px] font-mono text-slate-500 bg-slate-100 px-1.5 py-0.5 rounded">
                        {a.patient_code}
                      </span>
                      <span className="px-2 py-0.5 rounded-full bg-teal-50 text-[#0F4C5C] border border-teal-200 text-[10px] font-semibold">
                        {a.branch_code.replace("_", " ")}
                      </span>
                    </div>
                    <div className="text-slate-700 font-medium">
                      {a.procedure} • <span className="text-slate-500">{a.doctor_name}</span>
                    </div>
                    <div className="text-[11px] text-slate-500">
                      Pre-Op: {a.pre_op_instructions}
                    </div>
                  </div>
                  <div className="text-right shrink-0">
                    <div className="font-bold text-slate-900">
                      {a.scheduled_day}, {a.scheduled_slot}
                    </div>
                    <span className="inline-block mt-1 px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 text-[10px] font-semibold">
                      {a.status}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* TAB 2: TPA & REIMBURSEMENT DESK */}
        {activeTab === "claims" && (
          <div className="space-y-3">
            {filteredClaims.length === 0 ? (
              <div className="p-8 text-center border border-dashed border-slate-300 rounded-xl text-xs text-slate-500">
                No claims match your current filter.
              </div>
            ) : (
              filteredClaims.map((c) => {
              const missingDocs = c.documents.filter((d) => d.status === "MISSING");
              return (
                <div
                  key={c.id}
                  className="p-4 rounded-xl border border-slate-200 bg-white hover:border-teal-300 shadow-2xs transition space-y-3"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-bold text-slate-900 text-sm">
                          {c.patient_name}
                        </span>
                        <span className="text-[11px] font-mono text-slate-500 bg-slate-100 px-1.5 py-0.5 rounded">
                          {c.claim_ref}
                        </span>
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                            c.status === "CLAIM_SETTLED" ||
                            c.status === "PRE_AUTH_APPROVED" ||
                            c.status === "APPROVED"
                              ? "bg-emerald-100 text-emerald-800"
                              : c.status === "FORWARDED_TO_INSURER"
                              ? "bg-teal-100 text-[#0F4C5C]"
                              : c.status === "AWAITING_TPA_APPROVAL"
                              ? "bg-amber-100 text-amber-800"
                              : c.status === "SELF_PAY_CONVERTED"
                              ? "bg-sky-100 text-sky-800"
                              : "bg-rose-100 text-rose-800"
                          }`}
                        >
                          {c.status}
                        </span>
                      </div>
                      <div className="text-xs text-slate-600 mt-1">
                        {c.procedure_type} ({c.lens_tier}) • {c.insurer_name} ({c.policy_number_masked})
                      </div>
                    </div>

                    <div
                      className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold ${
                        c.sla.alert
                          ? "bg-rose-50 text-rose-700 border border-rose-200"
                          : "bg-slate-100 text-slate-700"
                      }`}
                    >
                      <Clock className="w-3 h-3" />
                      {c.sla.label}
                    </div>
                  </div>

                  {/* 4-Step Pipeline Progress */}
                  <ClaimPipelineStepper status={c.status} />

                  {/* Readiness & Financials */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 items-center bg-slate-50/80 p-2.5 rounded-lg border border-slate-100">
                    <div>
                      <div className="flex justify-between text-[11px] mb-1">
                        <span className="text-slate-600 font-medium">Document Readiness</span>
                        <span className="font-bold text-slate-900 tabular-nums">
                          {c.readiness_score_pct}%
                        </span>
                      </div>
                      <div className="w-full h-2 rounded-full bg-slate-200 overflow-hidden">
                        <div
                          className={`h-full rounded-full ${
                            c.readiness_score_pct === 100 ? "bg-emerald-500" : "bg-amber-500"
                          }`}
                          style={{ width: `${c.readiness_score_pct}%` }}
                        />
                      </div>
                    </div>
                    <div className="text-xs text-slate-700 sm:text-right tabular-nums">
                      Insurer:{" "}
                      <span className="font-bold text-emerald-700">
                        ₹{c.estimated_insurer_share_inr.toLocaleString("en-IN")}
                      </span>
                      {" • "}
                      OOP:{" "}
                      <span className="font-bold text-slate-900">
                        ₹{c.estimated_patient_oop_inr.toLocaleString("en-IN")}
                      </span>
                    </div>
                  </div>

                  {missingDocs.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {missingDocs.map((md) => (
                        <span
                          key={md.id}
                          className="px-2 py-0.5 rounded-md bg-rose-50 text-rose-700 border border-rose-200 text-[10px] font-semibold"
                        >
                          Missing: {md.doc_type}
                        </span>
                      ))}
                    </div>
                  )}

                  <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
                    <a
                      href={getFullApiUrl(c.dossier_url)}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                    >
                      <Download className="w-3.5 h-3.5" />
                      Download Dossier PDF
                    </a>
                    <button
                      onClick={() => setReviewClaim(c)}
                      className="px-3.5 py-1.5 rounded-lg bg-[#0F4C5C] hover:bg-[#0A3642] text-white text-xs font-semibold cursor-pointer shadow-2xs"
                    >
                      Review & Forward Autofill (HITL)
                    </button>
                  </div>
                </div>
              );
            }))}
          </div>
        )}

        {/* TAB 3: PATIENT LIFECYCLE HISTORY */}
        {activeTab === "lifecycle" && selectedPatient && (
          <div className="space-y-3">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-xs font-semibold text-slate-600">Select Patient:</span>
              {data.patients.map((p) => (
                <button
                  key={p.id}
                  onClick={() => onSelectPatient(p.id)}
                  className={`px-3 py-1 rounded-full text-xs font-semibold border cursor-pointer transition ${
                    selectedPatient.id === p.id
                      ? "bg-[#0F4C5C] text-white border-[#0F4C5C]"
                      : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100"
                  }`}
                >
                  {p.name}
                </button>
              ))}
            </div>
            <PatientTimeline patient={selectedPatient} />
          </div>
        )}

        {/* TAB 4: CLINICAL ESCALATIONS */}
        {activeTab === "escalations" && (
          <div className="space-y-3">
            {data.escalations.length === 0 ? (
              <div className="p-8 text-center border border-dashed border-slate-300 rounded-xl text-xs text-slate-500">
                No active clinical red-flag escalations. Trigger Scenario 4 in the Top Pitch Bar to test the safety guard live.
              </div>
            ) : (
              data.escalations.map((esc) => (
                <div
                  key={esc.id}
                  className={`p-4 rounded-xl border-2 space-y-2 ${
                    esc.status === "OPEN"
                      ? "bg-rose-50/80 border-rose-500"
                      : "bg-slate-50 border-slate-200"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <AlertTriangle
                        className={`w-4 h-4 ${
                          esc.status === "OPEN" ? "text-rose-600" : "text-slate-500"
                        }`}
                      />
                      <span className="font-bold text-sm text-slate-900">
                        {esc.patient_name} ({esc.patient_code})
                      </span>
                      <span className="px-2 py-0.5 rounded-full bg-rose-600 text-white text-[10px] font-bold">
                        {esc.severity}
                      </span>
                    </div>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                        esc.status === "OPEN"
                          ? "bg-rose-200 text-rose-900"
                          : "bg-emerald-100 text-emerald-800"
                      }`}
                    >
                      {esc.status}
                    </span>
                  </div>
                  <div className="text-xs text-slate-800">
                    <span className="font-semibold">Detected Red-Flags:</span> {esc.symptoms}
                  </div>
                  <div className="text-xs text-slate-600">{esc.triage_summary}</div>
                  <div className="flex items-center justify-between pt-1">
                    <span className="text-[11px] text-slate-500">
                      Assigned: {esc.assigned_doctor || "Unassigned"}
                    </span>
                    {esc.status === "OPEN" ? (
                      <button
                        disabled={resolvingId === esc.id}
                        onClick={() => handleAcknowledgeEscalation(esc.id)}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold cursor-pointer disabled:opacity-50"
                      >
                        <UserCheck className="w-3.5 h-3.5" />
                        Acknowledge & Assign On-Call Doctor
                      </button>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700">
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        On-Call MD Assigned (WhatsApp Pushed)
                      </span>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        )}

        {/* TAB 5: WHATSAPP TEMPLATE DESIGNER (ADMIN ONLY EDIT) */}
        {activeTab === "templates" && (
          <WhatsAppTemplateDesigner staffRole={staffRole} clinicName={clinicName} />
        )}
      </div>

      <ClaimReviewModal
        claim={reviewClaim}
        portals={data.insurer_portals || []}
        onClose={() => setReviewClaim(null)}
        onActionComplete={onRefresh}
      />
    </section>
  );
}
