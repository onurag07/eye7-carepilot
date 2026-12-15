"use client";

import React, { useEffect, useState } from "react";
import {
  AlertCircle,
  BadgeCheck,
  Building2,
  CheckCircle2,
  Download,
  Send,
  ShieldAlert,
  X,
} from "lucide-react";
import {
  ClaimItem,
  getFullApiUrl,
  HitlDecisionType,
  InsurerPortalInfo,
  submitClaimHitl,
  toggleClaimDoc,
} from "@/lib/api";

interface ClaimReviewModalProps {
  claim: ClaimItem | null;
  portals: InsurerPortalInfo[];
  onClose: () => void;
  onActionComplete: () => void;
}

export default function ClaimReviewModal({
  claim,
  portals,
  onClose,
  onActionComplete,
}: ClaimReviewModalProps) {
  const [notes, setNotes] = useState("");
  const [portalCode, setPortalCode] = useState("STAR_HEALTH");
  const [submitting, setSubmitting] = useState(false);
  const [localDocs, setLocalDocs] = useState(claim?.documents || []);
  const [localReadiness, setLocalReadiness] = useState(claim?.readiness_score_pct ?? 0);

  useEffect(() => {
    if (claim?.insurer_portal_code) {
      setPortalCode(claim.insurer_portal_code);
    }
    setLocalDocs(claim?.documents || []);
    setLocalReadiness(claim?.readiness_score_pct ?? 0);
    setNotes("");
  }, [claim]);

  if (!claim) return null;

  const selectedPortal = portals.find((p) => p.code === portalCode) || portals[0];
  const autofillFields = claim.autofill_payload?.form_fields || {};

  const handleToggleDoc = async (docId: number) => {
    setSubmitting(true);
    try {
      const updated = await toggleClaimDoc(claim.id, docId);
      setLocalDocs((prev) =>
        prev.map((d) => (d.id === docId ? { ...d, status: updated.doc_status } : d))
      );
      setLocalReadiness(updated.readiness_score_pct);
      onActionComplete();
    } finally {
      setSubmitting(false);
    }
  };

  const handleDecision = async (decision: HitlDecisionType) => {
    setSubmitting(true);
    try {
      await submitClaimHitl(
        claim.id,
        decision,
        notes || `Processed by Eye7 TPA Coordinator (${decision}) via ${selectedPortal?.portal_name || portalCode}.`,
        portalCode
      );
      onActionComplete();
      onClose();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-[1px] flex items-center justify-center p-4">
      <div className="bg-white rounded-xl shadow-2xl border border-slate-200 max-w-3xl w-full max-h-[92vh] overflow-y-auto">
        <div className="px-5 py-4 bg-[#0F4C5C] text-white flex items-center justify-between rounded-t-xl">
          <div>
            <h3 className="font-semibold text-base">
              HITL TPA Verification & Insurer Portal Autofill — {claim.claim_ref}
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

          {/* Target Insurer Portal Selector + Autofill Packet Preview */}
          <div className="border border-teal-200 rounded-xl bg-teal-50/35 p-3.5 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-[#0F4C5C]">
                <Building2 className="w-4 h-4" />
                Target Insurer / TPA Portal for Autofill Forwarding
              </div>
              <select
                value={portalCode}
                onChange={(e) => setPortalCode(e.target.value)}
                className="px-2.5 py-1.5 rounded-lg border border-teal-300 bg-white text-xs font-medium text-slate-800 focus:outline-none cursor-pointer"
              >
                {portals.map((p) => (
                  <option key={p.code} value={p.code}>
                    {p.portal_name} ({p.tpa_desk})
                  </option>
                ))}
              </select>
            </div>

            {selectedPortal && (
              <div className="text-[11px] text-slate-600 flex flex-wrap gap-3">
                <span>
                  <b>Hospital ROHINI ID:</b> {selectedPortal.rohini_hospital_id}
                </span>
                <span>
                  <b>Settlement SLA:</b> {selectedPortal.settlement_sla}
                </span>
              </div>
            )}

            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 bg-white border border-slate-200 rounded-lg p-2.5 text-[11px]">
              {Object.entries(autofillFields).map(([k, v]) => (
                <div key={k} className="truncate">
                  <span className="text-slate-400 uppercase text-[9px] block">
                    {k.replace(/_/g, " ")}
                  </span>
                  <span className="font-semibold text-slate-800">{String(v)}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Document Checklist */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600">
                7-Point Ophthalmology Document Checklist ({localReadiness}% Ready)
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
              {localDocs.map((doc) => {
                const ok = doc.status === "PRESENT";
                return (
                  <div key={doc.id} className="px-3 py-2 flex items-center justify-between gap-2 text-xs">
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
                    <div className="flex items-center gap-2 shrink-0">
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                          ok ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"
                        }`}
                      >
                        {doc.status}
                      </span>
                      <button
                        type="button"
                        disabled={submitting}
                        onClick={() => handleToggleDoc(doc.id)}
                        className="px-2 py-0.5 rounded border border-slate-300 bg-white hover:bg-slate-100 text-[10px] font-semibold text-slate-700 cursor-pointer disabled:opacity-50"
                      >
                        {ok ? "Undo" : "Mark Received"}
                      </button>
                    </div>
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

          {/* HITL Notes & Real-Time WhatsApp Push Actions */}
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">
              TPA Coordinator Sign-Off Notes (included in WhatsApp update)
            </label>
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="e.g., Verified policy & documents; forwarding auto-filled packet to Star Health portal."
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-[#0F4C5C]"
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-200">
            <button
              disabled={submitting}
              onClick={() => handleDecision("REJECTED")}
              className="px-3.5 py-2 text-xs font-semibold text-rose-700 bg-rose-50 hover:bg-rose-100 border border-rose-200 rounded-lg cursor-pointer disabled:opacity-50"
            >
              Hold / Request Missing Docs
            </button>

            <div className="flex flex-wrap items-center gap-2">
              <button
                disabled={submitting}
                onClick={() => handleDecision("FORWARD_TO_INSURER")}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold text-white bg-[#0F4C5C] hover:bg-[#0A3642] rounded-lg cursor-pointer disabled:opacity-50"
              >
                <Send className="w-3.5 h-3.5" />
                Approve & Forward Autofill to Insurer
              </button>
              <button
                disabled={submitting}
                onClick={() => handleDecision("PRE_AUTH_APPROVED")}
                className="px-3.5 py-2 text-xs font-semibold text-teal-800 bg-teal-50 hover:bg-teal-100 border border-teal-300 rounded-lg cursor-pointer disabled:opacity-50"
              >
                Mark Pre-Auth Approved
              </button>
              <button
                disabled={submitting}
                onClick={() => handleDecision("CLAIM_SETTLED")}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold text-white bg-emerald-600 hover:bg-emerald-700 rounded-lg cursor-pointer disabled:opacity-50"
              >
                <BadgeCheck className="w-3.5 h-3.5" />
                Mark Claim Settled
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
