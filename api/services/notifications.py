import asyncio
import logging
import smtplib
from email.message import EmailMessage
from typing import Any, Dict, List, Optional

import httpx

from api.config import settings

logger = logging.getLogger("notifications")

# Recorded dispatches when running under the no-op console backend (useful for tests/auditing)
_CONSOLE_DISPATCH_LOG: List[Dict[str, Any]] = []


def get_console_dispatch_log() -> List[Dict[str, Any]]:
    return list(_CONSOLE_DISPATCH_LOG)


def clear_console_dispatch_log() -> None:
    _CONSOLE_DISPATCH_LOG.clear()


async def _send_slack_webhook(message: str) -> Dict[str, Any]:
    webhook_url = (settings.SLACK_WEBHOOK_URL or "").strip()
    if not webhook_url:
        raise RuntimeError("SLACK_WEBHOOK_URL is not configured.")
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(webhook_url, json={"text": message})
        resp.raise_for_status()
    return {"channel": "slack", "status": "sent", "http_status": resp.status_code}


def _send_smtp_sync(subject: str, message: str, recipients: Optional[List[str]] = None) -> Dict[str, Any]:
    host = (settings.SMTP_HOST or "").strip()
    if not host:
        raise RuntimeError("SMTP_HOST is not configured.")
    to_list = [r.strip() for r in (recipients or []) if r and r.strip()] or [settings.HR_ESCALATION_EMAIL]
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.SMTP_FROM
    msg["To"] = ", ".join(to_list)
    msg.set_content(message)

    with smtplib.SMTP(host, settings.SMTP_PORT, timeout=10) as server:
        if settings.SMTP_USER and settings.SMTP_PASSWORD:
            server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(msg)
    return {"channel": "email", "status": "sent", "recipients": to_list}


async def _send_smtp_email(
    subject: str,
    message: str,
    recipients: Optional[List[str]] = None,
) -> Dict[str, Any]:
    return await asyncio.to_thread(_send_smtp_sync, subject, message, recipients)


async def notify(
    channel: str,
    message: str,
    subject: Optional[str] = None,
    recipients: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Unified notification interface backing Slack incoming webhooks and SMTP email.
    Supports channel: 'slack' | 'email' | 'all'.
    Uses a no-op console backend when NOTIFICATION_BACKEND == 'console' (default for tests/dev).
    """
    normalized_channel = (channel or "all").strip().lower()
    if normalized_channel not in ("slack", "email", "all"):
        raise ValueError(f"Unsupported notification channel '{channel}'. Expected 'slack', 'email', or 'all'.")

    email_subject = subject or "ResolvAI SLA Breach Escalation"
    backend = (settings.NOTIFICATION_BACKEND or "console").strip().lower()

    if backend != "live":
        entry = {
            "backend": "console",
            "channel": normalized_channel,
            "subject": email_subject,
            "message": message,
            "recipients": recipients or [settings.HR_ESCALATION_EMAIL],
        }
        _CONSOLE_DISPATCH_LOG.append(entry)
        logger.info(f"[NO-OP CONSOLE NOTIFY:{normalized_channel}] {email_subject} | {message}")
        return {"status": "console_logged", **entry}

    targets = ["slack", "email"] if normalized_channel == "all" else [normalized_channel]
    results: List[Dict[str, Any]] = []
    errors: List[str] = []

    for target in targets:
        try:
            if target == "slack":
                if settings.SLACK_WEBHOOK_URL:
                    results.append(await _send_slack_webhook(message))
                else:
                    logger.info(f"[SLACK FALLBACK CONSOLE] {message}")
                    results.append({"channel": "slack", "status": "console_fallback"})
            elif target == "email":
                if settings.SMTP_HOST:
                    results.append(await _send_smtp_email(email_subject, message, recipients=recipients))
                else:
                    logger.info(f"[EMAIL FALLBACK CONSOLE] {email_subject} -> {recipients or [settings.HR_ESCALATION_EMAIL]} | {message}")
                    results.append({"channel": "email", "status": "console_fallback", "recipients": recipients or [settings.HR_ESCALATION_EMAIL]})
        except Exception as exc:
            logger.error(f"Notification delivery failed on channel '{target}': {exc}")
            errors.append(f"{target}: {exc}")

    return {
        "status": "partial_error" if errors and results else ("error" if errors else "sent"),
        "channel": normalized_channel,
        "results": results,
        "errors": errors,
    }
