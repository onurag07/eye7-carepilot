"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  CheckCheck,
  Download,
  FileText,
  Mic,
  Paperclip,
  Send,
  ShieldCheck,
  Sparkles,
  UserCheck,
} from "lucide-react";
import { getFullApiUrl, PublicPatientItem, TenantBranding } from "@/lib/api";

export interface ChatBubble {
  id: string;
  sender: "patient" | "bot" | "staff_push";
  text: string;
  timestamp: string;
  quickReplies?: string[];
  dossierUrl?: string | null;
  redFlag?: boolean;
  attachmentLabel?: string | null;
  templateName?: string | null;
  deliveryStatus?: string;
}

interface WhatsAppSimProps {
  branding?: TenantBranding | null;
  patients: PublicPatientItem[];
  selectedPatientId: number | null;
  onSelectPatient: (id: number | null) => void;
  messages: ChatBubble[];
  sending: boolean;
  dpdpConsent: boolean;
  onToggleDpdpConsent: () => void;
  onSendMessage: (text: string, sampleDocName?: string) => void;
  onUploadFile: (file: File) => void;
}

/** Render simple WhatsApp-style **bold** and _italic_ inline spans cleanly without raw asterisks. */
function renderFormattedLine(line: string, keyPrefix: string) {
  const parts = line.split(/(\*\*[^*]+\*\*|_[^_]+_)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={`${keyPrefix}_${idx}`} className="font-semibold text-slate-950">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("_") && part.endsWith("_") && part.length > 2) {
      return (
        <em key={`${keyPrefix}_${idx}`} className="italic text-slate-500 text-[11px]">
          {part.slice(1, -1)}
        </em>
      );
    }
    return <React.Fragment key={`${keyPrefix}_${idx}`}>{part}</React.Fragment>;
  });
}

function FormattedWhatsAppText({ text }: { text: string }) {
  const lines = (text || "").split("\n");
  return (
    <div className="space-y-1">
      {lines.map((line, i) => {
        if (!line.trim()) return <div key={i} className="h-1" />;
        return <div key={i}>{renderFormattedLine(line, `l_${i}`)}</div>;
      })}
    </div>
  );
}

export default function WhatsAppSim({
  branding,
  patients,
  selectedPatientId,
  onSelectPatient,
  messages,
  sending,
  dpdpConsent,
  onToggleDpdpConsent,
  onSendMessage,
  onUploadFile,
}: WhatsAppSimProps) {
  const [inputText, setInputText] = useState("");
  const [audioSim, setAudioSim] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, sending]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputText.trim() || sending) return;
    onSendMessage(inputText.trim());
    setInputText("");
    setAudioSim(false);
  };

  const handleAudioToggle = () => {
    const next = !audioSim;
    setAudioSim(next);
    if (next) {
      setInputText(
        "Namaste, mujhe Sunday ko Indirapuram centre par Pentacam LASIK checkup book karna hai."
      );
    }
  };

  return (
    <section className="flex flex-col flex-1 min-h-0 bg-white rounded-2xl border border-slate-200/90 shadow-sm overflow-hidden h-[640px] lg:h-full">
      {/* Authentic Clinical WhatsApp Header */}
      <div
        className="text-white px-4 py-3 flex items-center justify-between gap-2 shrink-0"
        style={{ backgroundColor: branding?.primary_color || "#0F4C5C" }}
      >
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-9 h-9 rounded-full bg-white/15 border border-teal-300/35 flex items-center justify-center font-bold text-xs text-white shrink-0">
            {(branding?.name || "E7").slice(0, 2).toUpperCase()}
          </div>
          <div className="min-w-0">
            <div className="font-semibold text-sm truncate">
              {branding?.name || "Eye7 Eye Hospitals"} • CarePilot
            </div>
            <div className="flex items-center gap-1.5 text-[11px] text-emerald-200">
              <span className="w-2 h-2 rounded-full bg-emerald-400 inline-block" />
              WhatsApp Business Triage
            </div>
          </div>
        </div>

        {/* Patient Switcher */}
        <div className="flex items-center gap-1.5 shrink-0">
          <UserCheck className="w-3.5 h-3.5 text-teal-200 hidden sm:block" />
          <select
            value={selectedPatientId ?? "new"}
            onChange={(e) =>
              onSelectPatient(e.target.value === "new" ? null : Number(e.target.value))
            }
            className="bg-[#0A3642] text-white text-xs px-2.5 py-1.5 rounded-lg border border-teal-400/30 focus:outline-none cursor-pointer max-w-[175px]"
          >
            {patients.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
            <option value="new">+ New Walk-In Patient</option>
          </select>
        </div>
      </div>

      {/* Compact DPDP Consent & Quick Sample Bar */}
      <div className="bg-slate-50 border-b border-slate-200 px-3 py-2 flex items-center justify-between gap-2 text-[11px] shrink-0 overflow-x-auto">
        <label className="inline-flex items-center gap-1.5 cursor-pointer select-none text-slate-700 font-medium shrink-0">
          <input
            type="checkbox"
            checked={dpdpConsent}
            onChange={onToggleDpdpConsent}
            className="rounded border-slate-300 accent-[#0F4C5C]"
          />
          <ShieldCheck className="w-3.5 h-3.5 text-[#0F4C5C]" />
          DPDP Consent
        </label>

        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            disabled={sending}
            onClick={() =>
              onSendMessage(
                "Please audit my uploaded -8.5D LASIK prescription & Star Health policy.",
                "lasik_aarav_star_health.pdf"
              )
            }
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-teal-50 hover:bg-teal-100 text-[#0F4C5C] border border-teal-200 font-medium transition cursor-pointer"
          >
            <Sparkles className="w-3 h-3" />
            -8.5D Sample
          </button>
          <button
            type="button"
            disabled={sending}
            onClick={() =>
              onSendMessage(
                "Audit my Cataract discharge summary & tell me missing docs.",
                "cataract_ramesh_discharge.pdf"
              )
            }
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 font-medium transition cursor-pointer"
          >
            <FileText className="w-3 h-3" />
            Cataract Sample
          </button>
        </div>
      </div>

      {/* Chat Thread */}
      <div className="flex-1 min-h-0 overflow-y-auto p-4 space-y-3 wa-canvas-bg">
        {messages.map((m) => {
          const isPatient = m.sender === "patient";
          const isStaffPush = m.sender === "staff_push";
          return (
            <div
              key={m.id}
              className={`flex flex-col ${isPatient ? "items-end" : "items-start"}`}
            >
              <div
                className={`max-w-[88%] rounded-2xl px-3.5 py-2.5 text-[12.5px] leading-relaxed shadow-xs ${
                  isPatient
                    ? "bg-[#D9FDD3] text-slate-900 rounded-tr-xs border border-emerald-200/70"
                    : m.redFlag
                    ? "bg-rose-50 text-rose-950 border-2 border-rose-500 rounded-tl-xs"
                    : isStaffPush
                    ? "bg-teal-50 text-slate-900 border-2 border-[#0F4C5C] rounded-tl-xs"
                    : "bg-white text-slate-800 border border-slate-200/80 rounded-tl-xs"
                }`}
              >
                {isStaffPush && (
                  <div className="mb-1.5 flex flex-wrap items-center gap-1.5">
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#0F4C5C] text-white text-[10px] font-semibold">
                      Live Staff / TPA Real-Time Update
                    </span>
                    {m.templateName && (
                      <span className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-800 border border-indigo-200 font-mono text-[9.5px] font-semibold">
                        Template: {m.templateName}
                      </span>
                    )}
                  </div>
                )}
                {!isStaffPush && m.templateName && (
                  <div className="mb-1 inline-block px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-800 border border-indigo-200 font-mono text-[9.5px] font-semibold">
                    Template: {m.templateName}
                  </div>
                )}
                {m.attachmentLabel && (
                  <div className="mb-1.5 inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-900/10 text-[10px] font-semibold">
                    <Paperclip className="w-3 h-3" />
                    {m.attachmentLabel}
                  </div>
                )}

                <FormattedWhatsAppText text={m.text} />

                {m.dossierUrl && (
                  <a
                    href={getFullApiUrl(m.dossierUrl)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="mt-2.5 flex items-center justify-between gap-2 p-2.5 rounded-xl bg-[#0F4C5C] text-white hover:bg-[#0A3642] transition"
                  >
                    <div className="flex items-center gap-2">
                      <FileText className="w-4 h-4 text-teal-200" />
                      <div>
                        <div className="font-semibold text-[11px]">
                          Claim Readiness Dossier (PDF)
                        </div>
                        <div className="text-[10px] text-teal-100">
                          Tap to download IRDAI packet
                        </div>
                      </div>
                    </div>
                    <Download className="w-4 h-4 shrink-0" />
                  </a>
                )}

                <div className="mt-1 flex items-center justify-end gap-1.5 text-[10px] text-slate-400">
                  {m.deliveryStatus && (
                    <span className="uppercase tracking-wider text-[9px] font-semibold text-slate-400">
                      {m.deliveryStatus}
                    </span>
                  )}
                  <span>{m.timestamp}</span>
                  {isPatient && <CheckCheck className="w-3.5 h-3.5 text-sky-600" />}
                </div>
              </div>

              {!isPatient && m.quickReplies && m.quickReplies.length > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-1.5 max-w-[88%]">
                  {m.quickReplies.map((qr) => (
                    <button
                      key={qr}
                      type="button"
                      disabled={sending}
                      onClick={() => {
                        if (qr.toLowerCase().includes("consent")) {
                          if (!dpdpConsent) onToggleDpdpConsent();
                          onSendMessage("I Consent (DPDP Act) — please proceed.");
                        } else if (qr.toLowerCase().includes("download") && m.dossierUrl) {
                          window.open(getFullApiUrl(m.dossierUrl), "_blank");
                        } else {
                          onSendMessage(qr);
                        }
                      }}
                      className="px-3 py-1 rounded-full bg-white hover:bg-teal-50 text-[#0F4C5C] border border-teal-300/80 text-[11px] font-semibold shadow-2xs transition cursor-pointer"
                    >
                      {qr}
                    </button>
                  ))}
                </div>
              )}
            </div>
          );
        })}

        {sending && (
          <div className="flex items-start">
            <div className="bg-white border border-slate-200 rounded-2xl px-3.5 py-2 text-xs text-slate-500 shadow-xs">
              CarePilot AI is checking availability & rules...
            </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Guided Frontend User Quick-Start Strip */}
      <div className="bg-white border-t border-slate-200 px-3 py-1.5 flex items-center gap-1.5 overflow-x-auto shrink-0">
        <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider shrink-0">
          Quick Ask:
        </span>
        {[
          { label: "Book Slot", msg: "I want to book an eye consultation appointment" },
          { label: "Check Insurance", msg: "Yes, I have a health insurance policy and want to check eligibility" },
          { label: "Track Status", msg: "Please show my 7-stage status and claim update" },
          { label: "Urgent Red-Flag", msg: "Meri aankh mein bahut lal aur severe pain ho raha hai" },
        ].map((chip) => (
          <button
            key={chip.label}
            type="button"
            disabled={sending}
            onClick={() => onSendMessage(chip.msg)}
            className="shrink-0 px-2.5 py-1 rounded-full bg-slate-100 hover:bg-teal-50 text-slate-700 hover:text-[#0F4C5C] border border-slate-200 text-[11px] font-medium transition cursor-pointer"
          >
            {chip.label}
          </button>
        ))}
      </div>

      {/* Composer */}
      <form
        onSubmit={handleSubmit}
        className="p-2.5 bg-slate-50 border-t border-slate-200 flex items-center gap-1.5 shrink-0"
      >
        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,image/*"
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) onUploadFile(f);
            e.target.value = "";
          }}
        />
        <button
          type="button"
          onClick={() => fileInputRef.current?.click()}
          title="Upload Prescription or Policy PDF/Image"
          className="p-2 rounded-full hover:bg-slate-200 text-slate-600 transition cursor-pointer"
        >
          <Paperclip className="w-4 h-4" />
        </button>
        <button
          type="button"
          onClick={handleAudioToggle}
          title="Simulate Hinglish Voice Note"
          className={`p-2 rounded-full transition cursor-pointer ${
            audioSim
              ? "bg-rose-100 text-rose-700"
              : "hover:bg-slate-200 text-slate-600"
          }`}
        >
          <Mic className="w-4 h-4" />
        </button>
        <input
          type="text"
          value={inputText}
          onChange={(e) => setInputText(e.target.value)}
          placeholder="Message Eye7 CarePilot in Hinglish or English..."
          className="flex-1 px-3.5 py-2 text-xs bg-white border border-slate-300 rounded-full focus:outline-none focus:ring-2 focus:ring-[#0F4C5C]"
        />
        <button
          type="submit"
          disabled={sending || !inputText.trim()}
          className="p-2.5 rounded-full bg-[#0F4C5C] hover:bg-[#0A3642] text-white transition disabled:opacity-40 cursor-pointer"
        >
          <Send className="w-4 h-4" />
        </button>
      </form>
    </section>
  );
}
