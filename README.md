# Eye7 CarePilot

**Ophthalmology WhatsApp Triage, Multi-Branch Appointment, Health Insurance/Reimbursement Co-Pilot & Patient Lifecycle Platform** built for **Eye7 Eye Hospitals (Delhi-NCR)**.

> **Demo Sandbox Notice:** All pre-seeded patient records are synthetic. Deterministic IRDAI & clinical safety rules run in pure Python without LLM math or medical diagnosis.

---

## Architecture

```mermaid
flowchart LR
    WA["WhatsApp Cloud API / Web Simulator"] --> API["FastAPI Backend"]
    API --> PG["PostgreSQL 16 / Neon (SQLAlchemy + LangGraph PostgresSaver)"]
    API --> SUP["Deterministic Supervisor & Red-Flag Guard"]
    SUP -->|Emergency Red-Flag| ESC["Clinical Escalation + On-Call MD Alert"]
    SUP -->|Booking / Triage| BOOK["6-Centre Branch & Doctor Scheduler"]
    SUP -->|Insurance / TPA| INS["DPDP Consent + PII Guard + OCR + Deterministic Rules"]
    INS -->|HITL Gate| TPA["Staff TPA Review & ReportLab PDF Dossier"]
    SUP -->|Lifecycle| LIFE["7-Stage Patient Lifecycle Tracker"]
    API --> UI["Next.js Split-Screen Pitch Command Center"]
```

---

## Key Safety & Engineering Guarantees

1. **Zero LLM Math or Policy Guesswork:** All IRDAI LASIK (`±7.5D` spherical equivalent) checks, Cataract 24-month waiting period & sub-limit copay math, 7-document readiness audits, and IRDAI Cashless SLA timers (1h initial / 3h discharge) execute in pure Python (`backend/app/rules/insurance_rules.py`).
2. **Zero Medical Diagnosis:** Any urgent symptom (`severe pain`, `achanak dhundhla`, `vision loss`, `khoon`, `bahut lal`, `flashes`) bypasses booking/insurance and triggers an immediate Clinical Escalation with Eye7 helpline `(011) 40 40 40 70`.
3. **DPDP Act Readiness:** Explicit patient consent before file OCR + regex PII masking (`pii_guard.py`) before external LLM calls.
4. **Graceful LLM Fallback:** Chains `Gemini -> Groq -> OpenRouter` and falls back to deterministic parsers if keys are missing/rate-limited.
5. **Zero-Dependency PDFs:** Uses `reportlab` (pure Python).

---

## Local Quickstart

### 1. Start PostgreSQL
```bash
docker compose up -d postgres
```

### 2. Backend Setup
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000` for the **Split-Screen Pitch Command Center**.

---

## ₹0 Cloud Deployment (Neon + Render + Vercel)

1. **PostgreSQL (Neon):** Create a free project on [neon.tech](https://neon.tech) and copy the connection string (`?sslmode=require`).
2. **Backend (Render):** Push repo to GitHub → connect **Blueprint** (`render.yaml`) or Docker Web Service (`rootDir: backend`) on [render.com](https://render.com) → set `DATABASE_URL`, LLM keys, and `FRONTEND_URL`.
3. **Frontend (Vercel):** Import repo on [vercel.com](https://vercel.com) → set Root Directory to `frontend` → set `NEXT_PUBLIC_API_URL=https://<your-render-service>.onrender.com` → Deploy.
4. **Live WhatsApp Webhook (Optional):** Point Meta WhatsApp Cloud API webhook to `https://<your-render-service>.onrender.com/webhooks/whatsapp` with verify token `eye7_carepilot_verify_2026`.
