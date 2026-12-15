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
      <div className="bg-slate-50 border border-slate-200 rounded-lg p-3.5 flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="flex items-center gap-2">
            <h4 className="font-semibold text-slate-900 text-sm">{patient.name}</h4>
            <span className="text-[11px] font-mono px-2 py-0.5 bg-slate-200/80 text-slate-700 rounded">
              {patient.patient_code}
            </span>
            <span className="text-[11px] px-2 py-0.5 rounded-full bg-teal-50 text-[#0F4C5C] border border-teal-200 font-medium">
              Stage {currentIdx + 1}/7: {patient.current_stage}
            </span>
          </div>
          <p className="text-xs text-slate-600 mt-1">{patient.clinical_summary}</p>
        </div>
        <div className="text-xs text-slate-500">
          DPDP Consent:{" "}
          <span className={patient.dpdp_consent ? "text-emerald-700 font-semibold" : "text-amber-700 font-semibold"}>
            {patient.dpdp_consent ? "Verified" : "Pending"}
          </span>
        </div>
      </div>

      {/* 7-Stage Visual Progress */}
      <div className="grid grid-cols-7 gap-1.5">
        {SEVEN_STAGES.map((stage, idx) => {
          const completed = idx < currentIdx;
          const active = idx === currentIdx;
          return (
            <div
              key={stage}
              className={`p-2 rounded-lg border text-center flex flex-col items-center justify-center gap-1 ${
                active
                  ? "bg-teal-50 border-[#0F4C5C] text-[#0F4C5C]"
                  : completed
                  ? "bg-emerald-50/70 border-emerald-200 text-emerald-800"
                  : "bg-white border-slate-200 text-slate-400"
              }`}
            >
              {completed ? (
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
              ) : active ? (
                <Clock className="w-4 h-4 text-[#0F4C5C]" />
              ) : (
                <Circle className="w-4 h-4 text-slate-300" />
              )}
              <span className="text-[10px] leading-tight font-medium">{stage}</span>
            </div>
          );
        })}
      </div>

      {/* Timestamped Audit Events */}
      <div className="border border-slate-200 rounded-lg divide-y divide-slate-100 bg-white">
        <div className="px-3.5 py-2 bg-slate-50 text-xs font-semibold text-slate-700">
          Timestamped Patient Lifecycle Audit Log
        </div>
        {patient.status_events.length === 0 ? (
          <div className="p-4 text-xs text-slate-500">No lifecycle events recorded yet.</div>
        ) : (
          patient.status_events.map((ev) => (
            <div key={ev.id} className="px-3.5 py-2.5 flex items-start justify-between gap-3 text-xs">
              <div>
                <div className="font-semibold text-slate-800">{ev.title}</div>
                <div className="text-slate-600 mt-0.5">{ev.detail}</div>
              </div>
              <div className="text-right shrink-0">
                <span className="inline-block px-2 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-medium">
                  {ev.actor}
                </span>
                <div className="text-[10px] text-slate-400 mt-1">
                  {ev.created_at ? new Date(ev.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : ""}
                </div>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
