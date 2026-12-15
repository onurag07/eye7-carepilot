"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  DashboardSummary,
  fetchChatHistory,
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
    "• Type **Hi** for guided multi-turn triage, or tap any **90s Pitch Trigger** above.",
  timestamp: nowTime(),
  quickReplies: [
    "Book LASIK Appointment",
    "Book Cataract Checkup",
    "Check Health Insurance Claim",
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
  const hasInitializedPatient = useRef<boolean>(false);

  const loadChatForPatient = useCallback(async (ptId: number | null) => {
    if (!ptId) return;
    try {
      const history = await fetchChatHistory(ptId);
      if (history.length > 0) {
        setMessages(
          history.map((m) => ({
            id: m.id,
            sender: m.sender,
            text: m.text,
            timestamp: m.timestamp || nowTime(),
            quickReplies: m.quickReplies,
            dossierUrl: m.dossierUrl,
            redFlag: m.redFlag,
            attachmentLabel: m.attachmentLabel,
          }))
        );
      } else {
        setMessages([WELCOME_MSG]);
      }
    } catch (err) {
      console.error("Failed to fetch chat history:", err);
    }
  }, []);

  const loadDashboard = useCallback(async (triggerPulse = false) => {
    try {
      const summary = await fetchDashboardSummary();
      setDashboard(summary);
      if (!hasInitializedPatient.current && summary.patients.length > 0) {
        hasInitializedPatient.current = true;
        setSelectedPatientId(summary.patients[0].id);
      }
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
  }, [loadDashboard]);

  useEffect(() => {
    const interval = setInterval(() => {
      loadDashboard(false);
      if (selectedPatientId !== null) {
        loadChatForPatient(selectedPatientId);
      }
    }, 3500);
    return () => clearInterval(interval);
  }, [loadDashboard, loadChatForPatient, selectedPatientId]);

  const handleSelectPatient = (id: number | null) => {
    hasInitializedPatient.current = true;
    setSelectedPatientId(id);
    if (id === null) {
      setMessages([WELCOME_MSG]);
    } else {
      loadChatForPatient(id);
    }
  };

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
        sender_phone: pt?.phone || `+91981100${Math.floor(1000 + Math.random() * 8999)}`,
        text,
        dpdp_consent: dpdpConsent,
        sample_doc_name: sampleDocName,
      });

      const resolvedId = res.patient_id || ptId;
      if (resolvedId) setSelectedPatientId(resolvedId);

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
      else if (res.route === "triage_booking" && res.appointment_id) setActiveTab("appointments");

      await loadDashboard(true);
      if (resolvedId) await loadChatForPatient(resolvedId);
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
      formData.append(
        "sender_phone",
        pt?.phone || `+91981100${Math.floor(1000 + Math.random() * 8999)}`
      );
      formData.append("dpdp_consent", String(dpdpConsent));
      formData.append("text", `Please audit my uploaded file ${file.name}`);

      const res = await uploadChatDocument(formData);
      if (res.patient_id) setSelectedPatientId(res.patient_id);
      setActiveTab("claims");
      await loadDashboard(true);
      await loadChatForPatient(res.patient_id || selectedPatientId);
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

    await handleSendMessage(scenario.message, scenario.sampleDocName, targetId);
  };

  const handleStaffRefresh = async () => {
    await loadDashboard(true);
    if (selectedPatientId) {
      await loadChatForPatient(selectedPatientId);
    }
  };

  return (
    <div className="min-h-screen lg:h-screen lg:overflow-hidden flex flex-col bg-slate-100">
      <TopPitchBar
        kpis={dashboard?.kpis}
        activeScenarioId={activeScenarioId}
        onRunScenario={handleRunScenario}
        staffRole={staffRole}
        onToggleRole={() =>
          setStaffRole((r) => (r === "TPA Coordinator" ? "On-Call MD" : "TPA Coordinator"))
        }
      />

      <main className="flex-1 min-h-0 max-w-[1640px] w-full mx-auto p-3.5 grid grid-cols-1 lg:grid-cols-12 gap-3.5">
        {/* Left Pane (~42% width -> 5 cols) */}
        <div className="lg:col-span-5 min-h-0 flex flex-col">
          <WhatsAppSim
            patients={dashboard?.patients || []}
            selectedPatientId={selectedPatientId}
            onSelectPatient={handleSelectPatient}
            messages={messages}
            sending={sending}
            dpdpConsent={dpdpConsent}
            onToggleDpdpConsent={() => setDpdpConsent((c) => !c)}
            onSendMessage={(txt, sample) => handleSendMessage(txt, sample)}
            onUploadFile={handleUploadFile}
          />
        </div>

        {/* Right Pane (~58% width -> 7 cols) */}
        <div className="lg:col-span-7 min-h-0 flex flex-col">
          <StaffDashboard
            data={dashboard}
            activeTab={activeTab}
            onTabChange={setActiveTab}
            selectedPatientId={selectedPatientId}
            onSelectPatient={handleSelectPatient}
            onRefresh={handleStaffRefresh}
            pulseSync={pulseSync}
          />
        </div>
      </main>
    </div>
  );
}
