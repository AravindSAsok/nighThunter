"""Notification delivery. Every channel is optional, and each has a send-test path."""

from __future__ import annotations

import smtplib
from email.message import EmailMessage
from typing import Any

import httpx

from ..core.config import Settings
from ..core.logging import get_logger

log = get_logger(__name__)


async def send_telegram(settings: Settings, text: str) -> dict[str, Any]:
    if not (settings.telegram_bot_token and settings.telegram_chat_id):
        return {"channel": "telegram", "ok": False, "detail": "missing token or chat id"}
    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(url, json={
                "chat_id": settings.telegram_chat_id, "text": text[:4000],
                "disable_web_page_preview": True})
        ok = response.status_code < 400
        return {"channel": "telegram", "ok": ok, "detail": response.text[:200]}
    except Exception as exc:
        return {"channel": "telegram", "ok": False, "detail": str(exc)[:200]}


async def send_discord(settings: Settings, text: str) -> dict[str, Any]:
    if not settings.discord_webhook_url:
        return {"channel": "discord", "ok": False, "detail": "missing webhook url"}
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(settings.discord_webhook_url,
                                         json={"content": text[:1900]})
        return {"channel": "discord", "ok": response.status_code < 400,
                "detail": response.text[:200]}
    except Exception as exc:
        return {"channel": "discord", "ok": False, "detail": str(exc)[:200]}


async def send_ntfy(settings: Settings, text: str) -> dict[str, Any]:
    if not settings.ntfy_topic:
        return {"channel": "ntfy", "ok": False, "detail": "missing NTFY_TOPIC"}
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(f"https://ntfy.sh/{settings.ntfy_topic}",
                                         content=text.encode("utf-8"))
        return {"channel": "ntfy", "ok": response.status_code < 400,
                "detail": response.text[:200]}
    except Exception as exc:
        return {"channel": "ntfy", "ok": False, "detail": str(exc)[:200]}


def send_email(settings: Settings, subject: str, body: str) -> dict[str, Any]:
    if not (settings.smtp_host and settings.smtp_to):
        return {"channel": "email", "ok": False, "detail": "missing SMTP_HOST or SMTP_TO"}
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.smtp_from or settings.smtp_user
    message["To"] = settings.smtp_to
    message.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as server:
            server.starttls()
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(message)
        return {"channel": "email", "ok": True, "detail": "sent"}
    except Exception as exc:
        return {"channel": "email", "ok": False, "detail": str(exc)[:200]}


def send_desktop(settings: Settings, title: str, body: str) -> dict[str, Any]:
    import platform
    import subprocess

    system = platform.system()
    try:
        if system == "Windows":
            from winotify import Notification  # type: ignore

            toast = Notification(app_id="NightHunter", title=title, msg=body)
            toast.show()
        elif system == "Darwin":
            subprocess.run(["osascript", "-e",
                            f'display notification "{body[:120]}" with title "{title}"'],
                           check=False, timeout=10)
        else:
            subprocess.run(["notify-send", title, body[:200]], check=False, timeout=10)
        return {"channel": "desktop", "ok": True, "detail": f"sent via {system}"}
    except Exception as exc:
        return {"channel": "desktop", "ok": False,
                "detail": f"desktop toast unavailable: {str(exc)[:150]}"}


async def deliver_briefing(settings: Settings, headline: str,
                           top_jobs: list[dict[str, Any]]) -> list[str]:
    """Send the Morning Briefing to every enabled channel."""
    lines = [f"NightHunter - Morning Briefing", headline, ""]
    for index, job in enumerate(top_jobs[:5], start=1):
        lines.append(f"{index}. {job.get('title')} at {job.get('company')} "
                     f"({job.get('score')}/100)")
    text = "\n".join(lines)
    toggles = settings.notify_toggles
    results: list[dict[str, Any]] = []
    if toggles.get("telegram"):
        results.append(await send_telegram(settings, text))
    if toggles.get("discord"):
        results.append(await send_discord(settings, text))
    if toggles.get("ntfy"):
        results.append(await send_ntfy(settings, text))
    if toggles.get("email"):
        results.append(send_email(settings, "NightHunter Morning Briefing", text))
    if toggles.get("desktop"):
        results.append(send_desktop(settings, "NightHunter", headline))
    for result in results:
        log.info("notify %s ok=%s %s", result.get("channel"), result.get("ok"),
                 result.get("detail"))
    return [str(r.get("channel")) for r in results if r.get("ok")]


async def test_channel(settings: Settings, channel: str) -> dict[str, Any]:
    text = "NightHunter test notification: your channel works."
    if channel == "telegram":
        return await send_telegram(settings, text)
    if channel == "discord":
        return await send_discord(settings, text)
    if channel == "ntfy":
        return await send_ntfy(settings, text)
    if channel == "email":
        return send_email(settings, "NightHunter test", text)
    if channel == "desktop":
        return send_desktop(settings, "NightHunter", text)
    return {"channel": channel, "ok": False, "detail": "unknown channel"}
