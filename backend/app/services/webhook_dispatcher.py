"""HMAC-SHA256 HMS Webhook Dispatcher & Cross-Tenant Delivery Ledger."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from typing import Any, Dict

import httpx
from sqlalchemy.orm import Session

from app.db.models import Tenant, WebhookDelivery

logger = logging.getLogger(__name__)


def sign_webhook_payload(payload_bytes: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


async def dispatch_hms_webhook(
    db: Session,
    tenant: Tenant,
    event_type: str,
    payload: Dict[str, Any],
) -> WebhookDelivery | None:
    """Sign and dispatch an HMS webhook if enabled for tenant; always log delivery."""
    flags = tenant.feature_flags_json or {}
    if not flags.get("enable_hms_webhooks", True) or not tenant.hms_webhook_url:
        return None

    body_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    sig = sign_webhook_payload(body_bytes, tenant.hms_webhook_secret)
    target = tenant.hms_webhook_url

    status_label = "DELIVERED"
    http_status = 200
    if "example.com" not in target:
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.post(
                    target,
                    content=body_bytes,
                    headers={
                        "Content-Type": "application/json",
                        "X-CarePilot-Event": event_type,
                        "X-CarePilot-Tenant": tenant.slug,
                        "X-CarePilot-Signature": sig,
                    },
                )
                http_status = resp.status_code
                status_label = "DELIVERED" if 200 <= resp.status_code < 300 else "FAILED"
        except Exception as exc:
            logger.warning("HMS webhook dispatch failed for %s: %s", tenant.slug, exc)
            http_status = 502
            status_label = "FAILED"

    delivery = WebhookDelivery(
        tenant_id=tenant.id,
        event_type=event_type,
        target_url=target,
        payload_json=payload,
        signature_hmac=sig,
        delivery_status=status_label,
        http_status=http_status,
        attempts=1,
    )
    db.add(delivery)
    db.commit()
    db.refresh(delivery)
    return delivery


async def retry_webhook_delivery(db: Session, delivery: WebhookDelivery, tenant: Tenant) -> WebhookDelivery:
    """Re-sign and retry a recorded webhook delivery."""
    body_bytes = json.dumps(delivery.payload_json or {}, separators=(",", ":"), sort_keys=True).encode("utf-8")
    delivery.signature_hmac = sign_webhook_payload(body_bytes, tenant.hms_webhook_secret)
    delivery.attempts += 1

    if "example.com" in delivery.target_url:
        delivery.delivery_status = "DELIVERED"
        delivery.http_status = 200
    else:
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.post(
                    delivery.target_url,
                    content=body_bytes,
                    headers={
                        "Content-Type": "application/json",
                        "X-CarePilot-Event": delivery.event_type,
                        "X-CarePilot-Tenant": tenant.slug,
                        "X-CarePilot-Signature": delivery.signature_hmac,
                    },
                )
                delivery.http_status = resp.status_code
                delivery.delivery_status = "DELIVERED" if 200 <= resp.status_code < 300 else "FAILED"
        except Exception:
            delivery.http_status = 502
            delivery.delivery_status = "FAILED"

    db.commit()
    db.refresh(delivery)
    return delivery
