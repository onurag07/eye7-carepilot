const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");
const STAFF_TOKEN_KEY = "eye7_staff_token";

export interface TenantBranding {
  id: number;
  slug: string;
  name: string;
  tagline: string;
  helpline: string;
  city: string;
  primary_color: string;
  accent_color: string;
  status: string;
  plan_tier: string;
}

let activeTenantSlug = "eye7";

export function setActiveTenantSlug(slug: string): void {
  activeTenantSlug = (slug || "eye7").trim().toLowerCase();
}

export function getActiveTenantSlug(): string {
  return activeTenantSlug;
}

export interface StaffProfile {
  id: number;
  tenant_id?: number;
  tenant_slug?: string;
  email: string;
  full_name: string;
  role: "TPA_COORDINATOR" | "ON_CALL_MD" | "ADMIN" | string;
  branch_code: string;
}

export interface PublicPatientItem {
  id: number;
  patient_code: string;
  name: string;
  phone: string;
}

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
  templateName?: string | null;
  deliveryStatus?: string;
  route?: string | null;
  timestamp: string;
}

export interface WhatsAppTemplateItem {
  id: number;
  tenant_id: number;
  name: string;
  category: string;
  language: string;
  trigger_event: string;
  body_text: string;
  variables_json: string[];
  buttons_json: string[];
  sequence_order: number;
  is_active: boolean;
  meta_status: string;
  created_at?: string | null;
}

export type HitlDecisionType =
  | "FORWARD_TO_INSURER"
  | "PRE_AUTH_APPROVED"
  | "CLAIM_SETTLED"
  | "REJECTED";

export function getStaffToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(STAFF_TOKEN_KEY);
}

export function setStaffToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) window.localStorage.setItem(STAFF_TOKEN_KEY, token);
  else window.localStorage.removeItem(STAFF_TOKEN_KEY);
}

function tenantHeaders(extra?: Record<string, string>): Record<string, string> {
  return {
    "X-Tenant-Slug": activeTenantSlug,
    ...(extra || {}),
  };
}

function authHeaders(extra?: Record<string, string>): Record<string, string> {
  const token = getStaffToken();
  return {
    "X-Tenant-Slug": activeTenantSlug,
    ...(extra || {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

export function getFullApiUrl(path: string): string {
  if (path.startsWith("http")) return path;
  return `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
}

export async function fetchTenantBranding(slug: string): Promise<TenantBranding> {
  const res = await fetch(`${API_BASE}/api/tenants/${encodeURIComponent(slug)}/branding`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`Clinic '${slug}' not found`);
  return res.json();
}

export async function loginStaff(
  email: string,
  password: string
): Promise<{ access_token: string; staff: StaffProfile }> {
  const res = await fetch(`${API_BASE}/api/auth/login`, {
    method: "POST",
    headers: tenantHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Invalid email or password");
  }
  const data = await res.json();
  setStaffToken(data.access_token);
  return data;
}

export async function fetchCurrentStaff(): Promise<StaffProfile | null> {
  const token = getStaffToken();
  if (!token) return null;
  const res = await fetch(`${API_BASE}/api/auth/me`, {
    headers: authHeaders(),
    cache: "no-store",
  });
  if (!res.ok) {
    setStaffToken(null);
    return null;
  }
  const data = await res.json();
  if (data.staff?.tenant_slug && data.staff.tenant_slug !== activeTenantSlug) {
    setStaffToken(null);
    return null;
  }
  return data.staff || null;
}

export function logoutStaff(): void {
  setStaffToken(null);
}

export async function fetchPublicPatients(): Promise<PublicPatientItem[]> {
  const res = await fetch(
    `${API_BASE}/api/tenants/${encodeURIComponent(activeTenantSlug)}/patients/public`,
    {
      headers: tenantHeaders(),
      cache: "no-store",
    }
  );
  if (!res.ok) return [];
  const data = await res.json();
  return data.patients || [];
}

export async function fetchDashboardSummary(): Promise<DashboardSummary> {
  const res = await fetch(`${API_BASE}/api/dashboard/summary`, {
    headers: authHeaders(),
    cache: "no-store",
  });
  if (res.status === 401 || res.status === 403) {
    setStaffToken(null);
    throw new Error("UNAUTHORIZED");
  }
  if (!res.ok) throw new Error(`Dashboard fetch failed: ${res.status}`);
  return res.json();
}

export async function fetchChatHistory(patientId: number): Promise<PersistedChatMessage[]> {
  const res = await fetch(`${API_BASE}/api/chat/history/${patientId}`, {
    headers: tenantHeaders(),
    cache: "no-store",
  });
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
    headers: tenantHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Chat failed: ${res.status}`);
  }
  return res.json();
}

export async function uploadChatDocument(formData: FormData): Promise<ChatResponse> {
  const res = await fetch(`${API_BASE}/api/chat/upload`, {
    method: "POST",
    headers: tenantHeaders(),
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
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({
      decision,
      tpa_notes: tpaNotes,
      insurer_portal: insurerPortal,
    }),
  });
  if (!res.ok) throw new Error(`HITL update failed: ${res.status}`);
}

export async function toggleClaimDoc(
  claimId: number,
  docId: number
): Promise<{ doc_status: "PRESENT" | "MISSING"; readiness_score_pct: number }> {
  const res = await fetch(`${API_BASE}/api/claims/${claimId}/docs/${docId}/toggle`, {
    method: "POST",
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error(`Doc toggle failed: ${res.status}`);
  return res.json();
}

export async function resolveEscalation(
  escalationId: number,
  assignedDoctor: string,
  status: "ACKNOWLEDGED" | "RESOLVED" = "ACKNOWLEDGED"
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/dashboard/escalations/${escalationId}/resolve`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ assigned_doctor: assignedDoctor, status }),
  });
  if (!res.ok) throw new Error(`Escalation resolve failed: ${res.status}`);
}

export async function fetchWhatsAppTemplates(): Promise<{
  can_edit: boolean;
  templates: WhatsAppTemplateItem[];
}> {
  const res = await fetch(
    `${API_BASE}/api/tenants/${encodeURIComponent(activeTenantSlug)}/whatsapp/templates`,
    {
      headers: authHeaders(),
      cache: "no-store",
    }
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Templates fetch failed: ${res.status}`);
  }
  return res.json();
}

export async function createWhatsAppTemplate(payload: {
  name: string;
  category: string;
  language: string;
  trigger_event: string;
  body_text: string;
  buttons_json: string[];
  is_active: boolean;
}): Promise<WhatsAppTemplateItem> {
  const res = await fetch(`${API_BASE}/api/whatsapp/templates`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Create template failed: ${res.status}`);
  }
  const data = await res.json();
  return data.template;
}

export async function updateWhatsAppTemplate(
  id: number,
  payload: Partial<{
    name: string;
    category: string;
    language: string;
    trigger_event: string;
    body_text: string;
    buttons_json: string[];
    is_active: boolean;
    sequence_order: number;
  }>
): Promise<WhatsAppTemplateItem> {
  const res = await fetch(`${API_BASE}/api/whatsapp/templates/${id}`, {
    method: "PATCH",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Update template failed: ${res.status}`);
  }
  const data = await res.json();
  return data.template;
}

export async function deleteWhatsAppTemplate(id: number): Promise<void> {
  const res = await fetch(`${API_BASE}/api/whatsapp/templates/${id}`, {
    method: "DELETE",
    headers: authHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Delete template failed: ${res.status}`);
  }
}

export async function reorderWhatsAppTemplates(
  orderedIds: number[]
): Promise<WhatsAppTemplateItem[]> {
  const res = await fetch(`${API_BASE}/api/whatsapp/templates/reorder`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ ordered_ids: orderedIds }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Reorder failed: ${res.status}`);
  }
  const data = await res.json();
  return data.templates || [];
}
