"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { ShieldAlert } from "lucide-react";
import {
  DashboardSummary,
  fetchChatHistory,
  fetchCurrentStaff,
  fetchDashboardSummary,
  fetchPublicPatients,
  fetchTenantBranding,
  logoutStaff,
  PublicPatientItem,
  sendChatMessage,
  setActiveTenantSlug,
  StaffProfile,
  TenantBranding,
  uploadChatDocument,
} from "@/lib/api";
import StaffDashboard, { DashboardTab } from "@/components/StaffDashboard";
import StaffLoginCard from "@/components/StaffLoginCard";
import TopPitchBar, { DemoScenario, ViewMode } from "@/components/TopPitchBar";
import WhatsAppSim, { ChatBubble } from "@/components/WhatsAppSim";

function nowTime(): string {
  return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function buildWelcomeMsg(clinicName: string): ChatBubble {
  return {
    id: "welcome",
    sender: "bot",
    text:
      `Namaste! Main **${clinicName} CarePilot** hoon.\n` +
      "Aap mujhse appointment book kar sakte hain, LASIK/Cataract insurance eligibility check kar sakte hain, ya post-op care ke baare mein pooch sakte hain.\n\n" +
      "• Use **Quick Ask** below, type **Hi**, or tap any **Pitch Scenario** above!",
    timestamp: nowTime(),
    quickReplies: [
      "Book LASIK Appointment",
      "Book Cataract Checkup",
      "Check Health Insurance Claim",
    ],
  };
}

interface ClinicWorkspaceProps {
  initialSlug?: string;
}

export default function ClinicWorkspace({
  initialSlug = "eye7",
}: ClinicWorkspaceProps) {
  const clinicSlug = initialSlug.trim().toLowerCase() || "eye7";
  const [branding, setBranding] = useState<TenantBranding | null>(null);
  const [staff, setStaff] = useState<StaffProfile | null>(null);
  const [authChecked, setAuthChecked] = useState<boolean>(false);
  const [viewMode, setViewMode] = useState<ViewMode>("split");

  const [publicPatients, setPublicPatients] = useState<PublicPatientItem[]>([]);
  const [dashboard, setDashboard] = useState<DashboardSummary | null>(null);
  const [selectedPatientId, setSelectedPatientId] = useState<number | null>(null);
  const [activeTab, setActiveTab] = useState<DashboardTab>("appointments");
  const [activeScenarioId, setActiveScenarioId] = useState<string | null>(null);
  const [dpdpConsent, setDpdpConsent] = useState<boolean>(true);
  const [messages, setMessages] = useState<ChatBubble[]>([
    buildWelcomeMsg("Eye7 Eye Hospitals"),
  ]);
  const [sending, setSending] = useState<boolean>(false);
  const [pulseSync, setPulseSync] = useState<boolean>(false);
  const hasInitializedPatient = useRef<boolean>(false);

  const loadPublicPatients = useCallback(async () => {
    try {
      const list = await fetchPublicPatients();
      setPublicPatients(list);
      if (!hasInitializedPatient.current && list.length > 0) {
        hasInitializedPatient.current = true;
        setSelectedPatientId(list[0].id);
      }
    } catch (err) {
      console.error("Failed to fetch public patients:", err);
    }
  }, []);

  const loadChatForPatient = useCallback(
    async (ptId: number | null, clinicNameOverride?: string) => {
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
              templateName: m.templateName,
              deliveryStatus: m.deliveryStatus,
            }))
          );
        } else {
          setMessages([
            buildWelcomeMsg(
              clinicNameOverride || branding?.name || "Eye7 Eye Hospitals"
            ),
          ]);
        }
      } catch (err) {
        console.error("Failed to fetch chat history:", err);
      }
    },
    [branding?.name]
  );

  const loadDashboard = useCallback(
    async (triggerPulse = false) => {
      if (!staff) return;
      try {
        const summary = await fetchDashboardSummary();
        setDashboard(summary);
        if (triggerPulse) {
          setPulseSync(true);
          setTimeout(() => setPulseSync(false), 1200);
        }
      } catch (err: unknown) {
        if (err instanceof Error && err.message === "UNAUTHORIZED") {
          setStaff(null);
          setDashboard(null);
        } else {
          console.error("Failed to fetch dashboard:", err);
        }
      }
    },
    [staff]
  );

  // Sync active tenant slug from SEO path route (/clinic/[slug] or / -> eye7)
  useEffect(() => {
    setActiveTenantSlug(clinicSlug);
    hasInitializedPatient.current = false;
    setSelectedPatientId(null);

    (async () => {
      try {
        const b = await fetchTenantBranding(clinicSlug);
        setBranding(b);
        setMessages([buildWelcomeMsg(b.name)]);
      } catch {
        setBranding(null);
      }
      await loadPublicPatients();
      const me = await fetchCurrentStaff();
      setStaff(me);
      setAuthChecked(true);
    })();
  }, [clinicSlug, loadPublicPatients]);

  useEffect(() => {
    if (staff) {
      loadDashboard(false);
    }
  }, [staff, loadDashboard]);

  // Real-time poll for WhatsApp history & authenticated Staff Dashboard
  useEffect(() => {
    const interval = setInterval(() => {
      loadPublicPatients();
      if (staff) {
        loadDashboard(false);
      }
      if (selectedPatientId !== null) {
        loadChatForPatient(selectedPatientId);
      }
    }, 3500);
    return () => clearInterval(interval);
  }, [staff, loadDashboard, loadPublicPatients, loadChatForPatient, selectedPatientId]);

  const handleSelectPatient = (id: number | null) => {
    hasInitializedPatient.current = true;
    setSelectedPatientId(id);
    if (id === null) {
      setMessages([buildWelcomeMsg(branding?.name || "Eye7 Eye Hospitals")]);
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
      const pt = publicPatients.find((p) => p.id === ptId);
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
      else if (res.route === "triage_booking" && res.appointment_id)
        setActiveTab("appointments");

      await loadPublicPatients();
      if (staff) await loadDashboard(true);
      if (resolvedId) await loadChatForPatient(resolvedId);
    } catch (err: unknown) {
      const msg =
        err instanceof Error ? err.message : "Connection error reaching CarePilot API.";
      setMessages((prev) => [
        ...prev,
        {
          id: `err_${Date.now()}`,
          sender: "bot",
          text: msg,
          timestamp: nowTime(),
        },
      ]);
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
      const pt = publicPatients.find((p) => p.id === selectedPatientId);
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
      await loadPublicPatients();
      if (staff) await loadDashboard(true);
      await loadChatForPatient(res.patient_id || selectedPatientId);
    } finally {
      setSending(false);
    }
  };

  const handleRunScenario = async (scenario: DemoScenario) => {
    setActiveScenarioId(scenario.id);
    setActiveTab(scenario.targetTab);
    setDpdpConsent(true);

    const matchedPt = publicPatients.find((p) =>
      p.name.toLowerCase().includes(scenario.patientName.toLowerCase())
    );
    const targetId = matchedPt?.id ?? selectedPatientId;
    if (targetId) setSelectedPatientId(targetId);

    await handleSendMessage(scenario.message, scenario.sampleDocName, targetId);
  };

  const handleStaffRefresh = async () => {
    if (staff) await loadDashboard(true);
    if (selectedPatientId !== null) {
      await loadChatForPatient(selectedPatientId);
    }
  };

  const handleLogout = () => {
    logoutStaff();
    setStaff(null);
    setDashboard(null);
  };

  return (
    <div className="min-h-screen lg:h-screen lg:overflow-hidden flex flex-col bg-slate-100">
      <TopPitchBar
        branding={branding}
        kpis={dashboard?.kpis}
        activeScenarioId={activeScenarioId}
        onRunScenario={handleRunScenario}
        staff={staff}
        onLogout={handleLogout}
        viewMode={viewMode}
        onViewModeChange={setViewMode}
      />

      {branding?.status === "SUSPENDED" && (
        <div className="bg-rose-600 text-white px-4 py-2 text-xs font-semibold flex items-center justify-center gap-2 shrink-0">
          <ShieldAlert className="w-4 h-4" />
          Tenant account &ldquo;{branding.name}&rdquo; is currently SUSPENDED by Platform Super Admin. All clinic APIs return 403.
        </div>
      )}

      <main className="flex-1 min-h-0 max-w-[1640px] w-full mx-auto p-3.5 grid grid-cols-1 lg:grid-cols-12 gap-3.5">
        {viewMode !== "staff" && (
          <div
            className={`${
              viewMode === "patient" ? "lg:col-span-8 lg:col-start-3" : "lg:col-span-5"
            } min-h-0 flex flex-col`}
          >
            <WhatsAppSim
              branding={branding}
              patients={publicPatients}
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
        )}

        {viewMode !== "patient" && (
          <div
            className={`${
              viewMode === "staff" ? "lg:col-span-10 lg:col-start-2" : "lg:col-span-7"
            } min-h-0 flex flex-col`}
          >
            {!authChecked ? (
              <section className="flex-1 bg-white rounded-2xl border border-slate-200 p-8 flex items-center justify-center text-sm text-slate-500">
                Verifying staff session...
              </section>
            ) : !staff ? (
              <StaffLoginCard
                clinicSlug={clinicSlug}
                clinicName={branding?.name || "Eye7 Eye Hospitals"}
                onLoggedIn={(loggedStaff) => {
                  setStaff(loggedStaff);
                }}
              />
            ) : (
              <StaffDashboard
                data={dashboard}
                activeTab={activeTab}
                onTabChange={setActiveTab}
                selectedPatientId={selectedPatientId}
                onSelectPatient={handleSelectPatient}
                onRefresh={handleStaffRefresh}
                pulseSync={pulseSync}
                staffRole={staff.role}
                clinicName={branding?.name || "Eye7 Eye Hospitals"}
              />
            )}
          </div>
        )}
      </main>
    </div>
  );
}
