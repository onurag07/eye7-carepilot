"use client";

import React, { useState } from "react";
import { AlertCircle, CheckCircle2, Download, ShieldAlert, X } from "lucide-react";
import { ClaimItem, getFullApiUrl, submitClaimHitl } from "@/lib/api";

interface ClaimReviewModalProps {
  claim: ClaimItem | null;
  onClose: () => void;
  onActionComplete: () => void;
}

export default function ClaimReviewModal({
  claim,
  onClose,
  onActionComplete,
}: ClaimReviewModalProps) {
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);

  if (!claim) return null;

  const handleDecision = async (decision: "APPROVED" | "REJECTED") => {
    setSubmitting(true);
    try {
      await submitClaimHitl(
        claim.id,
        decision,
        notes || (decision === "APPROVED" ? "Verified by Eye7 TPA Coordinator (HITL)." : "Returned for missing documents.")
      );
      onActionComplete();
      onClose();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-[1px] flex items-center justify-center p-4">
      <div className="bg-white rounded-xl shadow-2xl border border-slate-200 max-w-2xl w-full max-h-[90vh] overflow-y-auto">
        <div className="px-5 py-4 bg-[#0F4C5C] text-white flex items-center justify-between rounded-t-xl">
          <div>
            <h3 className="font-semibold text-base">
              TPA HITL Verification — {claim.claim_ref}
            </h3>
            <p className="text-xs text-teal-100">
              {claim.patient_name} ({claim.patient_code}) • {claim.insurer_name} ({claim.policy_number_masked})
            </p>
          </div>
          <button onClick={onClose} className="p-1 rounded hover:bg-teal-800 cursor-pointer">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          {/* Deterministic Financials */}
          <div className="grid grid-cols-3 gap-3">
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <div className="text-[11px] text-slate-500">Package / Lens Tier</div>
              <div className="text-sm font-bold text-slate-900 mt-0.5">
                ₹{claim.estimated_total_cost_inr.toLocaleString("en-IN")}
              </div>
              <div className="text-[11px] text-slate-600 truncate">{claim.lens_tier}</div>
            </div>
            <div className="p-3 rounded-lg bg-emerald-50/70 border border-emerald-200">
              <div className="text-[11px] text-emerald-700">Est. Insurer Share</div>
              <div className="text-sm font-bold text-emerald-800 mt-0.5">
                ₹{claim.estimated_insurer_share_inr.toLocaleString("en-IN")}
              </div>
              <div className="text-[11px] text-emerald-700">{claim.claim_mode}</div>
            </div>
            <div className="p-3 rounded-lg bg-amber-50/70 border border-amber-200">
              <div className="text-[11px] text-amber-800">Patient Out-of-Pocket</div>
              <div className="text-sm font-bold text-amber-900 mt-0.5">
                ₹{claim.estimated_patient_oop_inr.toLocaleString("en-IN")}
              </div>
              <div className="text-[11px] text-amber-700">{claim.sla.label}</div>
            </div>
          </div>

          <div className="text-xs bg-slate-50 border border-slate-200 rounded-lg p-3 text-slate-700">
            <span className="font-semibold text-slate-900">Deterministic IRDAI Assessment: </span>
            {claim.eligibility_summary}
          </div>

          {/* Document Checklist */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                7-Point Ophthalmology Document Checklist ({claim.readiness_score_pct}% Ready)
              </h4>
              <a
                href={getFullApiUrl(claim.dossier_url)}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#0F4C5C] hover:underline"
              >
                <Download className="w-3.5 h-3.5" />
                Download Readiness PDF
              </a>
            </div>
            <div className="border border-slate-200 rounded-lg divide-y divide-slate-100">
              {claim.documents.map((doc) => {
                const ok = doc.status === "PRESENT";
                return (
                  <div key={doc.id} className="px-3 py-2 flex items-center justify-between text-xs">
                    <div className="flex items-center gap-2">
                      {ok ? (
                        <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                      ) : (
                        <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
                      )}
                      <span className={ok ? "text-slate-800" : "text-rose-800 font-semibold"}>
                        {doc.doc_type}
                      </span>
                    </div>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                        ok ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"
                      }`}
                    >
                      {doc.status}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>

          {claim.tpa_notes && (
            <div className="flex items-start gap-2 p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-900">
              <ShieldAlert className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
              <div>{claim.tpa_notes}</div>
            </div>
          )}

          {/* HITL Notes & Actions */}
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              TPA Coordinator Sign-Off Notes
            </label>
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="e.g., Verified Star Health pre-auth & Pentacam; approved for TPA submission."
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0F4C5C]"
            />
          </div>

          <div className="flex items-center justify-end gap-2.5 pt-2 border-t border-slate-200">
            <button
              onClick={onClose}
              className="px-3.5 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 rounded-lg cursor-pointer"
            >
              Cancel
            </button>
            <button
              disabled={submitting}
              onClick={() => handleDecision("REJECTED")}
              className="px-4 py-2 text-xs font-semibold text-rose-700 bg-rose-50 hover:bg-rose-100 border border-rose-200 rounded-lg cursor-pointer disabled:opacity-50"
            >
              Hold / Request Missing Docs
            </button>
            <button
              disabled={submitting}
              onClick={() => handleDecision("APPROVED")}
              className="px-4 py-2 text-xs font-semibold text-white bg-[#0F4C5C] hover:bg-[#0A3642] rounded-lg cursor-pointer disabled:opacity-50"
            >
              Approve & Submit to TPA (HITL)
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
