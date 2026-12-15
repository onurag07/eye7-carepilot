"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  Building2,
  Check,
  Copy,
  ExternalLink,
  FileText,
  KeyRound,
  LayoutDashboard,
  LogOut,
  MessageSquare,
  Plus,
  RefreshCw,
  RotateCcw,
  Search,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Webhook,
  X,
} from "lucide-react";
import {
  addTenantBranch,
  AIUsageLogItem,
  AuditLogItem,
  changeTenantStatus,
  createTenant,
  fetchAIUsageLogs,
  fetchAuditLogs,
  fetchCrossTenantWebhooks,
  fetchPlatformOverview,
  fetchSuperAdminChatLogs,
  fetchSuperAdminMe,
  fetchSuperAdminTemplates,
  fetchTenantBranches,
  fetchTenants,
  logImpersonation,
  logoutSuperAdmin,
  patchTenant,
  PlatformOverview,
  resetTenantQuota,
  retryWebhookDelivery,
  rotateTenantApiKey,
  rotateTenantWebhookSecret,
  SuperAdminChatLogItem,
  SuperAdminProfile,
  SuperAdminTemplateItem,
  TenantBranchItem,
  TenantRecord,
  WebhookDeliveryItem,
} from "@/lib/superAdminApi";

type SATab = "overview" | "tenants" | "onboard" | "webhooks" | "audit";

export default function SuperAdminPage() {
  const router = useRouter();
  const [admin, setAdmin] = useState<SuperAdminProfile | null>(null);
  const [activeTab, setActiveTab] = useState<SATab>("overview");

  const [overview, setOverview] = useState<PlatformOverview | null>(null);
  const [tenants, setTenants] = useState<TenantRecord[]>([]);
  const [webhooks, setWebhooks] = useState<WebhookDeliveryItem[]>([]);
  const [aiLogs, setAiLogs] = useState<AIUsageLogItem[]>([]);
  const [waTemplates, setWaTemplates] = useState<SuperAdminTemplateItem[]>([]);
  const [chatLogs, setChatLogs] = useState<SuperAdminChatLogItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);

  // Filters
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [planFilter, setPlanFilter] = useState("ALL");
  const [whTenantFilter, setWhTenantFilter] = useState("ALL");
  const [whStatusFilter, setWhStatusFilter] = useState("ALL");

  // Modals / Drawers
  const [oneTimeSecret, setOneTimeSecret] = useState<{
    title: string;
    apiKey?: string;
    webhookSecret?: string;
    demoUrl?: string;
  } | null>(null);
  const [copiedField, setCopiedField] = useState<string | null>(null);
  const [statusModalTenant, setStatusModalTenant] = useState<{
    tenant: TenantRecord;
    targetStatus: "ACTIVE" | "TRIAL" | "SUSPENDED";
  } | null>(null);
  const [statusReason, setStatusReason] = useState("");
  const [configTenant, setConfigTenant] = useState<TenantRecord | null>(null);
  const [configBranches, setConfigBranches] = useState<TenantBranchItem[]>([]);
  const [newBranchName, setNewBranchName] = useState("");
  const [newBranchCode, setNewBranchCode] = useState("");
  const [expandedAuditId, setExpandedAuditId] = useState<number | null>(null);

  // Onboarding Wizard State
  const [obName, setObName] = useState("");
  const [obSlug, setObSlug] = useState("");
  const [obCity, setObCity] = useState("");
  const [obHelpline, setObHelpline] = useState("");
  const [obPrimaryColor, setObPrimaryColor] = useState("#0F4C5C");
  const [obAccentColor, setObAccentColor] = useState("#0D9488");
  const [obPlan, setObPlan] = useState<"PILOT" | "GROWTH" | "ENTERPRISE">("PILOT");
  const [obWebhookUrl, setObWebhookUrl] = useState("");
  const [obBranchName, setObBranchName] = useState("");
  const [obBranchCode, setObBranchCode] = useState("");
  const [obDoctorName, setObDoctorName] = useState("");
  const [obFlags, setObFlags] = useState({
    enable_whatsapp_bot: true,
    enable_tpa_api: true,
    enable_ocr_vision: true,
    enable_hms_webhooks: true,
  });
  const [submitting, setSubmitting] = useState(false);

  const loadAll = useCallback(async () => {
    try {
      const [ov, tn, wh, ai, au, tpl, cl] = await Promise.all([
        fetchPlatformOverview(),
        fetchTenants({ status: statusFilter, plan_tier: planFilter, search }),
        fetchCrossTenantWebhooks(whTenantFilter, whStatusFilter),
        fetchAIUsageLogs(whTenantFilter),
        fetchAuditLogs(60, 0),
        fetchSuperAdminTemplates(whTenantFilter),
        fetchSuperAdminChatLogs(whTenantFilter),
      ]);
      setOverview(ov);
      setTenants(tn.tenants);
      setWebhooks(wh.webhooks);
      setAiLogs(ai.ai_usage_logs);
      setAuditLogs(au.audit_logs);
      setWaTemplates(tpl.templates);
      setChatLogs(cl.chat_logs);
    } catch (err: unknown) {
      if (err instanceof Error && err.message === "SA_UNAUTHORIZED") {
        router.replace("/super-admin/login");
      }
    }
  }, [statusFilter, planFilter, search, whTenantFilter, whStatusFilter, router]);

  useEffect(() => {
    (async () => {
      const me = await fetchSuperAdminMe();
      if (!me) {
        router.replace("/super-admin/login");
        return;
      }
      setAdmin(me);
    })();
  }, [router]);

  useEffect(() => {
    if (admin) loadAll();
  }, [admin, loadAll]);

  const copyText = (label: string, value: string) => {
    navigator.clipboard.writeText(value);
    setCopiedField(label);
    setTimeout(() => setCopiedField(null), 1500);
  };

  const handleLaunchDemo = async (t: TenantRecord) => {
    const res = await logImpersonation(t.id);
    window.open(res.launch_url, "_blank");
    loadAll();
  };

  const handleOpenConfig = async (t: TenantRecord) => {
    setConfigTenant({ ...t });
    const res = await fetchTenantBranches(t.id);
    setConfigBranches(res.branches);
  };

  const handleSaveConfig = async () => {
    if (!configTenant) return;
    setSubmitting(true);
    try {
      await patchTenant(configTenant.id, {
        name: configTenant.name,
        tagline: configTenant.tagline,
        helpline: configTenant.helpline,
        primary_color: configTenant.primary_color,
        accent_color: configTenant.accent_color,
        plan_tier: configTenant.plan_tier,
        ai_calls_limit: configTenant.ai_calls_limit,
        feature_flags_json: configTenant.feature_flags_json,
        hms_webhook_url: configTenant.hms_webhook_url,
      });
      setConfigTenant(null);
      await loadAll();
    } finally {
      setSubmitting(false);
    }
  };

  const handleAddBranch = async () => {
    if (!configTenant || !newBranchName.trim() || !newBranchCode.trim()) return;
    await addTenantBranch(configTenant.id, {
      code: newBranchCode,
      name: newBranchName,
      city_zone: configTenant.city,
    });
    setNewBranchName("");
    setNewBranchCode("");
    const res = await fetchTenantBranches(configTenant.id);
    setConfigBranches(res.branches);
    loadAll();
  };

  const handleFillSampleClinic = () => {
    setObName("Apex Eye Hospital — Jaipur");
    setObSlug("apex-eye-jaipur");
    setObCity("Jaipur");
    setObHelpline("(0141) 27 00 900");
    setObPrimaryColor("#7C2D12");
    setObAccentColor("#EA580C");
    setObPlan("GROWTH");
    setObWebhookUrl("https://hms.apexeye.example.com/webhooks/carepilot");
    setObBranchName("Apex Eye — Malviya Nagar Flagship");
    setObBranchCode("MALVIYA_NAGAR");
    setObDoctorName("Dr. Arvind Rathore");
  };

  const handleCreateTenant = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const res = await createTenant({
        name: obName,
        slug: obSlug,
        city: obCity || "Delhi-NCR",
        helpline: obHelpline || "(011) 40 40 40 70",
        primary_color: obPrimaryColor,
        accent_color: obAccentColor,
        plan_tier: obPlan,
        feature_flags_json: obFlags,
        hms_webhook_url: obWebhookUrl || null,
        branches: obBranchName
          ? [
              {
                code: obBranchCode || "MAIN_CENTRE",
                name: obBranchName,
                city_zone: obCity || "Main Zone",
                is_flagship: true,
                doctor_name: obDoctorName || "Dr. Chief Consultant",
              },
            ]
          : [],
      });
      setOneTimeSecret({
        title: `Onboarded ${res.tenant.name}`,
        apiKey: res.raw_api_key,
        webhookSecret: res.raw_hms_webhook_secret,
        demoUrl: res.demo_url,
      });
      setActiveTab("tenants");
      await loadAll();
    } finally {
      setSubmitting(false);
    }
  };

  if (!admin) {
    return (
      <div className="min-h-screen bg-slate-950 text-slate-300 flex items-center justify-center text-sm">
        Verifying Super Admin Control Plane session...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-100 flex flex-col">
      {/* Control Plane Header (Slate / Indigo) */}
      <header className="bg-gradient-to-r from-slate-950 via-indigo-950 to-slate-950 text-white border-b border-indigo-900/50 px-5 py-3 flex flex-wrap items-center justify-between gap-3 shadow-md">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-indigo-600/30 border border-indigo-400/40 flex items-center justify-center">
            <ShieldCheck className="w-5 h-5 text-indigo-300" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-bold text-base tracking-tight">
                CarePilot Super Admin Control Plane
              </span>
              <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-indigo-500/20 text-indigo-200 border border-indigo-400/30">
                Platform Governance
              </span>
            </div>
            <p className="text-[11px] text-slate-400">
              Multi-Tenant Hospitals • Quotas • API Keys • HMS Webhooks • Immutable Audit Trail
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <Link
            href="/clinic/eye7"
            className="text-xs px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 font-medium inline-flex items-center gap-1.5"
          >
            <ExternalLink className="w-3.5 h-3.5" />
            Clinic Workspace
          </Link>
          <div className="text-right hidden sm:block">
            <div className="text-xs font-semibold text-white">{admin.full_name}</div>
            <div className="text-[10px] text-indigo-300">{admin.email}</div>
          </div>
          <button
            onClick={() => {
              logoutSuperAdmin();
              router.replace("/super-admin/login");
            }}
            className="inline-flex items-center gap-1 text-xs px-3 py-1.5 rounded-lg bg-rose-950/70 hover:bg-rose-900 border border-rose-700/50 text-rose-100 font-semibold cursor-pointer"
          >
            <LogOut className="w-3.5 h-3.5" />
            Logout
          </button>
        </div>
      </header>

      {/* Main Shell: Sidebar + Workspace */}
      <div className="flex-1 max-w-[1640px] w-full mx-auto p-4 grid grid-cols-1 lg:grid-cols-12 gap-4">
        <aside className="lg:col-span-3 xl:col-span-2 space-y-1.5">
          {[
            { id: "overview", label: "Platform Overview", icon: LayoutDashboard },
            { id: "tenants", label: "Hospital Tenants", icon: Building2 },
            { id: "onboard", label: "Onboard New Hospital", icon: Plus },
            { id: "webhooks", label: "Webhooks & AI Usage", icon: Webhook },
            { id: "audit", label: "Security Audit Logs", icon: FileText },
          ].map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setActiveTab(item.id as SATab)}
                className={`w-full flex items-center gap-2.5 px-3.5 py-2.5 rounded-xl text-xs font-semibold transition cursor-pointer ${
                  active
                    ? "bg-indigo-600 text-white shadow-sm"
                    : "bg-white text-slate-700 hover:bg-slate-50 border border-slate-200"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </aside>

        <main className="lg:col-span-9 xl:col-span-10 space-y-4">
          {/* TAB 1: PLATFORM OVERVIEW */}
          {activeTab === "overview" && overview && (
            <div className="space-y-4">
              <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 gap-3">
                {[
                  { label: "Active Hospitals", val: `${overview.metrics.active_tenants} / ${overview.metrics.total_tenants}`, color: "text-indigo-700" },
                  { label: "Appointments", val: overview.metrics.total_appointments, color: "text-slate-900" },
                  { label: "TPA Claims", val: overview.metrics.total_claims, color: "text-teal-700" },
                  { label: "Open Escalations", val: overview.metrics.open_escalations, color: "text-rose-600" },
                  { label: "Total AI Calls", val: overview.metrics.total_ai_calls_used, color: "text-slate-900" },
                  { label: "Webhook Health", val: `${overview.metrics.webhook_success_rate_pct}%`, color: "text-emerald-700" },
                ].map((kpi) => (
                  <div key={kpi.label} className="bg-white rounded-xl border border-slate-200 p-3.5 shadow-2xs">
                    <div className="text-[11px] font-medium text-slate-500">{kpi.label}</div>
                    <div className={`text-xl font-bold mt-1 tabular-nums ${kpi.color}`}>{kpi.val}</div>
                  </div>
                ))}
              </div>

              <div className="bg-white rounded-xl border border-slate-200 shadow-2xs overflow-hidden">
                <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
                  <h2 className="text-sm font-bold text-slate-900">Tenant Usage &amp; Quota Leaderboard</h2>
                  <button
                    onClick={loadAll}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-700 hover:underline cursor-pointer"
                  >
                    <RefreshCw className="w-3.5 h-3.5" />
                    Refresh
                  </button>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                      <tr>
                        <th className="px-4 py-2.5">Clinic</th>
                        <th className="px-4 py-2.5">Plan / Status</th>
                        <th className="px-4 py-2.5">Branches / Docs</th>
                        <th className="px-4 py-2.5">AI Quota Usage</th>
                        <th className="px-4 py-2.5 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {overview.leaderboard.map((t) => {
                        const pct = Math.min(100, Math.round((t.ai_calls_used / Math.max(1, t.ai_calls_limit)) * 100));
                        return (
                          <tr key={t.id} className="hover:bg-slate-50/70">
                            <td className="px-4 py-3">
                              <div className="flex items-center gap-2">
                                <span
                                  className="w-3 h-3 rounded-full shrink-0"
                                  style={{ backgroundColor: t.primary_color }}
                                />
                                <div>
                                  <div className="font-bold text-slate-900">{t.name}</div>
                                  <div className="text-[11px] font-mono text-slate-500">/clinic/{t.slug}</div>
                                </div>
                              </div>
                            </td>
                            <td className="px-4 py-3">
                              <span className="px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 font-semibold text-[10px] mr-1">
                                {t.plan_tier}
                              </span>
                              <span
                                className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                  t.status === "ACTIVE"
                                    ? "bg-emerald-100 text-emerald-800"
                                    : t.status === "TRIAL"
                                    ? "bg-amber-100 text-amber-800"
                                    : "bg-rose-100 text-rose-800"
                                }`}
                              >
                                {t.status}
                              </span>
                            </td>
                            <td className="px-4 py-3 text-slate-700">
                              {t.branch_count} centres • {t.doctor_count} doctors
                            </td>
                            <td className="px-4 py-3 min-w-[180px]">
                              <div className="flex justify-between text-[11px] mb-1 tabular-nums">
                                <span>{t.ai_calls_used.toLocaleString()} / {t.ai_calls_limit.toLocaleString()}</span>
                                <span className="font-semibold">{pct}%</span>
                              </div>
                              <div className="h-1.5 bg-slate-200 rounded-full overflow-hidden">
                                <div className="h-full bg-indigo-600 rounded-full" style={{ width: `${pct}%` }} />
                              </div>
                            </td>
                            <td className="px-4 py-3 text-right">
                              <button
                                onClick={() => handleLaunchDemo(t)}
                                className="px-2.5 py-1 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-700 font-semibold text-[11px] cursor-pointer"
                              >
                                Launch Demo →
                              </button>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* TAB 2: HOSPITAL TENANTS DIRECTORY */}
          {activeTab === "tenants" && (
            <div className="space-y-3">
              <div className="bg-white rounded-xl border border-slate-200 p-3 flex flex-wrap items-center justify-between gap-2">
                <div className="relative flex-1 min-w-[220px]">
                  <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Search hospital name, slug, or city..."
                    className="w-full pl-8 pr-3 py-1.5 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-600"
                  />
                </div>
                <div className="flex items-center gap-1.5 flex-wrap">
                  {["ALL", "ACTIVE", "TRIAL", "SUSPENDED"].map((st) => (
                    <button
                      key={st}
                      onClick={() => setStatusFilter(st)}
                      className={`px-2.5 py-1 rounded-md text-[11px] font-semibold cursor-pointer ${
                        statusFilter === st ? "bg-indigo-600 text-white" : "bg-slate-100 text-slate-700"
                      }`}
                    >
                      {st}
                    </button>
                  ))}
                  {["ALL", "PILOT", "GROWTH", "ENTERPRISE"].map((pl) => (
                    <button
                      key={pl}
                      onClick={() => setPlanFilter(pl)}
                      className={`px-2.5 py-1 rounded-md text-[11px] font-semibold cursor-pointer ${
                        planFilter === pl ? "bg-slate-800 text-white" : "bg-slate-100 text-slate-700"
                      }`}
                    >
                      {pl}
                    </button>
                  ))}
                </div>
              </div>

              <div className="space-y-2.5">
                {tenants.map((t) => {
                  const pct = Math.min(100, Math.round((t.ai_calls_used / Math.max(1, t.ai_calls_limit)) * 100));
                  return (
                    <div
                      key={t.id}
                      className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap items-center justify-between gap-4 shadow-2xs"
                    >
                      <div className="space-y-1">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span
                            className="w-3.5 h-3.5 rounded-full border border-slate-300"
                            style={{ backgroundColor: t.primary_color }}
                          />
                          <h3 className="font-bold text-sm text-slate-900">{t.name}</h3>
                          <span className="text-[11px] font-mono bg-slate-100 px-2 py-0.5 rounded text-slate-700">
                            {t.slug}
                          </span>
                          <span className="px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 text-[10px] font-bold">
                            {t.plan_tier}
                          </span>
                          <span
                            className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                              t.status === "ACTIVE"
                                ? "bg-emerald-100 text-emerald-800"
                                : t.status === "TRIAL"
                                ? "bg-amber-100 text-amber-800"
                                : "bg-rose-100 text-rose-800"
                            }`}
                          >
                            {t.status}
                          </span>
                        </div>
                        <div className="text-xs text-slate-600">
                          {t.city} • {t.branch_count} branches • {t.doctor_count} doctors • Key Prefix:{" "}
                          <code className="font-mono text-[11px]">{t.api_key_prefix}...</code>
                        </div>
                        <div className="w-64 pt-1">
                          <div className="flex justify-between text-[10px] text-slate-500 mb-0.5 tabular-nums">
                            <span>AI Quota: {t.ai_calls_used} / {t.ai_calls_limit}</span>
                            <span>{pct}%</span>
                          </div>
                          <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden">
                            <div className="h-full bg-indigo-600 rounded-full" style={{ width: `${pct}%` }} />
                          </div>
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          onClick={() => handleLaunchDemo(t)}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold cursor-pointer"
                        >
                          <ExternalLink className="w-3.5 h-3.5" />
                          Launch Live Demo
                        </button>
                        <button
                          onClick={() => handleOpenConfig(t)}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-semibold text-slate-700 cursor-pointer"
                        >
                          <Settings className="w-3.5 h-3.5" />
                          Configure
                        </button>
                        <button
                          onClick={async () => {
                            const r = await rotateTenantApiKey(t.id);
                            setOneTimeSecret({
                              title: `Rotated API Key — ${t.name}`,
                              apiKey: r.raw_api_key,
                            });
                            loadAll();
                          }}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-amber-300 bg-amber-50 hover:bg-amber-100 text-xs font-semibold text-amber-900 cursor-pointer"
                        >
                          <KeyRound className="w-3.5 h-3.5" />
                          Rotate API Key
                        </button>
                        <button
                          onClick={() => {
                            setStatusReason("");
                            setStatusModalTenant({
                              tenant: t,
                              targetStatus: t.status === "SUSPENDED" ? "ACTIVE" : "SUSPENDED",
                            });
                          }}
                          className={`px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${
                            t.status === "SUSPENDED"
                              ? "bg-emerald-600 hover:bg-emerald-700 text-white"
                              : "bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200"
                          }`}
                        >
                          {t.status === "SUSPENDED" ? "Activate" : "Suspend"}
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* TAB 3: ONBOARD NEW HOSPITAL WIZARD */}
          {activeTab === "onboard" && (
            <form
              onSubmit={handleCreateTenant}
              className="bg-white rounded-xl border border-slate-200 p-5 space-y-5 shadow-2xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3">
                <div>
                  <h2 className="text-base font-bold text-slate-900">
                    Onboard New Hospital Tenant (Zero-Code Provisioning)
                  </h2>
                  <p className="text-xs text-slate-500">
                    Auto-generates tenant API key, HMAC webhook secret, starter branch, doctor, and live clinic URL.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={handleFillSampleClinic}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-200 text-xs font-semibold cursor-pointer"
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  Fill Sample Clinic (Apex Eye Jaipur)
                </button>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5 text-xs">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Hospital Name *</label>
                  <input
                    required
                    value={obName}
                    onChange={(e) => {
                      setObName(e.target.value);
                      if (!obSlug) {
                        setObSlug(
                          e.target.value
                            .toLowerCase()
                            .replace(/[^a-z0-9]+/g, "-")
                            .replace(/^-|-$/g, "")
                        );
                      }
                    }}
                    placeholder="Apex Eye Hospital"
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Tenant Slug *</label>
                  <input
                    required
                    value={obSlug}
                    onChange={(e) => setObSlug(e.target.value.toLowerCase())}
                    placeholder="apex-eye-jaipur"
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg font-mono"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">City</label>
                  <input
                    value={obCity}
                    onChange={(e) => setObCity(e.target.value)}
                    placeholder="Jaipur"
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Emergency Helpline</label>
                  <input
                    value={obHelpline}
                    onChange={(e) => setObHelpline(e.target.value)}
                    placeholder="(0141) 27 00 900"
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Brand Primary &amp; Accent</label>
                  <div className="flex items-center gap-2">
                    <input
                      type="color"
                      value={obPrimaryColor}
                      onChange={(e) => setObPrimaryColor(e.target.value)}
                      className="h-9 w-12 rounded border border-slate-300 cursor-pointer"
                    />
                    <input
                      type="color"
                      value={obAccentColor}
                      onChange={(e) => setObAccentColor(e.target.value)}
                      className="h-9 w-12 rounded border border-slate-300 cursor-pointer"
                    />
                    <span className="font-mono text-[11px] text-slate-500">{obPrimaryColor}</span>
                  </div>
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Plan Tier</label>
                  <select
                    value={obPlan}
                    onChange={(e) => setObPlan(e.target.value as "PILOT" | "GROWTH" | "ENTERPRISE")}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg bg-white"
                  >
                    <option value="PILOT">PILOT (500 AI calls/mo)</option>
                    <option value="GROWTH">GROWTH (5,000 AI calls/mo)</option>
                    <option value="ENTERPRISE">ENTERPRISE (50,000 AI calls/mo)</option>
                  </select>
                </div>
              </div>

              {/* Feature Flags */}
              <div className="bg-slate-50 p-3.5 rounded-xl border border-slate-200 space-y-2">
                <div className="text-xs font-semibold text-slate-800">Feature Flags</div>
                <div className="flex flex-wrap gap-4 text-xs">
                  {Object.entries(obFlags).map(([flag, val]) => (
                    <label key={flag} className="inline-flex items-center gap-1.5 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={val}
                        onChange={(e) => setObFlags((prev) => ({ ...prev, [flag]: e.target.checked }))}
                        className="accent-indigo-600"
                      />
                      <span className="font-mono text-[11px]">{flag}</span>
                    </label>
                  ))}
                </div>
              </div>

              {/* Starter Branch & Doctor */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5 text-xs">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Starter Branch Name</label>
                  <input
                    value={obBranchName}
                    onChange={(e) => setObBranchName(e.target.value)}
                    placeholder="Apex Eye — Malviya Nagar"
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Branch Code</label>
                  <input
                    value={obBranchCode}
                    onChange={(e) => setObBranchCode(e.target.value)}
                    placeholder="MALVIYA_NAGAR"
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg font-mono"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Lead Ophthalmologist</label>
                  <input
                    value={obDoctorName}
                    onChange={(e) => setObDoctorName(e.target.value)}
                    placeholder="Dr. Arvind Rathore"
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg"
                  />
                </div>
              </div>

              <div className="flex justify-end">
                <button
                  type="submit"
                  disabled={submitting}
                  className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold cursor-pointer disabled:opacity-50"
                >
                  {submitting ? "Provisioning..." : "Provision Hospital & Generate Keys"}
                </button>
              </div>
            </form>
          )}

          {/* TAB 4: CROSS-TENANT WEBHOOKS & AI USAGE */}
          {activeTab === "webhooks" && (
            <div className="space-y-4">
              <div className="bg-white rounded-xl border border-slate-200 p-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="font-bold text-slate-900">Cross-Tenant Outbound HMS Webhooks</div>
                <div className="flex items-center gap-2">
                  <select
                    value={whTenantFilter}
                    onChange={(e) => setWhTenantFilter(e.target.value)}
                    className="px-2.5 py-1 border border-slate-300 rounded-lg bg-white"
                  >
                    <option value="ALL">All Clinics</option>
                    {tenants.map((t) => (
                      <option key={t.slug} value={t.slug}>{t.slug}</option>
                    ))}
                  </select>
                  <select
                    value={whStatusFilter}
                    onChange={(e) => setWhStatusFilter(e.target.value)}
                    className="px-2.5 py-1 border border-slate-300 rounded-lg bg-white"
                  >
                    <option value="ALL">All Statuses</option>
                    <option value="DELIVERED">DELIVERED</option>
                    <option value="FAILED">FAILED</option>
                  </select>
                </div>
              </div>

              <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                    <tr>
                      <th className="px-4 py-2.5">Clinic</th>
                      <th className="px-4 py-2.5">Event</th>
                      <th className="px-4 py-2.5">Status / Attempts</th>
                      <th className="px-4 py-2.5">HMAC Signature</th>
                      <th className="px-4 py-2.5 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {webhooks.map((w) => (
                      <tr key={w.id}>
                        <td className="px-4 py-2.5 font-mono">{w.tenant_slug}</td>
                        <td className="px-4 py-2.5 font-semibold">{w.event_type}</td>
                        <td className="px-4 py-2.5">
                          <span
                            className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                              w.delivery_status === "DELIVERED"
                                ? "bg-emerald-100 text-emerald-800"
                                : "bg-rose-100 text-rose-800"
                            }`}
                          >
                            {w.delivery_status} ({w.http_status})
                          </span>
                          <span className="ml-1.5 text-slate-500">#{w.attempts}</span>
                        </td>
                        <td className="px-4 py-2.5 font-mono text-[11px] text-slate-500 truncate max-w-[200px]">
                          {w.signature_hmac}
                        </td>
                        <td className="px-4 py-2.5 text-right">
                          <button
                            onClick={async () => {
                              await retryWebhookDelivery(w.id);
                              loadAll();
                            }}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-slate-100 hover:bg-indigo-50 text-indigo-700 font-semibold cursor-pointer"
                          >
                            <RotateCcw className="w-3 h-3" />
                            Retry
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto">
                <div className="px-4 py-2.5 border-b border-slate-200 flex items-center gap-2 text-xs font-bold text-slate-900">
                  <Activity className="w-4 h-4 text-indigo-600" />
                  Recent AI Usage Metering Logs
                </div>
                <table className="w-full text-xs text-left">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                    <tr>
                      <th className="px-4 py-2">Clinic</th>
                      <th className="px-4 py-2">Endpoint / Node</th>
                      <th className="px-4 py-2">Provider / Model</th>
                      <th className="px-4 py-2">Tokens</th>
                      <th className="px-4 py-2">Latency</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {aiLogs.slice(0, 25).map((log) => (
                      <tr key={log.id}>
                        <td className="px-4 py-2 font-mono">{log.tenant_slug}</td>
                        <td className="px-4 py-2 font-medium">{log.endpoint_or_node}</td>
                        <td className="px-4 py-2 text-slate-600">{log.provider_used} / {log.model_used}</td>
                        <td className="px-4 py-2 tabular-nums">{log.est_tokens}</td>
                        <td className="px-4 py-2 tabular-nums">{log.latency_ms}ms</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto">
                <div className="px-4 py-2.5 border-b border-slate-200 flex items-center gap-2 text-xs font-bold text-slate-900">
                  <FileText className="w-4 h-4 text-teal-700" />
                  Clinic WhatsApp Templates ({waTemplates.length})
                </div>
                <table className="w-full text-xs text-left">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                    <tr>
                      <th className="px-4 py-2">Clinic</th>
                      <th className="px-4 py-2">Seq</th>
                      <th className="px-4 py-2">Template Name</th>
                      <th className="px-4 py-2">Trigger</th>
                      <th className="px-4 py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {waTemplates.slice(0, 30).map((tpl) => (
                      <tr key={tpl.id}>
                        <td className="px-4 py-2 font-mono">{tpl.tenant_slug}</td>
                        <td className="px-4 py-2 font-bold">#{tpl.sequence_order}</td>
                        <td className="px-4 py-2 font-mono text-slate-900">{tpl.name}</td>
                        <td className="px-4 py-2 text-indigo-700 font-semibold">{tpl.trigger_event}</td>
                        <td className="px-4 py-2">
                          <span
                            className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                              tpl.is_active
                                ? "bg-emerald-100 text-emerald-800"
                                : "bg-slate-200 text-slate-600"
                            }`}
                          >
                            {tpl.is_active ? "ACTIVE" : "PAUSED"}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto">
                <div className="px-4 py-2.5 border-b border-slate-200 flex items-center gap-2 text-xs font-bold text-slate-900">
                  <MessageSquare className="w-4 h-4 text-emerald-700" />
                  WhatsApp Chat Audit Trail ({chatLogs.length})
                </div>
                <table className="w-full text-xs text-left">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                    <tr>
                      <th className="px-4 py-2">Clinic</th>
                      <th className="px-4 py-2">Sender</th>
                      <th className="px-4 py-2">Template / Route</th>
                      <th className="px-4 py-2">Status</th>
                      <th className="px-4 py-2">Message Preview</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {chatLogs.slice(0, 30).map((m) => (
                      <tr key={m.id}>
                        <td className="px-4 py-2 font-mono">{m.tenant_slug}</td>
                        <td className="px-4 py-2 font-semibold">{m.sender}</td>
                        <td className="px-4 py-2 font-mono text-[11px] text-indigo-700">
                          {m.template_name || m.route || m.channel}
                        </td>
                        <td className="px-4 py-2">
                          <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-800 text-[10px] font-bold">
                            {m.delivery_status}
                          </span>
                        </td>
                        <td className="px-4 py-2 text-slate-600 truncate max-w-[340px]">
                          {m.text}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* TAB 5: SECURITY AUDIT LOGS */}
          {activeTab === "audit" && (
            <div className="bg-white rounded-xl border border-slate-200 overflow-hidden shadow-2xs">
              <div className="px-4 py-3 border-b border-slate-200 text-sm font-bold text-slate-900">
                Immutable Super Admin Security Audit Log
              </div>
              <div className="divide-y divide-slate-100">
                {auditLogs.map((a) => (
                  <div key={a.id} className="px-4 py-3 text-xs space-y-1.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 font-bold text-[10px]">
                          {a.action}
                        </span>
                        <span className="font-semibold text-slate-900">{a.admin_email}</span>
                        {a.target_tenant_slug && (
                          <span className="font-mono text-[11px] bg-slate-100 px-1.5 py-0.5 rounded">
                            target: {a.target_tenant_slug}
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="text-[11px] text-slate-400">
                          {a.created_at ? new Date(a.created_at).toLocaleString() : ""}
                        </span>
                        <button
                          onClick={() => setExpandedAuditId(expandedAuditId === a.id ? null : a.id)}
                          className="text-[11px] text-indigo-700 font-semibold hover:underline cursor-pointer"
                        >
                          {expandedAuditId === a.id ? "Hide JSON" : "Metadata"}
                        </button>
                      </div>
                    </div>
                    {expandedAuditId === a.id && (
                      <pre className="p-2.5 rounded-lg bg-slate-950 text-emerald-300 font-mono text-[11px] overflow-x-auto">
                        {JSON.stringify(a.metadata_json, null, 2)}
                      </pre>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </main>
      </div>

      {/* ONE-TIME SECRET REVEAL MODAL */}
      {oneTimeSecret && (
        <div className="fixed inset-0 z-50 bg-slate-950/70 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-lg w-full p-5 space-y-4 shadow-2xl border border-amber-300">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-amber-800 font-bold text-sm">
                <ShieldAlert className="w-5 h-5 text-amber-600" />
                {oneTimeSecret.title}
              </div>
              <button onClick={() => setOneTimeSecret(null)} className="p-1 hover:bg-slate-100 rounded cursor-pointer">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900">
              One-Time Security Reveal: Copy these secrets now. Only a SHA-256 hash is stored in the database; they cannot be viewed again.
            </div>
            {oneTimeSecret.apiKey && (
              <div className="space-y-1">
                <div className="text-[11px] font-semibold text-slate-600">X-API-Key (Raw)</div>
                <div className="flex items-center gap-2">
                  <code className="flex-1 p-2 rounded bg-slate-950 text-emerald-300 font-mono text-xs break-all">
                    {oneTimeSecret.apiKey}
                  </code>
                  <button
                    onClick={() => copyText("api", oneTimeSecret.apiKey!)}
                    className="px-2.5 py-2 rounded bg-slate-100 hover:bg-slate-200 text-xs font-semibold cursor-pointer"
                  >
                    {copiedField === "api" ? <Check className="w-4 h-4 text-emerald-600" /> : <Copy className="w-4 h-4" />}
                  </button>
                </div>
              </div>
            )}
            {oneTimeSecret.webhookSecret && (
              <div className="space-y-1">
                <div className="text-[11px] font-semibold text-slate-600">HMS Webhook Secret (HMAC)</div>
                <div className="flex items-center gap-2">
                  <code className="flex-1 p-2 rounded bg-slate-950 text-sky-300 font-mono text-xs break-all">
                    {oneTimeSecret.webhookSecret}
                  </code>
                  <button
                    onClick={() => copyText("wh", oneTimeSecret.webhookSecret!)}
                    className="px-2.5 py-2 rounded bg-slate-100 hover:bg-slate-200 text-xs font-semibold cursor-pointer"
                  >
                    {copiedField === "wh" ? <Check className="w-4 h-4 text-emerald-600" /> : <Copy className="w-4 h-4" />}
                  </button>
                </div>
              </div>
            )}
            {oneTimeSecret.demoUrl && (
              <div className="flex justify-between items-center pt-2 border-t border-slate-200">
                <a
                  href={oneTimeSecret.demoUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-xs font-bold text-indigo-700 hover:underline inline-flex items-center gap-1"
                >
                  Open Live Branded Demo ({oneTimeSecret.demoUrl}) <ExternalLink className="w-3.5 h-3.5" />
                </a>
                <button
                  onClick={() => setOneTimeSecret(null)}
                  className="px-4 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-semibold cursor-pointer"
                >
                  Done
                </button>
              </div>
            )}
          </div>
        </div>
      )}

      {/* SUSPEND / ACTIVATE MODAL */}
      {statusModalTenant && (
        <div className="fixed inset-0 z-50 bg-slate-950/60 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-md w-full p-5 space-y-3 shadow-2xl">
            <div className="flex items-center gap-2 font-bold text-sm text-slate-900">
              <AlertTriangle className="w-5 h-5 text-rose-600" />
              Confirm Status Change -&gt; {statusModalTenant.targetStatus}
            </div>
            <p className="text-xs text-slate-600">
              Clinic: <b>{statusModalTenant.tenant.name}</b> ({statusModalTenant.tenant.slug}). A reason is required for the audit trail.
            </p>
            <input
              type="text"
              value={statusReason}
              onChange={(e) => setStatusReason(e.target.value)}
              placeholder="Reason (e.g., Non-payment hold / Pilot approved)"
              className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg"
            />
            <div className="flex justify-end gap-2 pt-2">
              <button
                onClick={() => setStatusModalTenant(null)}
                className="px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-100 rounded-lg cursor-pointer"
              >
                Cancel
              </button>
              <button
                disabled={!statusReason.trim()}
                onClick={async () => {
                  await changeTenantStatus(
                    statusModalTenant.tenant.id,
                    statusModalTenant.targetStatus,
                    statusReason
                  );
                  setStatusModalTenant(null);
                  loadAll();
                }}
                className="px-4 py-1.5 text-xs font-semibold bg-rose-600 hover:bg-rose-700 text-white rounded-lg cursor-pointer disabled:opacity-40"
              >
                Confirm {statusModalTenant.targetStatus}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* CONFIGURE TENANT DRAWER */}
      {configTenant && (
        <div className="fixed inset-0 z-50 bg-slate-950/50 flex justify-end">
          <div className="bg-white w-full max-w-lg h-full overflow-y-auto p-5 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-200 pb-3">
              <div>
                <h3 className="font-bold text-sm text-slate-900">Configure {configTenant.name}</h3>
                <p className="text-[11px] font-mono text-slate-500">{configTenant.slug}</p>
              </div>
              <button onClick={() => setConfigTenant(null)} className="p-1 hover:bg-slate-100 rounded cursor-pointer">
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="space-y-3 text-xs">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Display Name</label>
                <input
                  value={configTenant.name}
                  onChange={(e) => setConfigTenant({ ...configTenant, name: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg"
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Plan Tier</label>
                  <select
                    value={configTenant.plan_tier}
                    onChange={(e) =>
                      setConfigTenant({
                        ...configTenant,
                        plan_tier: e.target.value as "PILOT" | "GROWTH" | "ENTERPRISE",
                      })
                    }
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg bg-white"
                  >
                    <option value="PILOT">PILOT</option>
                    <option value="GROWTH">GROWTH</option>
                    <option value="ENTERPRISE">ENTERPRISE</option>
                  </select>
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">AI Monthly Quota</label>
                  <input
                    type="number"
                    value={configTenant.ai_calls_limit}
                    onChange={(e) =>
                      setConfigTenant({ ...configTenant, ai_calls_limit: Number(e.target.value) })
                    }
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg"
                  />
                </div>
              </div>

              <div className="flex items-center justify-between bg-slate-50 p-2.5 rounded-lg border border-slate-200">
                <span>Used: <b>{configTenant.ai_calls_used}</b></span>
                <button
                  type="button"
                  onClick={async () => {
                    await resetTenantQuota(configTenant.id);
                    setConfigTenant({ ...configTenant, ai_calls_used: 0 });
                    loadAll();
                  }}
                  className="text-indigo-700 font-semibold hover:underline cursor-pointer"
                >
                  Reset Quota to 0
                </button>
              </div>

              <div className="space-y-1.5 bg-slate-50 p-3 rounded-lg border border-slate-200">
                <div className="font-semibold text-slate-800">Feature Flags</div>
                {Object.entries(configTenant.feature_flags_json || {}).map(([k, v]) => (
                  <label key={k} className="flex items-center justify-between cursor-pointer">
                    <span className="font-mono text-[11px]">{k}</span>
                    <input
                      type="checkbox"
                      checked={Boolean(v)}
                      onChange={(e) =>
                        setConfigTenant({
                          ...configTenant,
                          feature_flags_json: {
                            ...configTenant.feature_flags_json,
                            [k]: e.target.checked,
                          },
                        })
                      }
                      className="accent-indigo-600"
                    />
                  </label>
                ))}
              </div>

              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={async () => {
                    const r = await rotateTenantWebhookSecret(configTenant.id);
                    setOneTimeSecret({
                      title: `Rotated HMS Webhook Secret — ${configTenant.name}`,
                      webhookSecret: r.raw_hms_webhook_secret,
                    });
                  }}
                  className="px-3 py-1.5 rounded-lg border border-slate-300 text-[11px] font-semibold cursor-pointer"
                >
                  Rotate Webhook Secret
                </button>
              </div>

              {/* Branches */}
              <div className="border-t border-slate-200 pt-3 space-y-2">
                <div className="font-semibold text-slate-800">Branches ({configBranches.length})</div>
                <div className="space-y-1 max-h-36 overflow-y-auto">
                  {configBranches.map((b) => (
                    <div key={b.id} className="p-2 rounded bg-slate-50 border border-slate-200 text-[11px]">
                      <b>{b.name}</b> ({b.code}) — {b.timings}
                    </div>
                  ))}
                </div>
                <div className="flex gap-1.5">
                  <input
                    value={newBranchCode}
                    onChange={(e) => setNewBranchCode(e.target.value)}
                    placeholder="CODE"
                    className="w-24 px-2 py-1.5 border border-slate-300 rounded text-[11px] font-mono"
                  />
                  <input
                    value={newBranchName}
                    onChange={(e) => setNewBranchName(e.target.value)}
                    placeholder="New Branch Name"
                    className="flex-1 px-2 py-1.5 border border-slate-300 rounded text-[11px]"
                  />
                  <button
                    type="button"
                    onClick={handleAddBranch}
                    className="px-2.5 py-1.5 bg-slate-800 text-white rounded text-[11px] font-semibold cursor-pointer"
                  >
                    + Add
                  </button>
                </div>
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-3 border-t border-slate-200">
              <button
                onClick={() => setConfigTenant(null)}
                className="px-4 py-2 text-xs text-slate-600 hover:bg-slate-100 rounded-lg cursor-pointer"
              >
                Cancel
              </button>
              <button
                disabled={submitting}
                onClick={handleSaveConfig}
                className="px-4 py-2 text-xs font-semibold bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg cursor-pointer"
              >
                Save Changes
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
