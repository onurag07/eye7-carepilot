"""Meta WhatsApp Cloud API adapter + normalized message schema + template dispatcher."""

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
    """Extract normalized text, interactive button, and media messages from Meta webhook JSON."""
    messages: List[NormalizedMessage] = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            contacts = {c.get("wa_id"): c.get("profile", {}).get("name") for c in value.get("contacts", [])}
            for msg in value.get("messages", []):
                sender = msg.get("from", "")
                msg_type = msg.get("type", "text")
                text = ""
                attachment_name = None
                if msg_type == "text":
                    text = msg.get("text", {}).get("body", "")
                elif msg_type == "interactive":
                    inter = msg.get("interactive", {})
                    text = inter.get("button_reply", {}).get("title") or inter.get("list_reply", {}).get("title") or ""
                elif msg_type == "button":
                    text = msg.get("button", {}).get("text", "")
                elif msg_type in ("document", "image"):
                    media = msg.get(msg_type, {})
                    attachment_name = media.get("filename") or f"whatsapp_{msg_type}"
                    text = media.get("caption") or f"Uploaded {attachment_name}"
                if sender and text:
                    messages.append(
                        NormalizedMessage(
                            sender_phone=f"+{sender}" if not sender.startswith("+") else sender,
                            text=text,
                            channel="whatsapp_cloud",
                            attachment_name=attachment_name,
                            thread_id=f"wa_{sender}",
                        )
                    )
                _ = contacts
    return messages


async def _post_meta_graph(payload: Dict[str, Any]) -> bool:
    settings = get_settings()
    token = settings.WHATSAPP_ACCESS_TOKEN
    phone_id = settings.WHATSAPP_PHONE_NUMBER_ID
    if not token or not phone_id or token.startswith("your_") or token.startswith("paste_"):
        logger.info("WhatsApp Cloud API credentials not set; skipping outbound HTTP dispatch.")
        return False

    url = f"https://graph.facebook.com/v20.0/{phone_id}/messages"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code not in (200, 201):
                logger.warning("WhatsApp Cloud API returned %s: %s", resp.status_code, resp.text)
            return resp.status_code in (200, 201)
    except Exception as exc:
        logger.warning("WhatsApp Cloud API send failed: %s", exc)
        return False


async def send_whatsapp_cloud_message(
    to_phone: str,
    body_text: str,
    quick_replies: Optional[List[str]] = None,
) -> bool:
    """Dispatch free-form text (or interactive quick-reply buttons if <=3) within 24h window."""
    clean_phone = to_phone.lstrip("+")
    if quick_replies and 1 <= len(quick_replies) <= 3:
        payload = {
            "messaging_product": "whatsapp",
            "to": clean_phone,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": body_text[:1024]},
                "action": {
                    "buttons": [
                        {
                            "type": "reply",
                            "reply": {"id": f"qr_{idx}", "title": qr[:20]},
                        }
                        for idx, qr in enumerate(quick_replies[:3])
                    ]
                },
            },
        }
    else:
        payload = {
            "messaging_product": "whatsapp",
            "to": clean_phone,
            "type": "text",
            "text": {"body": body_text[:4096]},
        }
    return await _post_meta_graph(payload)


async def send_whatsapp_template_message(
    to_phone: str,
    template_name: str,
    body_params: List[str],
    language_code: str = "en",
) -> bool:
    """Dispatch Meta-approved utility template (for proactive updates outside 24h window)."""
    payload = {
        "messaging_product": "whatsapp",
        "to": to_phone.lstrip("+"),
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": language_code},
            "components": [
                {
                    "type": "body",
                    "parameters": [{"type": "text", "text": str(p)[:1024]} for p in body_params],
                }
            ],
        },
    }
    return await _post_meta_graph(payload)
