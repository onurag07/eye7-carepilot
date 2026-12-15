"use client";

import React from "react";
import { CheckCircle2, Circle, Clock } from "lucide-react";
import { PatientItem } from "@/lib/api";

const SEVEN_STAGES = [
  "Enquiry",
  "Pre-Op Workup",
  "Insurance Pre-Auth / Self-Pay",
  "Surgery Scheduled",
  "Discharged",
  "Post-Op Follow-Up",
  "Reimbursement Settled",
];

export default function PatientTimeline({ patient }: { patient: PatientItem }) {
  const currentIdx = Math.max(0, SEVEN_STAGES.indexOf(patient.current_stage));

  return (
    <div className="space-y-4">
      <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <h4 className="font-bold text-slate-900 text-sm">{patient.name}</h4>
            <span className="text-[11px] font-mono px-2 py-0.5 bg-slate-200/80 text-slate-700 rounded-md">
              {patient.patient_code}
            </span>
            <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-teal-50 text-[#0F4C5C] border border-teal-200 font-semibold">
              Stage {currentIdx + 1} of 7: {patient.current_stage}
            </span>
          </div>
          <p className="text-xs text-slate-600 mt-1">{patient.clinical_summary}</p>
        </div>
        <div className="text-xs text-slate-500">
          DPDP Consent:{" "}
          <span
            className={
              patient.dpdp_consent
                ? "text-emerald-700 font-semibold"
                : "text-amber-700 font-semibold"
            }
          >
            {patient.dpdp_consent ? "Verified" : "Pending"}
          </span>
        </div>
      </div>

      {/* Responsive 7-Stage Progress Grid */}
      <div className="grid grid-cols-2 sm:grid-cols-4 xl:grid-cols-7 gap-2">
        {SEVEN_STAGES.map((stage, idx) => {
          const completed = idx < currentIdx;
          const active = idx === currentIdx;
          return (
            <div
              key={stage}
              className={`p-2.5 rounded-xl border flex flex-col justify-between gap-1.5 min-h-[76px] ${
                active
                  ? "bg-teal-50 border-[#0F4C5C] text-[#0F4C5C] shadow-2xs"
                  : completed
                  ? "bg-emerald-50/70 border-emerald-200 text-emerald-800"
                  : "bg-white border-slate-200 text-slate-400"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-bold opacity-75">0{idx + 1}</span>
                {completed ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                ) : active ? (
                  <Clock className="w-4 h-4 text-[#0F4C5C] shrink-0" />
                ) : (
                  <Circle className="w-3.5 h-3.5 text-slate-300 shrink-0" />
                )}
              </div>
              <span className="text-[11px] leading-snug font-semibold">{stage}</span>
            </div>
          );
        })}
      </div>

      {/* Timestamped Audit Events */}
      <div className="border border-slate-200 rounded-xl divide-y divide-slate-100 bg-white overflow-hidden">
        <div className="px-4 py-2.5 bg-slate-50 text-xs font-semibold text-slate-700">
          Timestamped Patient Lifecycle Audit Log
        </div>
        {patient.status_events.length === 0 ? (
          <div className="p-4 text-xs text-slate-500">No lifecycle events recorded yet.</div>
        ) : (
          patient.status_events.map((ev) => (
            <div
              key={ev.id}
              className="px-4 py-3 flex items-start justify-between gap-3 text-xs hover:bg-slate-50/60"
            >
              <div>
                <div className="font-semibold text-slate-900">{ev.title}</div>
                <div className="text-slate-600 mt-0.5">{ev.detail}</div>
              </div>
              <div className="text-right shrink-0">
                <span className="inline-block px-2 py-0.5 rounded-md bg-slate-100 text-slate-700 text-[10px] font-semibold">
                  {ev.actor}
                </span>
                <div className="text-[10px] text-slate-400 mt-1 tabular-nums">
                  {ev.created_at
                    ? new Date(ev.created_at).toLocaleTimeString([], {
                        hour: "2-digit",
                        minute: "2-digit",
                      })
                    : ""}
                </div>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
