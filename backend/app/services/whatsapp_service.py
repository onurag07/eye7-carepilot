"""Meta WhatsApp Cloud API adapter + normalized message schema shared with Web Simulator."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import httpx
from pydantic import BaseModel

from app.config import get_settings

logger = logging.getLogger(__name__)


class NormalizedMessage(BaseModel):
    """Unified inbound message contract for Web Simulator & Meta WhatsApp Webhook."""

    sender_phone: str
    patient_id: Optional[int] = None
    text: str
    channel: str = "web_sim"  # web_sim | whatsapp_cloud
    dpdp_consent: bool = False
    attachment_name: Optional[str] = None
    attachment_extracted: Optional[Dict[str, Any]] = None
    thread_id: Optional[str] = None


def parse_meta_webhook_payload(payload: Dict[str, Any]) -> List[NormalizedMessage]:
    """Extract normalized text messages from Meta WhatsApp Cloud API webhook JSON."""
    messages: List[NormalizedMessage] = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for msg in value.get("messages", []):
                sender = msg.get("from", "")
                msg_type = msg.get("type", "text")
                text = ""
                if msg_type == "text":
                    text = msg.get("text", {}).get("body", "")
                elif msg_type == "interactive":
                    inter = msg.get("interactive", {})
                    text = inter.get("button_reply", {}).get("title") or inter.get("list_reply", {}).get("title") or ""
                if sender and text:
                    messages.append(
                        NormalizedMessage(
                            sender_phone=f"+{sender}" if not sender.startswith("+") else sender,
                            text=text,
                            channel="whatsapp_cloud",
                            thread_id=f"wa_{sender}",
                        )
                    )
    return messages


async def send_whatsapp_cloud_message(to_phone: str, body_text: str) -> bool:
    """Dispatch reply via Meta WhatsApp Cloud API when credentials are configured."""
    settings = get_settings()
    token = settings.WHATSAPP_ACCESS_TOKEN
    phone_id = settings.WHATSAPP_PHONE_NUMBER_ID
    if not token or not phone_id or token.startswith("your_"):
        logger.info("WhatsApp Cloud API credentials not set; skipping outbound HTTP dispatch.")
        return False

    url = f"https://graph.facebook.com/v20.0/{phone_id}/messages"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    payload = {
        "messaging_product": "whatsapp",
        "to": to_phone.lstrip("+"),
        "type": "text",
        "text": {"body": body_text[:4096]},
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
            return resp.status_code in (200, 201)
    except Exception as exc:
        logger.warning("WhatsApp Cloud API send failed: %s", exc)
        return False
