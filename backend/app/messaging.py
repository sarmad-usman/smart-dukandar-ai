"""WhatsApp sending behind one function, so the provider can be swapped without touching the rest.

Providers:
  link      (default) returns a wa.me link. The shopkeeper taps once in WhatsApp. Free, allowed by WhatsApp.
  cloud_api Meta WhatsApp Cloud API. Real auto send, but Meta bills per conversation and needs
            an approved business account and message templates.
  baileys   Unofficial auto send through a small Node service linked to a number by QR code.
            Free, but against WhatsApp's terms: the number can be banned. Use a spare number.

Set DUKANDAR_WA_PROVIDER to choose. Only 'link' is implemented here; the others are stubs.
"""
import os

from .statements import whatsapp_link


def send_whatsapp(phone: str, text: str) -> dict:
    provider = os.environ.get("DUKANDAR_WA_PROVIDER", "link")
    if provider == "link":
        return {"provider": "link", "sent": False, "url": whatsapp_link(phone, text)}
    if provider in ("cloud_api", "baileys"):
        raise NotImplementedError(f"WhatsApp provider '{provider}' is not wired up yet.")
    raise ValueError(f"Unknown WhatsApp provider: {provider}")
