"""External B2B Multi-Tenant TPA Evaluation APIs (/api/v1/tpa/*) protected by X-Tenant-Slug + X-API-Key."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import consume_ai_quota, enforce_feature_flag, verify_tenant_api_key
from app.db.database import get_db
from app.db.models import Tenant
from app.rules.insurance_rules import (
    audit_claim_documents,
    evaluate_cataract_estimate,
    evaluate_lasik_eligibility,
)

router = APIRouter(prefix="/api/v1/tpa", tags=["tpa-v1"])


class LasikEvalRequest(BaseModel):
    sphere_od: float = 0.0
    cylinder_od: float = 0.0
    sphere_os: float = 0.0
    cylinder_os: float = 0.0
    documented_se_od: Optional[float] = None
    documented_se_os: Optional[float] = None
    injury_or_accident: bool = False
    prior_ophthalmic_surgery: bool = False
    intolerance_glasses_and_contacts: bool = False
    policy_inception_date: Optional[str] = None
    waiting_period_months: int = 24
    estimated_package_inr: int = 115000


class CataractEvalRequest(BaseModel):
    policy_inception_date: Optional[str] = None
    lens_tier: str = "PREMIUM_MULTIFOCAL"
    insurer_sub_limit_inr: int = 50000
    waiting_period_months: int = 24
    copay_pct: float = 0.0
    package_cost_override_inr: Optional[int] = None


class DocAuditRequest(BaseModel):
    procedure_type: str = "CATARACT"
    present_doc_types: List[str]


@router.post("/evaluate-lasik")
def api_evaluate_lasik(
    req: LasikEvalRequest,
    tenant: Tenant = Depends(verify_tenant_api_key),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    enforce_feature_flag(tenant, "enable_tpa_api")
    consume_ai_quota(db, tenant, "/api/v1/tpa/evaluate-lasik", latency_ms=12)
    result = evaluate_lasik_eligibility(**req.model_dump())
    return {"tenant_slug": tenant.slug, **result}


@router.post("/evaluate-cataract")
def api_evaluate_cataract(
    req: CataractEvalRequest,
    tenant: Tenant = Depends(verify_tenant_api_key),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    enforce_feature_flag(tenant, "enable_tpa_api")
    consume_ai_quota(db, tenant, "/api/v1/tpa/evaluate-cataract", latency_ms=12)
    result = evaluate_cataract_estimate(**req.model_dump())
    return {"tenant_slug": tenant.slug, **result}


@router.post("/audit-docs")
def api_audit_docs(
    req: DocAuditRequest,
    tenant: Tenant = Depends(verify_tenant_api_key),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    enforce_feature_flag(tenant, "enable_tpa_api")
    consume_ai_quota(db, tenant, "/api/v1/tpa/audit-docs", latency_ms=10)
    result = audit_claim_documents(req.procedure_type, req.present_doc_types)
    return {"tenant_slug": tenant.slug, **result}
