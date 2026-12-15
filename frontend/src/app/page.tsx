"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  DashboardSummary,
  fetchDashboardSummary,
  sendChatMessage,
  uploadChatDocument,
} from "@/lib/api";
import StaffDashboard, { DashboardTab } from "@/components/StaffDashboard";
import TopPitchBar, { DemoScenario } from "@/components/TopPitchBar";
import WhatsAppSim, { ChatBubble } from "@/components/WhatsAppSim";

function nowTime(): string {
  return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

const WELCOME_MSG: ChatBubble = {
  id: "welcome",
  sender: "bot",
  text:
    "Namaste! Main **Eye7 CarePilot** hoon.\n" +
    "Aap mujhse Delhi-NCR ke 6 Eye7 centres par appointment book kar sakte hain, LASIK/Cataract insurance eligibility check kar sakte hain, ya post-op care ke baare mein pooch sakte hain.\n\n" +
    "Tip: Upar **90s Pitch Triggers** mein se koi bhi scenario click karein!",
  timestamp: nowTime(),
  quickReplies: [
    "Sunday LASIK slot chahiye",
    "Check -8.5D LASIK Insurance",
    "View My 7-Stage Status",
  ],
};

export default function HomePage() {
  const [dashboard, setDashboard] = useState<DashboardSummary | null>(null);
  const [selectedPatientId, setSelectedPatientId] = useState<number | null>(null);
  const [activeTab, setActiveTab] = useState<DashboardTab>("appointments");
  const [activeScenarioId, setActiveScenarioId] = useState<string | null>(null);
  const [staffRole, setStaffRole] = useState<"TPA Coordinator" | "On-Call MD">("TPA Coordinator");
  const [dpdpConsent, setDpdpConsent] = useState<boolean>(true);
  const [messages, setMessages] = useState<ChatBubble[]>([WELCOME_MSG]);
  const [sending, setSending] = useState<boolean>(false);
  const [pulseSync, setPulseSync] = useState<boolean>(false);

  const loadDashboard = useCallback(async (triggerPulse = false) => {
    try {
      const summary = await fetchDashboardSummary();
      setDashboard(summary);
      setSelectedPatientId((prev) => prev ?? (summary.patients[0]?.id ?? null));
      if (triggerPulse) {
        setPulseSync(true);
        setTimeout(() => setPulseSync(false), 1200);
      }
    } catch (err) {
      console.error("Failed to fetch dashboard:", err);
    }
  }, []);

  useEffect(() => {
    loadDashboard(false);
    const interval = setInterval(() => loadDashboard(false), 5000);
    return () => clearInterval(interval);
  }, [loadDashboard]);

  const handleSendMessage = async (
    text: string,
    sampleDocName?: string,
    overridePatientId?: number | null
  ) => {
    const ptId = overridePatientId !== undefined ? overridePatientId : selectedPatientId;
    const userBubble: ChatBubble = {
      id: `u_${Date.now()}`,
      sender: "patient",
      text,
      timestamp: nowTime(),
      attachmentLabel: sampleDocName,
    };
    setMessages((prev) => [...prev, userBubble]);
    setSending(true);

    try {
      const pt = dashboard?.patients.find((p) => p.id === ptId);
      const res = await sendChatMessage({
        patient_id: ptId ?? undefined,
        sender_phone: pt?.phone || "+919811009999",
        text,
        dpdp_consent: dpdpConsent,
        sample_doc_name: sampleDocName,
      });

      if (res.patient_id) setSelectedPatientId(res.patient_id);

      const botBubble: ChatBubble = {
        id: `b_${Date.now()}`,
        sender: "bot",
        text: res.reply_text,
        timestamp: nowTime(),
        quickReplies: res.quick_replies,
        dossierUrl: res.dossier_url,
        redFlag: res.red_flag_detected,
      };
      setMessages((prev) => [...prev, botBubble]);

      if (res.red_flag_detected) setActiveTab("escalations");
      else if (res.route === "insurance_claim") setActiveTab("claims");
      else if (res.route === "triage_booking") setActiveTab("appointments");

      await loadDashboard(true);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `err_${Date.now()}`,
          sender: "bot",
          text: "Connection error reaching Eye7 CarePilot API. Please verify FastAPI is running on port 8000.",
          timestamp: nowTime(),
        },
      ]);
      console.error(err);
    } finally {
      setSending(false);
    }
  };

  const handleUploadFile = async (file: File) => {
    const userBubble: ChatBubble = {
      id: `u_${Date.now()}`,
      sender: "patient",
      text: `Uploaded document: ${file.name}`,
      timestamp: nowTime(),
      attachmentLabel: file.name,
    };
    setMessages((prev) => [...prev, userBubble]);
    setSending(true);

    try {
      const pt = dashboard?.patients.find((p) => p.id === selectedPatientId);
      const formData = new FormData();
      formData.append("file", file);
      if (selectedPatientId) formData.append("patient_id", String(selectedPatientId));
      formData.append("sender_phone", pt?.phone || "+919811009999");
      formData.append("dpdp_consent", String(dpdpConsent));
      formData.append("text", `Please audit my uploaded file ${file.name}`);

      const res = await uploadChatDocument(formData);
      setMessages((prev) => [
        ...prev,
        {
          id: `b_${Date.now()}`,
          sender: "bot",
          text: res.reply_text,
          timestamp: nowTime(),
          quickReplies: res.quick_replies,
          dossierUrl: res.dossier_url,
          redFlag: res.red_flag_detected,
        },
      ]);
      setActiveTab("claims");
      await loadDashboard(true);
    } finally {
      setSending(false);
    }
  };

  const handleRunScenario = async (scenario: DemoScenario) => {
    setActiveScenarioId(scenario.id);
    setActiveTab(scenario.targetTab);
    setDpdpConsent(true);

    const matchedPt = dashboard?.patients.find((p) =>
      p.name.toLowerCase().includes(scenario.patientName.toLowerCase())
    );
    const targetId = matchedPt?.id ?? selectedPatientId;
    if (targetId) setSelectedPatientId(targetId);

    setMessages([
      {
        ...WELCOME_MSG,
        id: `reset_${Date.now()}`,
        text: `Loaded Demo Scenario: **${scenario.label}** (${scenario.patientName})`,
      },
    ]);

    await handleSendMessage(scenario.message, scenario.sampleDocName, targetId);
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-100">
      <TopPitchBar
        kpis={dashboard?.kpis}
        activeScenarioId={activeScenarioId}
        onRunScenario={handleRunScenario}
        staffRole={staffRole}
        onToggleRole={() =>
          setStaffRole((r) => (r === "TPA Coordinator" ? "On-Call MD" : "TPA Coordinator"))
        }
      />

      <main className="flex-1 max-w-[1600px] w-full mx-auto p-3.5 grid grid-cols-1 lg:grid-cols-12 gap-3.5">
        {/* Left Pane (~42% width -> 5 cols) */}
        <div className="lg:col-span-5">
          <WhatsAppSim
            patients={dashboard?.patients || []}
            selectedPatientId={selectedPatientId}
            onSelectPatient={setSelectedPatientId}
            messages={messages}
            sending={sending}
            dpdpConsent={dpdpConsent}
            onToggleDpdpConsent={() => setDpdpConsent((c) => !c)}
            onSendMessage={(txt, sample) => handleSendMessage(txt, sample)}
            onUploadFile={handleUploadFile}
          />
        </div>

        {/* Right Pane (~58% width -> 7 cols) */}
        <div className="lg:col-span-7">
          <StaffDashboard
            data={dashboard}
            activeTab={activeTab}
            onTabChange={setActiveTab}
            selectedPatientId={selectedPatientId}
            onSelectPatient={setSelectedPatientId}
            onRefresh={() => loadDashboard(true)}
            pulseSync={pulseSync}
          />
        </div>
      </main>
    </div>
  );
}
