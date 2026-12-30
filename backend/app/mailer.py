"""Sending e-mail: verification and password-reset links.

Free ways, chosen by environment variables (see .env.example):
  * MAILJET_API_KEY + MAILJET_SECRET_KEY (+ MAIL_FROM)   sends over HTTPS, free plan 200 mails a day, only the sender address must be confirmed.
  * BREVO_API_KEY (+ MAIL_FROM)   sends over HTTPS. Works on Hugging Face Spaces, where SMTP ports are usually blocked.
  * SMTP_HOST / SMTP_PORT / SMTP_USER / SMTP_PASSWORD (+ MAIL_FROM)   for example Gmail with an app password.
With neither set nothing is sent. For local development set DUKANDAR_MAIL_OUTBOX=outbox.txt and the message, link included, is
appended to that file (never set it in production: the links give access to accounts).
"""
import json
import logging
import os
import smtplib
import ssl
import urllib.request
from email.message import EmailMessage
from html import escape

log = logging.getLogger("dukandar.mail")
BRAND = "Smart Dukandar AI"


def configured() -> bool:
    return bool(os.environ.get("MAILJET_API_KEY") or os.environ.get("BREVO_API_KEY") or os.environ.get("SMTP_HOST"))


def _sender() -> tuple[str, str]:
    addr = os.environ.get("MAIL_FROM") or os.environ.get("SMTP_USER") or "no-reply@localhost"
    return BRAND, addr


def _html(heading: str, body: str, button: str, link: str, note: str) -> str:
    return f"""<!doctype html><html><body style="margin:0;background:#f4f7f5;font-family:Arial,Helvetica,sans-serif;color:#1c2a22">
<table width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:28px 12px">
<table width="480" cellpadding="0" cellspacing="0" style="max-width:480px;background:#fff;border-radius:14px;border:1px solid #e1e8e3">
<tr><td style="padding:26px 30px 6px"><table cellpadding="0" cellspacing="0"><tr>
<td style="background:#17613B;border-radius:10px;width:38px;height:38px;text-align:center;color:#fff;font-size:20px">&#9962;</td>
<td style="padding-left:10px;font-size:17px;font-weight:bold;color:#17613B">{BRAND}</td></tr></table></td></tr>
<tr><td style="padding:14px 30px 0;font-size:22px;font-weight:bold">{escape(heading)}</td></tr>
<tr><td style="padding:10px 30px 0;font-size:15px;line-height:1.55">{escape(body)}</td></tr>
<tr><td style="padding:22px 30px"><a href="{escape(link)}" style="background:#17613B;color:#fff;text-decoration:none;padding:12px 24px;border-radius:9px;font-weight:bold;display:inline-block">{escape(button)}</a></td></tr>
<tr><td style="padding:0 30px 8px;font-size:12px;color:#5d6b63;line-height:1.5">If the button does not work, copy this address into your browser:<br><span style="word-break:break-all">{escape(link)}</span></td></tr>
<tr><td style="padding:12px 30px 26px;font-size:12px;color:#5d6b63">{escape(note)}</td></tr>
</table><div style="font-size:11px;color:#8a978f;padding-top:12px">&copy; 2026 {BRAND}</div></td></tr></table></body></html>"""


def send(to: str, subject: str, text: str, html: str) -> bool:
    """Returns True when a provider accepted the message. Never raises: a mail problem must not break sign-up."""
    try:
        name, addr = _sender()
        if os.environ.get("MAILJET_API_KEY") and os.environ.get("MAILJET_SECRET_KEY"):
            import base64
            auth = base64.b64encode(f'{os.environ["MAILJET_API_KEY"]}:{os.environ["MAILJET_SECRET_KEY"]}'.encode()).decode()
            req = urllib.request.Request(
                "https://api.mailjet.com/v3.1/send", method="POST",
                data=json.dumps({"Messages": [{"From": {"Email": addr, "Name": name}, "To": [{"Email": to}], "Subject": subject,
                                               "TextPart": text, "HTMLPart": html}]}).encode(),
                headers={"Authorization": "Basic " + auth, "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=15):
                return True
        if os.environ.get("BREVO_API_KEY"):
            req = urllib.request.Request(
                "https://api.brevo.com/v3/smtp/email", method="POST",
                data=json.dumps({"sender": {"name": name, "email": addr}, "to": [{"email": to}], "subject": subject,
                                 "htmlContent": html, "textContent": text}).encode(),
                headers={"api-key": os.environ["BREVO_API_KEY"], "content-type": "application/json", "accept": "application/json"})
            with urllib.request.urlopen(req, timeout=15):
                return True
        if os.environ.get("SMTP_HOST"):
            msg = EmailMessage()
            msg["From"], msg["To"], msg["Subject"] = f"{name} <{addr}>", to, subject
            msg.set_content(text)
            msg.add_alternative(html, subtype="html")
            host, port = os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", "587"))
            if port == 465:
                with smtplib.SMTP_SSL(host, port, timeout=15, context=ssl.create_default_context()) as s:
                    s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"]); s.send_message(msg)
            else:
                with smtplib.SMTP(host, port, timeout=15) as s:
                    s.starttls(context=ssl.create_default_context())
                    s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"]); s.send_message(msg)
            return True
    except Exception as e:       # noqa: BLE001 - logged, never shown to the caller
        log.warning("mail to %s failed: %s", to, type(e).__name__)
        return False
    outbox = os.environ.get("DUKANDAR_MAIL_OUTBOX")
    if outbox:       # local development only: no provider, so the message (with its link) is appended to this file
        with open(outbox, "a", encoding="utf-8") as f:
            f.write(f"--- to: {to}\nsubject: {subject}\n{text}\n\n")
    log.info("mail not sent: no provider configured%s", " (written to the outbox file)" if outbox else "")
    return False


def verification_mail(to: str, owner: str, link: str) -> bool:
    text = f"Hello {owner},\n\nPlease confirm your e-mail address to start using {BRAND}:\n{link}\n\nThe link works for 24 hours. If you did not sign up, ignore this message."
    html = _html("Confirm your e-mail", f"Hello {owner}, press the button to confirm your e-mail address and start using {BRAND}. The link works for 24 hours.",
                 "Confirm e-mail", link, "If you did not create this account, you can ignore this message.")
    return send(to, f"Confirm your e-mail for {BRAND}", text, html)


def reset_mail(to: str, owner: str, link: str) -> bool:
    text = f"Hello {owner},\n\nUse this link to choose a new password:\n{link}\n\nIt works for 1 hour and only once. If you did not ask for it, ignore this message; your password stays the same."
    html = _html("Reset your password", f"Hello {owner}, press the button to choose a new password. The link works for 1 hour and only once.",
                 "Choose new password", link, "If you did not ask for this, ignore this message. Your password stays the same.")
    return send(to, f"Reset your {BRAND} password", text, html)
