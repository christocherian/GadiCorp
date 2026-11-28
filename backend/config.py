"""Backend settings: environment variables first, then backend/.env, then <repo>/.env.

Secrets (BRIDGE_TOKEN, role tokens) are never written to files by this code.
"""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

BACKEND_DIR = Path(__file__).resolve().parent
REPO_DIR = BACKEND_DIR.parent
DEFAULT_EVENT_LOG = BACKEND_DIR / "data" / "events.db"
DEFAULT_WEB_DIR = REPO_DIR / "web"
_OFF = ("", "off", "0", "none", "false", "no")

ROLES = ("borrower", "owner", "staff", "director")

# CORS: the local dev ports named in the build brief (Vite 5173, CRA/Next 3000, static 8080).
DEFAULT_CORS_ORIGINS = tuple(
    f"http://{host}:{port}"
    for port in (5173, 3000, 8080)
    for host in ("localhost", "127.0.0.1")
)

MIN_TOKEN_LEN = 16


def _load_env() -> dict[str, str]:
    """Merge env sources without mutating os.environ. Real env vars win."""
    merged: dict[str, str] = {}
    for path in (REPO_DIR / ".env", BACKEND_DIR / ".env"):  # later file overrides earlier
        if path.is_file():
            for k, v in dotenv_values(path).items():
                if v is not None:
                    merged[k] = v
    for k, v in os.environ.items():
        merged[k] = v
    return merged


@dataclass
class Settings:
    bridge_token: str = field(default="", repr=False)
    bridge_token_generated: bool = False
    role_tokens: dict[str, str] = field(default_factory=dict, repr=False)  # role -> token
    role_tokens_generated: bool = True
    instrumented_room: str = "Z.2.11b"
    ack_timeout_s: float = 3.0
    stale_after_ms: int = 3000
    sse_heartbeat_s: float = 15.0
    event_log_path: Path | None = DEFAULT_EVENT_LOG
    cors_origins: tuple[str, ...] = DEFAULT_CORS_ORIGINS
    web_dir: Path | None = None
    print_startup_banner: bool = True
    # v1.2 campus side
    owner_account: str = "booker-a"            # the account the OWNER_TOKEN belongs to (owns booking 7)
    demo_owner_email: str = "booker-a@demo.invalid"
    public_base_url: str = "http://127.0.0.1:8000"   # for absolute magic-link URLs in emails
    soundkey_key: bytes | None = field(default=None, repr=False)  # SOUNDKEY_ROOM_KEY_HEX
    soundkey_dev: bool = False                 # SOUNDKEY_DEV=1: the public, clearly-marked dev key
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_user: str | None = None
    smtp_pass: str | None = field(default=None, repr=False)
    smtp_from: str | None = None
    time_sync_s: float = 60.0                  # §12.2 time_sync every 60 real s (0 = off)
    resync_s: float = 60.0                     # R14 sync_policy refresh every 60 real s (0 = off)
    auto_restore: bool = True                  # §12.4 auto-restore after board_unbound -> bound
    magic_wait_s: float = 3.5                  # how long a magic-link POST waits for the board's ack
    # a freshly bound board nothing synced (no restore): one plain sync_policy after this many real s
    # (R14 refresh; default = the 60-s restore window; < 0 = off)
    unsynced_sync_s: float = 60.0
    # DEMO_MODE=0 refuses demo_only actions (set_source_mode, inject_*, set_clock, reset_scenario) and
    # /api/demo/* (except the director's restore); on by default for the hackathon
    demo_mode: bool = True

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "Settings":
        env = _load_env() if env is None else env
        s = cls()

        tok = (env.get("BRIDGE_TOKEN") or "").strip()
        if tok:
            if len(tok) < MIN_TOKEN_LEN:
                raise ValueError(f"BRIDGE_TOKEN must be at least {MIN_TOKEN_LEN} characters")
            s.bridge_token = tok
        else:
            s.bridge_token = secrets.token_urlsafe(24)
            s.bridge_token_generated = True

        provided = {}
        for role in ROLES:
            v = (env.get(f"{role.upper()}_TOKEN") or "").strip()
            if v:
                if len(v) < MIN_TOKEN_LEN:
                    raise ValueError(f"{role.upper()}_TOKEN must be at least {MIN_TOKEN_LEN} characters")
                provided[role] = v
        s.role_tokens = {r: provided.get(r) or secrets.token_urlsafe(18) for r in ROLES}
        s.role_tokens_generated = len(provided) < len(ROLES)
        if len(set(s.role_tokens.values())) != len(ROLES) or s.bridge_token in s.role_tokens.values():
            raise ValueError("role tokens and BRIDGE_TOKEN must all be distinct")

        if env.get("INSTRUMENTED_ROOM"):
            s.instrumented_room = env["INSTRUMENTED_ROOM"].strip()
        if env.get("ACK_TIMEOUT_S"):
            s.ack_timeout_s = float(env["ACK_TIMEOUT_S"])
        if env.get("STALE_AFTER_MS"):
            s.stale_after_ms = int(env["STALE_AFTER_MS"])

        log = env.get("EVENT_LOG_PATH")
        if log is not None:
            log = log.strip()
            s.event_log_path = None if log.lower() in ("", "off", "0", "none", "false") else Path(log)

        extra = [o.strip() for o in (env.get("CORS_ORIGINS") or "").split(",") if o.strip()]
        s.cors_origins = tuple(dict.fromkeys(list(DEFAULT_CORS_ORIGINS) + extra))

        web = env.get("WEB_DIR")
        if web is None:
            s.web_dir = DEFAULT_WEB_DIR if DEFAULT_WEB_DIR.is_dir() else None
        else:
            web = web.strip()
            if web.lower() in _OFF:
                s.web_dir = None
            else:
                wp = Path(web)
                s.web_dir = wp if wp.is_absolute() else (REPO_DIR / wp if not wp.is_dir() else wp)

        if env.get("OWNER_ACCOUNT"):
            s.owner_account = env["OWNER_ACCOUNT"].strip()
        if env.get("DEMO_OWNER_EMAIL"):
            s.demo_owner_email = env["DEMO_OWNER_EMAIL"].strip()
        if env.get("PUBLIC_BASE_URL"):
            s.public_base_url = env["PUBLIC_BASE_URL"].strip().rstrip("/")

        key_hex = (env.get("SOUNDKEY_ROOM_KEY_HEX") or "").strip()
        if key_hex:
            try:
                key = bytes.fromhex(key_hex)
            except ValueError:
                raise ValueError("SOUNDKEY_ROOM_KEY_HEX must be hex (64 hex chars = 32 bytes)") from None
            if not 16 <= len(key) <= 64:
                raise ValueError("SOUNDKEY_ROOM_KEY_HEX must be 16..64 bytes (32 recommended)")
            s.soundkey_key = key
        s.soundkey_dev = (env.get("SOUNDKEY_DEV") or "").strip().lower() in ("1", "true", "yes", "on")

        s.smtp_host = (env.get("SMTP_HOST") or "").strip() or None
        port = (env.get("SMTP_PORT") or "").strip()
        s.smtp_port = int(port) if port else None
        s.smtp_user = (env.get("SMTP_USER") or "").strip() or None
        s.smtp_pass = env.get("SMTP_PASS") or None
        s.smtp_from = (env.get("SMTP_FROM") or "").strip() or None

        for name, attr in (("TIME_SYNC_S", "time_sync_s"), ("RESYNC_S", "resync_s"), ("MAGIC_WAIT_S", "magic_wait_s")):
            if env.get(name):
                setattr(s, attr, float(env[name]))
        if env.get("AUTO_RESTORE") is not None:
            s.auto_restore = env["AUTO_RESTORE"].strip().lower() not in _OFF
        v = (env.get("UNSYNCED_SYNC_S") or "").strip()
        if v:
            s.unsynced_sync_s = -1.0 if v.lower() in _OFF[1:] else float(v)
        if env.get("DEMO_MODE") is not None:
            s.demo_mode = env["DEMO_MODE"].strip().lower() not in _OFF
        return s

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_port and self.smtp_user and self.smtp_pass and self.smtp_from)

    @classmethod
    def for_tests(cls, **overrides) -> "Settings":
        s = cls(
            bridge_token="test-bridge-token-0123456789",
            role_tokens={r: f"test-{r}-token-0123456789" for r in ROLES},
            role_tokens_generated=False,
            ack_timeout_s=30.0,  # timeout tests override this
            event_log_path=None,
            print_startup_banner=False,
            sse_heartbeat_s=0.5,
            soundkey_dev=True,       # tests use the public dev key
            time_sync_s=0.0,         # periodic sends off unless a test turns them on
            resync_s=0.0,
            auto_restore=False,      # restore tests turn it on
            public_base_url="http://testserver",
            magic_wait_s=2.0,
        )
        for k, v in overrides.items():
            setattr(s, k, v)
        return s
