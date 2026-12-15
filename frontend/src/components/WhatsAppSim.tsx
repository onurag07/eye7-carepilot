"use client";

import React, { useRef, useState } from "react";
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
import { getFullApiUrl, PatientItem } from "@/lib/api";

export interface ChatBubble {
  id: string;
  sender: "patient" | "bot" | "staff_push";
  text: string;
  timestamp: string;
  quickReplies?: string[];
  dossierUrl?: string | null;
  redFlag?: boolean;
  attachmentLabel?: string | null;
}

interface WhatsAppSimProps {
  patients: PatientItem[];
  selectedPatientId: number | null;
  onSelectPatient: (id: number | null) => void;
  messages: ChatBubble[];
  sending: boolean;
  dpdpConsent: boolean;
  onToggleDpdpConsent: () => void;
  onSendMessage: (text: string, sampleDocName?: string) => void;
  onUploadFile: (file: File) => void;
}

export default function WhatsAppSim({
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

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputText.trim() || sending) return;
    onSendMessage(inputText.trim());
    setInputText("");
  };

  const handleAudioToggle = () => {
    const next = !audioSim;
    setAudioSim(next);
    if (next) {
      setInputText(
        "Voice Note (Hinglish): Namaste, mujhe Sunday ko Indirapuram centre par Pentacam LASIK checkup book karna hai."
      );
    }
  };

  return (
    <section className="flex flex-col bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden h-[calc(100vh-132px)] min-h-[580px]">
      {/* Authentic WhatsApp Header */}
      <div className="bg-[#0F4C5C] text-white px-4 py-3 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-9 h-9 rounded-full bg-emerald-400/20 border border-emerald-300/40 flex items-center justify-center font-bold text-sm text-emerald-100 shrink-0">
            E7
          </div>
          <div className="min-w-0">
            <div className="font-semibold text-sm truncate">
              Eye7 Eye Hospitals • AI CarePilot
            </div>
            <div className="flex items-center gap-1.5 text-[11px] text-emerald-200">
              <span className="w-2 h-2 rounded-full bg-emerald-400 inline-block" />
              Online • WhatsApp Business Triage
            </div>
          </div>
        </div>

        {/* Patient Switcher */}
        <div className="flex items-center gap-1.5 shrink-0">
          <UserCheck className="w-3.5 h-3.5 text-teal-200" />
          <select
            value={selectedPatientId ?? "new"}
            onChange={(e) =>
              onSelectPatient(e.target.value === "new" ? null : Number(e.target.value))
            }
            className="bg-[#0A3642] text-white text-xs px-2 py-1 rounded border border-teal-500/40 focus:outline-none cursor-pointer"
          >
            {patients.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.patient_code})
              </option>
            ))}
            <option value="new">+ New Walk-In Patient</option>
          </select>
        </div>
      </div>

      {/* DPDP Consent & Quick Sample Attach Bar */}
      <div className="bg-slate-50 border-b border-slate-200 px-3 py-2 flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <label className="inline-flex items-center gap-1.5 cursor-pointer select-none text-slate-700 font-medium">
          <input
            type="checkbox"
            checked={dpdpConsent}
            onChange={onToggleDpdpConsent}
            className="rounded border-slate-300 text-[#0F4C5C] focus:ring-[#0F4C5C]"
          />
          <ShieldCheck className="w-3.5 h-3.5 text-[#0F4C5C]" />
          DPDP Act Consent
        </label>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            disabled={sending}
            onClick={() =>
              onSendMessage(
                "Please audit my uploaded -8.5D LASIK prescription & Star Health policy.",
                "lasik_aarav_star_health.pdf"
              )
            }
            className="inline-flex items-center gap-1 px-2 py-1 rounded bg-teal-50 hover:bg-teal-100 text-[#0F4C5C] border border-teal-200 font-medium transition cursor-pointer"
          >
            <Sparkles className="w-3 h-3" />
            Attach -8.5D LASIK Sample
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
            className="inline-flex items-center gap-1 px-2 py-1 rounded bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 font-medium transition cursor-pointer"
          >
            <FileText className="w-3 h-3" />
            Attach Cataract Sample
          </button>
        </div>
      </div>

      {/* Chat Thread */}
      <div className="flex-1 overflow-y-auto p-4 space-y-3 bg-[#ECE5DD]/55">
        {messages.map((m) => {
          const isPatient = m.sender === "patient";
          const isStaffPush = m.sender === "staff_push";
          return (
            <div
              key={m.id}
              className={`flex flex-col ${isPatient ? "items-end" : "items-start"}`}
            >
              <div
                className={`max-w-[86%] rounded-xl px-3.5 py-2.5 text-xs leading-relaxed shadow-sm ${
                  isPatient
                    ? "bg-[#D9FDD3] text-slate-900 rounded-tr-none"
                    : m.redFlag
                    ? "bg-rose-50 text-rose-950 border-2 border-rose-500 rounded-tl-none"
                    : isStaffPush
                    ? "bg-teal-50 text-slate-900 border-2 border-[#0F4C5C] rounded-tl-none"
                    : "bg-white text-slate-800 border border-slate-200 rounded-tl-none"
                }`}
              >
                {isStaffPush && (
                  <div className="mb-1 inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#0F4C5C] text-white text-[10px] font-semibold">
                    Live Staff / TPA Real-Time Update
                  </div>
                )}
                {m.attachmentLabel && (
                  <div className="mb-1.5 inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-800/10 text-[10px] font-semibold">
                    <Paperclip className="w-3 h-3" />
                    {m.attachmentLabel}
                  </div>
                )}
                <div className="whitespace-pre-line">{m.text}</div>

                {m.dossierUrl && (
                  <a
                    href={getFullApiUrl(m.dossierUrl)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="mt-2.5 flex items-center justify-between gap-2 p-2.5 rounded-lg bg-[#0F4C5C] text-white hover:bg-[#0A3642] transition"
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

                <div className="mt-1 flex items-center justify-end gap-1 text-[10px] text-slate-400">
                  <span>{m.timestamp}</span>
                  {isPatient && <CheckCheck className="w-3 h-3 text-sky-600" />}
                </div>
              </div>

              {!isPatient && m.quickReplies && m.quickReplies.length > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-1.5 max-w-[86%]">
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
                      className="px-2.5 py-1 rounded-full bg-white hover:bg-teal-50 text-[#0F4C5C] border border-teal-300 text-[11px] font-medium shadow-xs transition cursor-pointer"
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
            <div className="bg-white border border-slate-200 rounded-xl px-3.5 py-2 text-xs text-slate-500 shadow-xs">
              CarePilot AI is verifying rules...
            </div>
          </div>
        )}
      </div>

      {/* Composer */}
      <form
        onSubmit={handleSubmit}
        className="p-2.5 bg-slate-100 border-t border-slate-200 flex items-center gap-2"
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
          placeholder="Type in Hinglish or English (e.g., Sunday LASIK slot?)..."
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
