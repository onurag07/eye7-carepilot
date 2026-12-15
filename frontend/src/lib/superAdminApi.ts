const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");
const SUPER_ADMIN_JWT_KEY = "carepilot_super_admin_jwt";

export interface SuperAdminProfile {
  id: number;
  email: string;
  full_name: string;
  role: "super_admin";
  last_login_at: string | null;
}

export interface TenantRecord {
  id: number;
  slug: string;
  name: string;
  tagline: string;
  helpline: string;
  city: string;
  primary_color: string;
  accent_color: string;
  status: "ACTIVE" | "TRIAL" | "SUSPENDED";
  plan_tier: "PILOT" | "GROWTH" | "ENTERPRISE";
  ai_calls_limit: number;
  ai_calls_used: number;
  feature_flags_json: Record<string, boolean>;
  pricing_json: Record<string, unknown>;
  api_key_prefix: string;
  hms_webhook_url: string | null;
  contact_email: string | null;
  created_at: string | null;
  branch_count: number;
  doctor_count: number;
  appointment_count: number;
  claims_count: number;
  open_escalations: number;
}

export interface PlatformOverview {
  metrics: {
    total_tenants: number;
    active_tenants: number;
    trial_tenants: number;
    suspended_tenants: number;
    total_appointments: number;
    total_claims: number;
    open_escalations: number;
    total_ai_calls_used: number;
    webhook_success_rate_pct: number;
  };
  leaderboard: TenantRecord[];
}

export interface WebhookDeliveryItem {
  id: number;
  tenant_slug: string;
  tenant_name: string;
  event_type: string;
  target_url: string;
  payload_json: Record<string, unknown>;
  signature_hmac: string;
  delivery_status: string;
  http_status: number;
  attempts: number;
  created_at: string | null;
}

export interface AIUsageLogItem {
  id: number;
  tenant_slug: string;
  endpoint_or_node: string;
  provider_used: string;
  model_used: string;
  est_tokens: number;
  latency_ms: number;
  created_at: string | null;
}

export interface AuditLogItem {
  id: number;
  admin_email: string;
  action: string;
  target_tenant_slug: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string | null;
}

export interface TenantBranchItem {
  id: number;
  code: string;
  name: string;
  city_zone: string;
  timings: string;
  open_days: string[];
  closed_days: string[];
  specialties: string[];
}

export function getSuperAdminToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(SUPER_ADMIN_JWT_KEY);
}

export function setSuperAdminToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) window.localStorage.setItem(SUPER_ADMIN_JWT_KEY, token);
  else window.localStorage.removeItem(SUPER_ADMIN_JWT_KEY);
}

function saHeaders(extra?: Record<string, string>): Record<string, string> {
  const token = getSuperAdminToken();
  return {
    ...(extra || {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

async function saFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: saHeaders(init?.headers as Record<string, string> | undefined),
    cache: "no-store",
  });
  if (res.status === 401 || res.status === 403) {
    setSuperAdminToken(null);
    throw new Error("SA_UNAUTHORIZED");
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Super Admin API error: ${res.status}`);
  }
  return res.json();
}

export async function getSuperAdminLoginConfig(): Promise<{
  demo_mode: boolean;
  demo_email_hint: string | null;
}> {
  const res = await fetch(`${API_BASE}/api/super-admin/auth/config`, { cache: "no-store" });
  if (!res.ok) return { demo_mode: false, demo_email_hint: null };
  return res.json();
}

export async function superAdminLogin(
  email: string,
  password: string
): Promise<{ access_token: string; admin: SuperAdminProfile }> {
  const res = await fetch(`${API_BASE}/api/super-admin/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Invalid Super Admin credentials");
  }
  const data = await res.json();
  setSuperAdminToken(data.access_token);
  return data;
}

export async function fetchSuperAdminMe(): Promise<SuperAdminProfile | null> {
  const tok = getSuperAdminToken();
  if (!tok) return null;
  try {
    const data = await saFetch<{ admin: SuperAdminProfile }>("/api/super-admin/auth/me");
    return data.admin;
  } catch {
    return null;
  }
}

export function logoutSuperAdmin(): void {
  setSuperAdminToken(null);
}

export const fetchPlatformOverview = () =>
  saFetch<PlatformOverview>("/api/super-admin/overview");

export const fetchTenants = (params?: { status?: string; plan_tier?: string; search?: string }) => {
  const sp = new URLSearchParams();
  if (params?.status && params.status !== "ALL") sp.set("status", params.status);
  if (params?.plan_tier && params.plan_tier !== "ALL") sp.set("plan_tier", params.plan_tier);
  if (params?.search) sp.set("search", params.search);
  const qs = sp.toString();
  return saFetch<{ tenants: TenantRecord[] }>(`/api/super-admin/tenants${qs ? `?${qs}` : ""}`);
};

export const createTenant = (payload: Record<string, unknown>) =>
  saFetch<{
    tenant: TenantRecord;
    raw_api_key: string;
    raw_hms_webhook_secret: string;
    demo_url: string;
    one_time_warning: string;
  }>("/api/super-admin/tenants", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

export const patchTenant = (tenantId: number, payload: Record<string, unknown>) =>
  saFetch<{ tenant: TenantRecord }>(`/api/super-admin/tenants/${tenantId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

export const changeTenantStatus = (tenantId: number, status: string, reason: string) =>
  saFetch<{ tenant: TenantRecord }>(`/api/super-admin/tenants/${tenantId}/status`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status, reason }),
  });

export const rotateTenantApiKey = (tenantId: number) =>
  saFetch<{
    tenant_slug: string;
    raw_api_key: string;
    api_key_prefix: string;
    one_time_warning: string;
  }>(`/api/super-admin/tenants/${tenantId}/rotate-api-key`, { method: "POST" });

export const rotateTenantWebhookSecret = (tenantId: number) =>
  saFetch<{
    tenant_slug: string;
    raw_hms_webhook_secret: string;
    one_time_warning: string;
  }>(`/api/super-admin/tenants/${tenantId}/rotate-webhook-secret`, { method: "POST" });

export const resetTenantQuota = (tenantId: number) =>
  saFetch<{ tenant: TenantRecord }>(`/api/super-admin/tenants/${tenantId}/reset-quota`, {
    method: "POST",
  });

export const fetchTenantBranches = (tenantId: number) =>
  saFetch<{ branches: TenantBranchItem[] }>(`/api/super-admin/tenants/${tenantId}/branches`);

export const addTenantBranch = (tenantId: number, payload: Record<string, unknown>) =>
  saFetch<{ id: number; code: string; name: string }>(
    `/api/super-admin/tenants/${tenantId}/branches`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }
  );

export const fetchCrossTenantWebhooks = (tenantSlug?: string, deliveryStatus?: string) => {
  const sp = new URLSearchParams();
  if (tenantSlug && tenantSlug !== "ALL") sp.set("tenant_slug", tenantSlug);
  if (deliveryStatus && deliveryStatus !== "ALL") sp.set("delivery_status", deliveryStatus);
  const qs = sp.toString();
  return saFetch<{ webhooks: WebhookDeliveryItem[] }>(
    `/api/super-admin/webhooks${qs ? `?${qs}` : ""}`
  );
};

export const retryWebhookDelivery = (deliveryId: number) =>
  saFetch<{ id: number; delivery_status: string; attempts: number }>(
    `/api/super-admin/webhooks/${deliveryId}/retry`,
    { method: "POST" }
  );

export const fetchAIUsageLogs = (tenantSlug?: string) => {
  const qs = tenantSlug && tenantSlug !== "ALL" ? `?tenant_slug=${tenantSlug}` : "";
  return saFetch<{ ai_usage_logs: AIUsageLogItem[] }>(`/api/super-admin/ai-usage${qs}`);
};

export const fetchAuditLogs = (limit = 50, offset = 0) =>
  saFetch<{ total: number; audit_logs: AuditLogItem[] }>(
    `/api/super-admin/audit-logs?limit=${limit}&offset=${offset}`
  );

export interface SuperAdminTemplateItem {
  id: number;
  tenant_slug: string;
  tenant_name: string;
  name: string;
  category: string;
  language: string;
  trigger_event: string;
  body_text: string;
  sequence_order: number;
  is_active: boolean;
  meta_status: string;
}

export interface SuperAdminChatLogItem {
  id: number;
  tenant_slug: string;
  patient_id: number;
  thread_id: string;
  sender: string;
  channel: string;
  text: string;
  template_name?: string | null;
  template_params_json?: string[];
  delivery_status: string;
  route?: string | null;
  red_flag: boolean;
  created_at?: string | null;
}

export const fetchSuperAdminTemplates = (tenantSlug?: string) => {
  const qs = tenantSlug && tenantSlug !== "ALL" ? `?tenant_slug=${tenantSlug}` : "";
  return saFetch<{ templates: SuperAdminTemplateItem[] }>(
    `/api/super-admin/whatsapp-templates${qs}`
  );
};

export const fetchSuperAdminChatLogs = (tenantSlug?: string) => {
  const qs = tenantSlug && tenantSlug !== "ALL" ? `?tenant_slug=${tenantSlug}` : "";
  return saFetch<{ chat_logs: SuperAdminChatLogItem[] }>(
    `/api/super-admin/chat-logs${qs}`
  );
};

export const logImpersonation = (tenantId: number) =>
  saFetch<{ launch_url: string; tenant_slug: string }>(
    `/api/super-admin/tenants/${tenantId}/impersonate-log`,
    { method: "POST" }
  );
