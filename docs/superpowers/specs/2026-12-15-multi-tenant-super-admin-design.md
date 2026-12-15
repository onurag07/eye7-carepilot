# CarePilot — Multi-Tenant Foundation & Super Admin Control Plane Design

**Date:** 2026-12-15  
**Scope:** Multi-tenant clinic isolation (`eye7`, `vision-plus-noida`, dynamically onboarded hospitals) + isolated **Super Admin Control Plane** (`/api/super-admin/*` and `/super-admin/*`).

---

## 1. Security & Control-Plane Isolation Principles

1. **Existing `.env` Preservation:** `.env` is never overwritten. `.env.example` documents `SUPER_ADMIN_EMAIL`, `SUPER_ADMIN_PASSWORD`, and `SUPER_ADMIN_JWT_SECRET`; `config.py` provides safe dev fallbacks if absent.
2. **Strict Control-Plane Isolation:**
   - Super Admin authentication uses `PyJWT` (`HS256`, `role="super_admin"`, `exp`) signed with `SUPER_ADMIN_JWT_SECRET`, and `bcrypt` password hashing.
   - Completely isolated from tenant `X-Tenant-Slug`, `X-API-Key`, and clinic `StaffUser` tokens.
   - Every `/api/super-admin/*` endpoint (except `/api/super-admin/auth/login`) enforces `require_super_admin`.
3. **Tenant Enforcement Hooks (`deps.py`):**
   - `SUSPENDED` tenants receive `403 Forbidden` (`{"detail": "Tenant account is suspended"}`) across chat, WhatsApp webhook, dashboard, and `/api/v1/tpa/*`.
   - Disabled feature flags (`enable_whatsapp_bot`, `enable_tpa_api`, `enable_ocr_vision`, `enable_hms_webhooks`) return `403 Forbidden`.
   - Exceeded AI quotas (`ai_calls_used >= ai_calls_limit`) return `429 Too Many Requests`.
4. **One-Time Secret Visibility:** On tenant creation or key/secret rotation, raw secrets are returned **once** in the API response; PostgreSQL stores only SHA-256 (`api_key_hash`) + prefix (`api_key_prefix`).

---

## 2. Database Schema

### New & Extended Tables (`backend/app/db/models.py`)
- **`tenants`:** `id`, `slug` (unique), `name`, `tagline`, `helpline`, `city`, `primary_color`, `accent_color`, `status` (`ACTIVE` | `TRIAL` | `SUSPENDED`), `plan_tier` (`PILOT` | `GROWTH` | `ENTERPRISE`), `ai_calls_limit` (`500`/`5000`/`50000`), `ai_calls_used`, `feature_flags_json`, `pricing_json`, `api_key_hash`, `api_key_prefix`, `hms_webhook_url`, `hms_webhook_secret`, `contact_email`, `created_at`.
- **`super_admins`:** `id`, `email` (unique), `password_hash`, `full_name`, `is_active`, `last_login_at`, `created_at`.
- **`super_admin_audit_logs`:** `id`, `admin_email`, `action`, `target_tenant_slug`, `metadata_json`, `created_at`.
- **`ai_usage_logs`:** `id`, `tenant_id`, `endpoint_or_node`, `provider_used`, `model_used`, `est_tokens`, `latency_ms`, `created_at`.
- **`webhook_deliveries`:** `id`, `tenant_id`, `event_type`, `target_url`, `payload_json`, `signature_hmac`, `delivery_status`, `http_status`, `attempts`, `created_at`.
- **Tenant Scoping (`tenant_id` FK):** Added to `branches`, `doctors`, `patients`, `appointments`, `claims`, `escalations`, `chat_messages`, and `staff_users`.

### Idempotent Seed (`backend/app/db/seed.py`)
- Seeds `super_admins` from `.env` (`SUPER_ADMIN_EMAIL` / `SUPER_ADMIN_PASSWORD`).
- Seeds Tenant 1: **`eye7`** (Eye7 Eye Hospitals, 6 Delhi-NCR centres, 8 doctors, 4 synthetic patient journeys, 3 staff accounts).
- Seeds Tenant 2: **`vision-plus-noida`** (VisionPlus Eye Institute — Noida, Sector 18 + Greater Noida branches, doctors, sample patient & claim, staff account) so `?clinic=vision-plus-noida` and cross-tenant isolation work out-of-the-box.

---

## 3. Backend Routes

- **Super Admin Auth (`super_admin_auth.py`):**
  - `POST /api/super-admin/auth/login`
  - `GET /api/super-admin/auth/me`
- **Super Admin Control Plane (`super_admin.py`):**
  - `GET /api/super-admin/overview`
  - `GET /api/super-admin/tenants`
  - `POST /api/super-admin/tenants`
  - `PATCH /api/super-admin/tenants/{tenant_id}`
  - `POST /api/super-admin/tenants/{tenant_id}/status`
  - `POST /api/super-admin/tenants/{tenant_id}/rotate-api-key`
  - `POST /api/super-admin/tenants/{tenant_id}/rotate-webhook-secret`
  - `POST /api/super-admin/tenants/{tenant_id}/reset-quota`
  - `GET /api/super-admin/tenants/{tenant_id}/branches` & `POST /api/super-admin/tenants/{tenant_id}/branches`
  - `GET /api/super-admin/webhooks` & `POST /api/super-admin/webhooks/{delivery_id}/retry`
  - `GET /api/super-admin/audit-logs`
  - `POST /api/super-admin/tenants/{tenant_id}/impersonate-log`
- **B2B TPA v1 (`tpa_v1.py`):**
  - `POST /api/v1/tpa/evaluate-lasik`
  - `POST /api/v1/tpa/evaluate-cataract`
  - `POST /api/v1/tpa/audit-docs`
- **Public Clinic Branding (`chat.py`):**
  - `GET /api/tenant/branding` (resolves `?clinic=` / `X-Tenant-Slug`, returns public colors/name/tagline/helpline).

---

## 4. Frontend Control Plane & Dynamic Clinic Branding

- **`/super-admin/login`:** Slate/Indigo executive sign-in page with dev hint when `demo_mode=true`.
- **`/super-admin`:** 5-tab Control Plane (`Platform Overview`, `Hospital Tenants`, `Onboard New Hospital`, `Webhooks & AI Usage`, `Security Audit Logs`) backed by dedicated `frontend/src/lib/superAdminApi.ts`.
- **`/` (`?clinic=<slug>`):** Dynamically loads clinic branding, colors, helpline, and tenant-scoped patients/dashboard; includes subtle `"Super Admin"` link in `TopPitchBar.tsx`.
