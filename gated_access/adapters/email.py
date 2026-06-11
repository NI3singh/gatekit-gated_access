"""Email adapters.

* :class:`ConsoleEmailAdapter` — prints to stdout and keeps a small in-memory
  "dev inbox" the demo UI can render, so you see the code without sending mail.
* :class:`SmtpEmailAdapter` — any SMTP server (Gmail app password, etc.).
* :class:`ResendEmailAdapter` — the Resend transactional API.
"""
from __future__ import annotations

import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import List

import httpx

from .base import EmailAdapter


class DevInbox:
    """Process-wide capture of sent mail for local demos only."""

    _messages: List[dict] = []

    @classmethod
    def add(cls, to: str, subject: str, html: str, text: str) -> None:
        cls._messages.insert(0, {"to": to, "subject": subject, "html": html, "text": text})
        del cls._messages[25:]

    @classmethod
    def all(cls) -> List[dict]:
        return list(cls._messages)

    @classmethod
    def clear(cls) -> None:
        cls._messages.clear()


class ConsoleEmailAdapter(EmailAdapter):
    name = "console"

    async def send(self, to: str, subject: str, html: str, text: str) -> None:
        print("\n" + "=" * 60)
        print(f"[Gated Access email] to: {to}")
        print(f"[Gated Access email] subject: {subject}")
        print(text)
        print("=" * 60 + "\n", flush=True)
        DevInbox.add(to, subject, html, text)


class SmtpEmailAdapter(EmailAdapter):
    name = "smtp"

    def __init__(self, host, port, user, password, from_addr, use_tls=True):
        if not host:
            raise ValueError("smtp email requires SMTP_HOST.")
        self.host, self.port = host, port
        self.user, self.password = user, password
        self.from_addr, self.use_tls = from_addr, use_tls

    async def send(self, to: str, subject: str, html: str, text: str) -> None:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = self.from_addr
        msg["To"] = to
        msg.attach(MIMEText(text, "plain"))
        msg.attach(MIMEText(html, "html"))
        with smtplib.SMTP(self.host, self.port, timeout=20) as server:
            if self.use_tls:
                server.starttls()
            if self.user and self.password:
                server.login(self.user, self.password)
            server.sendmail(self.from_addr, [to], msg.as_string())


class ResendEmailAdapter(EmailAdapter):
    name = "resend"

    def __init__(self, api_key: str, from_addr: str):
        if not api_key:
            raise ValueError("resend email requires RESEND_API_KEY.")
        self.api_key = api_key
        self.from_addr = from_addr

    async def send(self, to: str, subject: str, html: str, text: str) -> None:
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "from": self.from_addr,
                    "to": [to],
                    "subject": subject,
                    "html": html,
                    "text": text,
                },
            )
            resp.raise_for_status()
