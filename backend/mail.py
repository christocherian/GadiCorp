"""Email (CONTRACTS §11.5 + §12.3 + R11/R12): the demo inbox, magic links, optional SMTP.

- Every email goes to the demo inbox (GET /api/demo/inbox). Nothing leaves the machine
  unless SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS and SMTP_FROM are ALL set; then the
  email is also sent with STARTTLS. Never otherwise.
- Magic links: one random token per link, single-use, owner-scoped (bound to one booking
  and its owner account), expiring at the booking end. GET only shows a confirmation page;
  POST performs the action (link previews and scanners cannot change anything).
"""
from __future__ import annotations

import logging
import secrets
import smtplib
import ssl
import time
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import Any

log = logging.getLogger("backend.mail")

EMAIL_TYPES = ("no_show_suspected", "early_leave_suspected")
LINK_ACTIONS = ("owner_on_way", "release", "keep")
MAGIC_MAX_REAL_S = 6 * 3600  # hard real-time cap on top of "expires at the booking end"


def now_ms() -> int:
    return int(time.time() * 1000)


@dataclass
class MagicLink:
    token: str
    action: str            # owner_on_way | release | keep
    label: str
    booking_id: int
    room: str
    owner: str             # account the link is scoped to
    email_id: int
    email_type: str
    cancel: bool           # release from a no-show email = "cancel booking"
    created_ms: int = field(default_factory=now_ms)
    used_ms: int | None = None
    request_id: int | None = None
    outcome: dict | None = None   # what the POST did (shown again on a later GET)
    generation: int = 0
    expires_hhmm: str | None = None  # the booking end (policy clock) when the email was created

    def public(self, base_url: str) -> dict:
        return {"action": self.action, "label": self.label, "path": f"/api/magic/{self.token}",
                "url": f"{base_url}/api/magic/{self.token}", "used": self.used_ms is not None}


@dataclass
class Email:
    id: int
    type: str
    booking_id: int
    room: str
    to: str
    subject: str
    text: str
    links: list[MagicLink]
    created_ms: int = field(default_factory=now_ms)
    smtp: str = "not_configured"   # not_configured | queued | sent | failed:<ExcType>

    def public(self, base_url: str) -> dict:
        return {
            "id": self.id, "type": self.type, "booking_id": self.booking_id, "room": self.room,
            "to": self.to, "subject": self.subject, "text": self.text,
            "links": [lk.public(base_url) for lk in self.links],
            "created_ms": self.created_ms, "delivery": {"inbox": True, "smtp": self.smtp},
        }

    def summary(self) -> dict:
        """What SSE carries: no link tokens (SSE is unauthenticated)."""
        return {"id": self.id, "type": self.type, "booking_id": self.booking_id, "room": self.room,
                "subject": self.subject, "created_ms": self.created_ms, "smtp": self.smtp}


class SmtpSender:
    """Only constructed into a working sender if every SMTP_* setting is present."""

    def __init__(self, host: str | None, port: int | None, user: str | None, password: str | None,
                 sender: str | None, timeout_s: float = 10.0):
        self.host, self.port, self.user, self._password, self.sender = host, port, user, password, sender
        self.timeout_s = timeout_s

    @property
    def configured(self) -> bool:
        return bool(self.host and self.port and self.user and self._password and self.sender)

    def send(self, to: str, subject: str, text: str) -> str:
        """Blocking; run it in a thread. Returns 'sent' or 'failed:<ExcType>' (never the secret)."""
        if not self.configured:
            return "not_configured"
        msg = EmailMessage()
        msg["From"] = self.sender
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(text)
        try:
            with smtplib.SMTP(self.host, int(self.port), timeout=self.timeout_s) as s:
                s.ehlo()
                s.starttls(context=ssl.create_default_context())
                s.ehlo()
                s.login(self.user, self._password)
                s.send_message(msg)
            return "sent"
        except Exception as e:  # network, auth, TLS ...
            log.warning("SMTP send failed: %s", type(e).__name__)
            return f"failed:{type(e).__name__}"


class Mailroom:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.generation = 0
        self.reset()

    def reset(self) -> None:
        self.generation += 1
        self.emails: list[Email] = []
        self.links: dict[str, MagicLink] = {}
        self.sent_types: set[tuple[int, str]] = set()   # (booking_id, type): R12 one per type per booking
        self._next_id = 1

    def already_sent(self, booking_id: int, etype: str) -> bool:
        return (booking_id, etype) in self.sent_types

    def create(self, etype: str, booking_id: int, room: str, owner: str, to: str, subject: str,
               text_head: str, link_specs: list[tuple[str, str, bool]], text_tail: str = "",
               expires_hhmm: str | None = None) -> Email:
        eid = self._next_id
        self._next_id += 1
        links = []
        for action, label, cancel in link_specs:
            lk = MagicLink(token=secrets.token_urlsafe(24), action=action, label=label, booking_id=booking_id,
                           room=room, owner=owner, email_id=eid, email_type=etype, cancel=cancel,
                           generation=self.generation, expires_hhmm=expires_hhmm)
            self.links[lk.token] = lk
            links.append(lk)
        lines = [text_head, ""]
        for lk in links:
            lines.append(f"[{lk.label}] {self.base_url}/api/magic/{lk.token}")
        lines += ["", "Each link works once and expires at the end of the booking. Opening a link only shows a "
                      "confirmation page; nothing changes until you press the button there."]
        if text_tail:
            lines += ["", text_tail]
        em = Email(eid, etype, booking_id, room, to, subject, "\n".join(lines), links)
        self.emails.append(em)
        self.sent_types.add((booking_id, etype))
        return em

    def link(self, token: str) -> MagicLink | None:
        if not isinstance(token, str) or not (10 <= len(token) <= 64):
            return None
        lk = self.links.get(token)
        if lk is None:
            return None
        # constant-time compare of the found key (dict lookup already matched; keep the habit)
        return lk if secrets.compare_digest(lk.token, token) else None

    def inbox(self) -> list[dict]:
        return [e.public(self.base_url) for e in reversed(self.emails)]

    def email(self, email_id: int) -> Email | None:
        return next((e for e in self.emails if e.id == email_id), None)


def mask_email(addr: Any) -> str:
    if not isinstance(addr, str) or "@" not in addr:
        return "?"
    user, _, dom = addr.partition("@")
    return (user[:1] + "***@" + dom) if user else "***@" + dom
