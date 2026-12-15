# Eye7 CarePilot — System Design Specification

**Date:** 2026-12-15  
**Target Customer:** Eye7 Eye Hospitals (Delhi-NCR)  
**Purpose:** Pitch-ready, production-structured Ophthalmology WhatsApp Triage, Multi-Branch Appointment, Health Insurance/Reimbursement Co-Pilot, and Patient Lifecycle Platform.

---

## 1. Non-Negotiable Engineering & Safety Guardrails

1. **Existing `.env` Preservation:** Never overwrite `.env`. Provide `.env.example` and `.gitignore`.
2. **Zero-Budget Deployable Architecture:**
   - Local: Docker Postgres 16 (`docker-compose.yml`) + FastAPI + Next.js.
   - Cloud: Neon/Supabase (Postgres) + Render/Koyeb (FastAPI via `render.yaml` & `backend/Dockerfile`) + Vercel (Next.js).
3. **Deterministic Business & Clinical Safety:**
   - **Zero LLM Math or Policy Guesswork:** All LASIK IRDAI eligibility (`±7.5D` spherical equivalent), cataract waiting-period & copay/out-of-pocket math, missing document checks, and TPA SLA timers execute exclusively in `backend/app/rules/insurance_rules.py`.
   - **Zero Medical Diagnosis:** Any clinical red-flag symptom (`severe eye pain`, `sudden vision loss`, `sudden blur`, `flashes`, `floaters`, `heavy redness`, `post-op discharge`, `chemical splash`, `trauma`) immediately bypasses booking/insurance flows and triggers a **Clinical Escalation** to the on-call ophthalmologist/nurse queue with an HITL alert on the Staff Dashboard.
   - **DPDP Act Readiness:** Explicit patient consent (`dpdp_consent=True`) is captured before processing uploaded policy/prescription files; `backend/app/rules/pii_guard.py` masks Aadhaar, PAN, phone numbers, and policy numbers before any external LLM call; UI displays `"Demo Sandbox — Synthetic Patient Data"`.
4. **Zero-Dependency PDF Generation:** `reportlab` (pure Python, no WeasyPrint/Cairo native OS dependencies).
5. **Graceful LLM & OCR Resilience:** `config.py` chains `Gemini -> Groq -> OpenRouter` using `.env` keys/models. If all providers are rate-limited, offline, or have placeholder keys, a deterministic fallback parser keeps the entire live demo functional.

---

## 2. Backend Architecture (`backend/app/`)

### 2.1 Configuration & LLM Factory (`config.py`)
- Uses `pydantic-settings` to load `DATABASE_URL`, `GOOGLE_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `GEMINI_REASONING_MODEL`, `GEMINI_FAST_MODEL`, `GROQ_FAST_MODEL`, `OPENROUTER_HEAVY_MODEL`, `OPENROUTER_AUTO_MODEL`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `DEMO_MODE`, `FRONTEND_URL`.
- Provides `invoke_llm_with_fallback(messages, structured_schema=None)` that attempts Gemini → Groq → OpenRouter, and returns `None` cleanly on failure so callers trigger deterministic fallback responses.

### 2.2 Database Layer (`db/database.py`, `db/models.py`, `db/seed.py`)
- **Engine & Pool:** SQLAlchemy 2.0 + `psycopg_pool.ConnectionPool` (handles both local Postgres and Neon `sslmode=require`).
- **Tables:**
  - `branches`: 6 Eye7 Delhi-NCR centres (Lajpat Nagar, Indirapuram, Shaheen Bagh, Janakpuri, Daryaganj, Rohini).
  - `doctors`: Senior ophthalmologists mapped to branches and specialties (Refractive/LASIK, Cataract & IOL, Retina, Glaucoma/Cornea).
  - `patients`: Synthetic patient profiles, phone, preferred language (`en` / `hinglish`), `dpdp_consent`.
  - `appointments`: Branch, doctor, procedure, scheduled slot, status (`scheduled`, `checked_in`, `completed`, `cancelled`).
  - `claims`: Insurer, policy number (masked in logs/UI where appropriate), procedure (`LASIK`, `Cataract`), spherical equivalent / waiting period inputs, deterministic eligibility & copay breakdown, TPA status (`draft`, `pending_docs`, `ready_for_hitl`, `approved`, `rejected`), SLA deadline.
  - `claim_docs`: Uploaded/required documents (`doc_type`, `status`: `verified` / `missing` / `pending`, `extracted_summary`).
  - `status_events`: 7-stage patient lifecycle (`1_triage`, `2_appointment_booked`, `3_clinical_eval`, `4_insurance_check`, `5_tpa_hitl_approved`, `6_surgery_scheduled`, `7_post_op_care`).
  - `escalations`: Clinical red-flag escalations (`severity`: `critical` / `urgent`, `symptoms`, `triage_summary`, `status`: `open` / `acknowledged` / `resolved`).
- **Idempotent Seeding (`seed.py`):** Seeds 6 centres, 12 doctors, and 4 realistic synthetic patient journeys on startup if empty.

### 2.3 Deterministic Rules & PII Guard (`rules/`)
- **`insurance_rules.py`:**
  - `evaluate_lasik_eligibility(spherical_eq_od, spherical_eq_os, age, stable_rx_months)`: Implements IRDAI refractive surgery guideline (`|SE| >= 7.5D` in either eye qualifies as medically necessary; `< 7.5D` flagged as cosmetic exclusion; age `< 18` or unstable Rx `< 12 months` flagged).
  - `evaluate_cataract_claim(policy_months, waiting_period_months, package_cost_inr, room_rent_eligible_inr, room_rent_chosen_inr, insurer_copay_pct, iol_cap_inr, iol_cost_inr)`: Deterministic calculation of waiting-period pass/fail, proportionate room-rent deduction, IOL sub-limit excess, insurer payout, and patient out-of-pocket estimate.
  - `evaluate_missing_docs(procedure, uploaded_doc_types)`: Returns missing mandatory documents (e.g., `Aadhaar/ID`, `Policy Copy`, `Ophthalmologist Prescription`, `Corneal Topography` for LASIK, `A-Scan Biometry` for Cataract).
  - `compute_sla_deadline(created_at, priority)`: Computes TPA review SLA (e.g., 4 hours for urgent/cashless, 24 hours standard).
- **`pii_guard.py`:**
  - `mask_pii(text)`: Masks 12-digit Aadhaar, 10-char PAN, 10-digit Indian mobile numbers, and policy IDs before external LLM calls.
  - `require_dpdp_consent(patient)`: Verifies explicit consent before OCR/claim processing.

### 2.4 Services (`services/`)
- **`ocr_extractor.py`:** Extracts refractive power (`OD`/`OS` sphere, cylinder), diagnosis, policy insurer, and waiting period from uploaded PDFs (`pypdf`) or images (Gemini Vision), with regex fallback.
- **`pdf_dossier.py`:** Uses `reportlab` to generate a structured **"Eye7 CarePilot — Claim Readiness & Reimbursement Packet"** PDF containing patient summary (DPDP-safe), clinical indication, deterministic IRDAI/copay table, document verification checklist, and TPA HITL sign-off block.
- **`whatsapp_service.py`:** Normalizes Meta WhatsApp Cloud API webhook payloads and Web Simulator inputs into a unified `NormalizedMessage` schema, and dispatches replies (via Meta Graph API when configured, or returning structured UI payloads in demo/web mode).

### 2.5 LangGraph Workflow (`graph/`)
- **`state.py`:** `CarePilotState` TypedDict + Pydantic structured intent/extraction schemas.
- **`nodes.py`:**
  - `supervisor_node`: Deterministic clinical red-flag detector runs **first**. If red flag → routes to `escalation_node`. Otherwise classifies intent (`booking`, `insurance`, `post_op`, `general`) via LLM with keyword fallback.
  - `escalation_node`: Creates `Escalation` DB row, logs `status_event`, and returns immediate emergency guidance (no diagnosis, directs to Eye7 24x7 emergency / on-call MD).
  - `booking_node`: Matches Eye7 branch & doctor, creates/updates `Appointment`, advances lifecycle to `2_appointment_booked`.
  - `insurance_node`: Checks DPDP consent, runs OCR if file attached, executes `insurance_rules.py`, creates/updates `Claim` & `ClaimDoc` rows, and pauses at HITL gate (`ready_for_hitl`) when ready for TPA submission.
  - `post_op_node`: Handles Hinglish/EN post-op medication & follow-up queries safely (escalates if discharge/pain mentioned), updates lifecycle `7_post_op_care`.
- **`workflow.py`:** `StateGraph` compiled with `PostgresSaver` checkpointer (using `psycopg_pool`) and `interrupt_before` / `interrupt()` for TPA HITL approval.

### 2.6 FastAPI Endpoints (`api/`)
- `chat.py`: `POST /api/chat` (message + optional `scenario_id` / `patient_id`), `POST /api/chat/upload` (DPDP consent + file upload for OCR), `POST /api/chat/reset/{thread_id}`.
- `whatsapp.py`: `GET /webhooks/whatsapp` (Meta hub challenge verify) and `POST /webhooks/whatsapp` (inbound Meta messages routed through the exact same LangGraph graph).
- `dashboard.py`: `GET /api/dashboard/summary` (KPIs, escalations, claims, appointments, branches, patients, 7-stage timeline), `POST /api/escalations/{id}/resolve`.
- `claims.py`: `POST /api/claims/{id}/hitl` (Approve/Reject TPA submission, resumes LangGraph / updates DB & timeline), `GET /api/claims/{id}/dossier.pdf`.

---

## 3. Frontend Architecture (`frontend/src/`)

- **Split-Screen Pitch Command Center (`page.tsx`):**
  - **`TopPitchBar.tsx`:** Eye7 CarePilot branding, `"Demo Sandbox — Synthetic Patient Data"` badge, live KPI pills, role toggle (`TPA Coordinator` / `On-Call Ophthalmologist`), and **4 One-Click Demo Scenario** buttons:
    1. *Clinical Red-Flag Escalation*
    2. *LASIK ±7.5D Eligibility & Booking*
    3. *Cataract TPA Claim + HITL + PDF*
    4. *Hinglish Post-Op Follow-up*
  - **`WhatsAppSim.tsx`:** High-fidelity WhatsApp Web simulator (Hinglish/EN messages, quick-reply chips, DPDP consent toggle/prompt, prescription/policy file upload, simulated audio-note toggle).
  - **`StaffDashboard.tsx`:** 4-tab Hospital Command Center (**Escalations**, **TPA Claims Queue**, **Branch Appointments**, **Patient Lifecycle**) that auto-syncs after every WhatsApp turn and polls every 5s.
  - **`PatientTimeline.tsx`:** Visual 7-stage patient lifecycle tracker.
  - **`ClaimReviewModal.tsx`:** HITL TPA review drawer showing deterministic copay math, missing doc flags, Approve/Reject actions, and 1-click PDF Dossier download.

---

## 4. Verification Strategy
- **Backend Unit & Workflow Tests (`pytest`):**
  - `tests/test_insurance_rules.py`: IRDAI `±7.5D` boundary tests (`-7.25D` vs `-7.50D` vs `-8.25D`), cataract waiting-period & proportionate room-rent/IOL copay math, missing doc checklist, SLA calculation.
  - `tests/test_workflow.py`: Clinical red-flag bypass & escalation creation, DPDP consent gate, deterministic offline fallback, and HITL pause/resume flow.
- **Frontend Build & Typecheck:** `npm run build` / `tsc --noEmit`.
- **End-to-End Smoke Verification:** Boot FastAPI + Next.js (and Docker Postgres if available), trigger all 4 demo scenarios, verify DB updates, HITL claim approval, and PDF dossier download.
