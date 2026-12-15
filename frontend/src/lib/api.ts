const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export interface InsurerPortalInfo {
  code: string;
  portal_name: string;
  tpa_desk: string;
  rohini_hospital_id: string;
  settlement_sla: string;
}

export interface BranchItem {
  id: number;
  code: string;
  name: string;
  city_zone: string;
  is_flagship: boolean;
  timings: string;
  open_days: string[];
  closed_days: string[];
  specialties: string[];
}

export interface AppointmentItem {
  id: number;
  patient_id: number;
  patient_name: string;
  patient_code: string;
  branch_id: number;
  branch_code: string;
  branch_name: string;
  branch_timings: string;
  doctor_name: string;
  procedure: string;
  scheduled_day: string;
  scheduled_slot: string;
  status: string;
  pre_op_instructions: string;
}

export interface ClaimDocItem {
  id: number;
  doc_type: string;
  status: "PRESENT" | "MISSING";
  extracted_summary: string;
}

export interface ClaimSla {
  sla_type: string;
  status: string;
  minutes_remaining: number | null;
  alert: boolean;
  label: string;
}

export interface AutofillPayload {
  portal_code: string;
  portal_name: string;
  tpa_desk: string;
  hospital_rohini_id: string;
  hospital_name: string;
  claim_ref: string;
  form_fields: Record<string, string | number>;
  attached_documents: string[];
  pending_documents: string[];
  settlement_sla: string;
}

export interface ClaimItem {
  id: number;
  claim_ref: string;
  patient_id: number;
  patient_name: string;
  patient_code: string;
  procedure_type: string;
  claim_mode: string;
  insurer_name: string;
  policy_number_masked: string;
  lens_tier: string | null;
  estimated_total_cost_inr: number;
  estimated_insurer_share_inr: number;
  estimated_patient_oop_inr: number;
  eligible: boolean;
  eligibility_summary: string;
  readiness_score_pct: number;
  status: string;
  tpa_notes: string;
  insurer_portal_code?: string;
  autofill_payload?: AutofillPayload;
  sla: ClaimSla;
  dossier_url: string;
  documents: ClaimDocItem[];
}

export interface StatusEventItem {
  id: number;
  stage: string;
  title: string;
  detail: string;
  actor: string;
  created_at: string;
}

export interface PatientItem {
  id: number;
  patient_code: string;
  name: string;
  phone: string;
  age: number;
  preferred_language: string;
  dpdp_consent: boolean;
  current_stage: string;
  clinical_summary: string;
  status_events: StatusEventItem[];
}

export interface EscalationItem {
  id: number;
  patient_id: number;
  patient_name: string;
  patient_code: string;
  branch_name: string;
  severity: string;
  symptoms: string;
  triage_summary: string;
  assigned_doctor: string | null;
  status: string;
  created_at: string;
}

export interface DashboardSummary {
  kpis: {
    avg_response_time: string;
    active_appointments: number;
    pending_tpa_reviews: number;
    clinical_alerts: number;
  };
  insurer_portals: InsurerPortalInfo[];
  branches: BranchItem[];
  appointments: AppointmentItem[];
  claims: ClaimItem[];
  patients: PatientItem[];
  escalations: EscalationItem[];
}

export interface ChatResponse {
  patient_id: number;
  patient_name?: string;
  thread_id: string;
  route: string;
  red_flag_detected: boolean;
  reply_text: string;
  quick_replies: string[];
  claim_id?: number | null;
  dossier_url?: string | null;
  escalation_id?: number | null;
  appointment_id?: number | null;
  hitl_status?: string | null;
}

export interface PersistedChatMessage {
  id: string;
  sender: "patient" | "bot" | "staff_push";
  channel: string;
  text: string;
  quickReplies?: string[];
  dossierUrl?: string | null;
  redFlag?: boolean;
  attachmentLabel?: string | null;
  timestamp: string;
}

export type HitlDecisionType =
  | "FORWARD_TO_INSURER"
  | "PRE_AUTH_APPROVED"
  | "CLAIM_SETTLED"
  | "REJECTED";

export function getFullApiUrl(path: string): string {
  if (path.startsWith("http")) return path;
  return `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
}

export async function fetchDashboardSummary(): Promise<DashboardSummary> {
  const res = await fetch(`${API_BASE}/api/dashboard/summary`, { cache: "no-store" });
  if (!res.ok) throw new Error(`Dashboard fetch failed: ${res.status}`);
  return res.json();
}

export async function fetchChatHistory(patientId: number): Promise<PersistedChatMessage[]> {
  const res = await fetch(`${API_BASE}/api/chat/history/${patientId}`, { cache: "no-store" });
  if (!res.ok) return [];
  const data = await res.json();
  return data.messages || [];
}

export async function sendChatMessage(payload: {
  patient_id?: number;
  sender_phone?: string;
  patient_name?: string;
  text: string;
  dpdp_consent: boolean;
  thread_id?: string;
  sample_doc_name?: string;
}): Promise<ChatResponse> {
  const res = await fetch(`${API_BASE}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`Chat failed: ${res.status}`);
  return res.json();
}

export async function uploadChatDocument(formData: FormData): Promise<ChatResponse> {
  const res = await fetch(`${API_BASE}/api/chat/upload`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) throw new Error(`Upload failed: ${res.status}`);
  return res.json();
}

export async function submitClaimHitl(
  claimId: number,
  decision: HitlDecisionType,
  tpaNotes: string,
  insurerPortal?: string
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/claims/${claimId}/hitl`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      decision,
      tpa_notes: tpaNotes,
      insurer_portal: insurerPortal,
    }),
  });
  if (!res.ok) throw new Error(`HITL update failed: ${res.status}`);
}

export async function resolveEscalation(
  escalationId: number,
  assignedDoctor: string,
  status: "ACKNOWLEDGED" | "RESOLVED" = "ACKNOWLEDGED"
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/dashboard/escalations/${escalationId}/resolve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ assigned_doctor: assignedDoctor, status }),
  });
  if (!res.ok) throw new Error(`Escalation resolve failed: ${res.status}`);
}
