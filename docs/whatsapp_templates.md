# Eye7 CarePilot — Meta WhatsApp Business Cloud API Template Catalog

> **Why templates are required:** Meta WhatsApp Business API permits free-form messages only within the **24-hour customer service window** following the patient's last inbound message. Any proactive notification sent after 24 hours (e.g., insurer pre-auth approval, settlement confirmation, missing document reminder, or post-op check-in) **must** use a Meta-approved Template Message.

---

## Summary Table

| # | Template Name | Category | Languages | Trigger Point in Eye7 CarePilot |
|---|---|---|---|---|
| 1 | `eye7_dpdp_consent_request` | `UTILITY` | `en`, `hi` | Before OCR scanning prescription or policy PDF |
| 2 | `eye7_appointment_confirmed` | `UTILITY` | `en`, `hi` | After `triage_booking_agent` books branch slot |
| 3 | `eye7_missing_docs_reminder` | `UTILITY` | `en`, `hi` | When 7-point audit detects missing doc (e.g., IOL Sticker) |
| 4 | `eye7_claim_forwarded_insurer` | `UTILITY` | `en`, `hi` | When Staff HITL approves & forwards autofilled packet to TPA |
| 5 | `eye7_preauth_approved` | `UTILITY` | `en`, `hi` | When Insurer approves cashless pre-authorization |
| 6 | `eye7_claim_settled` | `UTILITY` | `en`, `hi` | When final claim/reimbursement is settled (Stage 7) |
| 7 | `eye7_postop_checkin` | `UTILITY` | `en`, `hi` | Day-1 / Day-2 post-surgery follow-up check |
| 8 | `eye7_clinical_escalation_alert` | `UTILITY` | `en`, `hi` | When On-Call Ophthalmologist is assigned to red-flag alert |

---

## Template Specifications & Meta Graph API Payloads

### 1. `eye7_dpdp_consent_request` (`UTILITY`)
- **Body (`en`):**
  > Namaste {{1}}, under the Digital Personal Data Protection (DPDP) Act 2023, Eye7 Eye Hospitals requests your consent to securely scan your uploaded prescription/insurance policy for eligibility & TPA processing. No diagnosis is performed automatically.
- **Buttons:** Quick Reply: `I Consent (DPDP Act)` | `Ask Without Uploading`

### 2. `eye7_appointment_confirmed` (`UTILITY`)
- **Body (`en`):**
  > Appointment Confirmed at Eye7 Eye Hospitals!
  > Patient: {{1}}
  > Procedure: {{2}}
  > Centre: {{3}}
  > Doctor: {{4}}
  > Day & Slot: {{5}}
  > Pre-Op Note: {{6}}
- **Sample Variables:** `["Priya Sharma", "Pentacam & Specs Removal Workup", "Eye7 Indirapuram", "Dr. Neha Midha", "Sunday, 10:00 AM", "Stop soft contact lenses 5-7 days prior."]`

### 3. `eye7_missing_docs_reminder` (`UTILITY`)
- **Body (`en`):**
  > Action Needed for Claim {{1}} ({{2}}): Your claim readiness is {{3}}%. Missing document(s): {{4}}. Please reply with a photo/PDF on WhatsApp to prevent TPA rejection.
- **Buttons:** Quick Reply: `Upload Document Now` | `Call Eye7 TPA Desk`

### 4. `eye7_claim_forwarded_insurer` (`UTILITY`)
- **Body (`en`):**
  > Claim Update ({{1}}): Our Eye7 TPA Coordinator has verified your details and forwarded your auto-filled claim packet to {{2}} (Portal Ref: {{3}}). Est. Insurer Share: INR {{4}}. We will update you here in real time as soon as the insurer responds.
- **Buttons:** CTA URL: `Download Claim Dossier PDF`

### 5. `eye7_preauth_approved` (`UTILITY`)
- **Body (`en`):**
  > Good news {{1}}! Pre-Authorization for Claim {{2}} has been APPROVED by {{3}}. Approved Cashless Share: INR {{4}} | Estimated Patient Copay/OOP: INR {{5}}. Your Eye7 surgery slot is confirmed.

### 6. `eye7_claim_settled` (`UTILITY`)
- **Body (`en`):**
  > Claim Settled! Claim {{1}} for {{2}} has been SETTLED by {{3}} (Settlement Amount: INR {{4}}). Your Eye7 CarePilot lifecycle is now complete (Stage 7/7: Reimbursement Settled). Thank you for trusting Eye7 Eye Hospitals!

### 7. `eye7_postop_checkin` (`UTILITY`)
- **Body (`en`):**
  > Post-Op Day {{1}} Check-In ({{2}}): How is your vision comfort today? Please tap an option below so our Eye7 care team can assist immediately.
- **Buttons:** Quick Reply: `All Good / Comfortable` | `Mild Irritation` | `Severe Pain / Sudden Blur`

### 8. `eye7_clinical_escalation_alert` (`UTILITY`)
- **Body (`en`):**
  > URGENT Eye7 Clinical Alert: {{1}}, your symptoms have been assigned to {{2}}. Please do NOT rub your eye. Call our 24x7 Emergency Helpline immediately at (011) 40 40 40 70 or visit {{3}}.

---

## Example Meta Graph API JSON Payload (`POST /{phone_number_id}/messages`)

```json
{
  "messaging_product": "whatsapp",
  "to": "919811001101",
  "type": "template",
  "template": {
    "name": "eye7_claim_forwarded_insurer",
    "language": { "code": "en" },
    "components": [
      {
        "type": "body",
        "parameters": [
          { "type": "text", "text": "CLM-EYE7-2026-101" },
          { "type": "text", "text": "Star Health & Allied Cashless Portal" },
          { "type": "text", "text": "ROHINI-8900080247101" },
          { "type": "text", "text": "1,06,250" }
        ]
      }
    ]
  }
}
```
