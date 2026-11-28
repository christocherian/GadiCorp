"""HANDOVER backend: FastAPI app (CONTRACTS §6 bridge WebSocket, §7 HTTP API + SSE, v1.2 §11/§12:
bookings, Sound Key chime, email + magic links, restore, diagnostics). Serves web/ at "/".

Run from the repo root (no access log: URLs can carry magic-link tokens):
    .venv\\Scripts\\python -m uvicorn backend.app:app --port 8000 --no-access-log --timeout-graceful-shutdown 2
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import sys
import time
from contextlib import asynccontextmanager
from urllib.parse import urlsplit
from typing import Any

from fastapi import FastAPI, Request as HttpRequest, WebSocket
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.websockets import WebSocketDisconnect

from . import soundkey_glue as sk
from .bus import format_sse
from .bookings import WritebackConflict
from .config import Settings
from .hub import ApiError, Hub
from .mail import mask_email
from .protocol import code32_hex

log = logging.getLogger("backend.app")

MAX_UP_MESSAGE = 64 * 1024
_LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost", "::ffff:127.0.0.1"}
_LOCAL_HOSTNAMES = {"127.0.0.1", "localhost", "::1", "[::1]"}   # what a loopback Host / Origin may name
_PROXY_HEADERS = ("x-forwarded-for", "forwarded", "x-real-ip")
# every response: the lab PC page auto-loads the director token, so it must never be framed
_SECURITY_HEADERS = [(b"x-frame-options", b"DENY"), (b"content-security-policy", b"frame-ancestors 'none'"),
                     (b"x-content-type-options", b"nosniff")]


class ActionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: str
    params: dict[str, Any] = Field(default_factory=dict)
    token: str = ""


class TokenBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = ""


class ScenarioBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    token: str = ""
    policy_time: Any = None
    clock_scale: Any = None
    reset: bool = False  # send reset_scenario first (e.g. the owner is protected in OWNER_READY)


class BookingBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    room: str | None = None
    start: str
    end: str
    lend_ok: bool = True
    token: str = ""


class InjectKeyBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = ""
    room: str | None = None
    code32: str | None = None
    # current = a valid code now; expired = epoch - 75 s; garbled = bad CRC; wrong_booking = HMAC of
    # another booking id (invalid); replay = the last code the board accepted (if any)
    variant: str = "current"


class ExternalEditBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = ""
    op: str            # cancel | move | restore
    start: str | None = None
    end: str | None = None


class ClockBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    policy_time: Any
    clock_scale: Any
    token: str = ""


class SourceModeBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Any
    scene: Any
    token: str = ""


def _bearer(request: HttpRequest) -> str:
    auth = request.headers.get("authorization", "")
    return auth[7:].strip() if auth.lower().startswith("bearer ") else ""


def _token(request: HttpRequest, body_token: str = "") -> str:
    """Body token, else Authorization: Bearer. Never ?token= (security review: URLs end up in access
    logs; the web fetches the chime with the header and plays a blob)."""
    return body_token or _bearer(request)


def _hostname(value: str) -> str:
    try:
        return (urlsplit(value if "//" in value else f"//{value}").hostname or "").lower()
    except ValueError:
        return ""


def _is_local(request: HttpRequest) -> bool:
    """A loopback peer with no proxy headers, a loopback Host (DNS rebinding: a foreign page whose name
    resolves to 127.0.0.1 sends its own Host) and, if the browser says where the call comes from, a
    same-origin loopback page (another local dev server must not read the tokens)."""
    host = request.client.host if request.client else ""
    if host not in _LOCAL_HOSTS:
        return False
    if any(h in request.headers for h in _PROXY_HEADERS):
        return False
    if _hostname(request.headers.get("host", "")) not in _LOCAL_HOSTNAMES:
        return False
    origin = request.headers.get("origin")
    if origin is not None:
        if _hostname(origin) not in _LOCAL_HOSTNAMES or \
                urlsplit(origin).netloc.lower() != request.headers.get("host", "").lower():
            return False
    site = request.headers.get("sec-fetch-site")
    if site is not None and site not in ("same-origin", "none"):
        return False
    return True


class _SecurityHeaders:
    """Pure ASGI (keeps SSE streaming): adds the anti-framing headers to every HTTP response."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            return await self.app(scope, receive, send)

        async def send_wrapped(message):
            if message.get("type") == "http.response.start":
                headers = list(message.get("headers", []))
                names = {k.lower() for k, _ in headers}
                message["headers"] = headers + [(k, v) for k, v in _SECURITY_HEADERS if k not in names]
            await send(message)

        return await self.app(scope, receive, send_wrapped)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    hub = Hub(settings)
    campus = hub.campus

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        hub.start()
        if settings.print_startup_banner:
            _banner(settings, hub)
        try:
            yield
        finally:
            hub.stop()

    app = FastAPI(title="HANDOVER backend", version="1.0", lifespan=lifespan)
    app.state.hub = hub
    app.state.settings = settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "Last-Event-ID"],
    )
    app.add_middleware(_SecurityHeaders)

    def require_demo() -> None:
        if not settings.demo_mode:
            raise ApiError(403, "demo_only", "DEMO_MODE is off: demo endpoints are disabled")

    @app.exception_handler(ApiError)
    async def _api_error(_req, exc: ApiError):
        return JSONResponse(status_code=exc.status, content={"error": exc.code, "detail": exc.detail})

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_req, exc: RequestValidationError):
        errors = [{"loc": e.get("loc"), "msg": e.get("msg")} for e in exc.errors()]  # no input echo
        return JSONResponse(status_code=400, content={"error": "bad_request", "detail": errors})

    def require_role(token: str, request: HttpRequest, *roles: str) -> str:
        role = hub.role_for(_token(request, token))
        if role is None:
            raise ApiError(401, "bad_token", "missing or unknown role token")
        if roles and role not in roles:
            raise ApiError(403, "role_not_allowed", f"requires one of {sorted(roles)}; token role is {role}")
        return role

    # ------------------------------------------------------------ bridge
    @app.websocket("/ws/bridge")
    async def ws_bridge(ws: WebSocket):
        # §6: ?token=<BRIDGE_TOKEN>. An "Authorization: Bearer" header is accepted too, so the
        # token can leave the URL (and proxy logs) later without a backend change.
        auth = ws.headers.get("authorization", "")
        header_token = auth[7:].strip() if auth.lower().startswith("bearer ") else None
        if not hub.bridge_token_ok(ws.query_params.get("token") or header_token):
            await ws.close(code=1008)  # before accept -> handshake rejected
            return
        await ws.accept()
        await hub.attach_bridge(ws)
        try:
            while True:
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    break
                text = msg.get("text")
                if text is None and msg.get("bytes") is not None:
                    try:
                        text = msg["bytes"].decode("utf-8")
                    except UnicodeDecodeError:
                        continue
                if text is None or len(text) > MAX_UP_MESSAGE:
                    continue
                hub.on_up_text(text)
        except WebSocketDisconnect:
            pass
        finally:
            hub.detach_bridge(ws)

    # ------------------------------------------------------------ rooms
    @app.get("/api/rooms")
    async def rooms():
        return hub.rooms_view()

    @app.get("/api/rooms/{room}")
    async def room(room: str):
        return hub.room_view(room)

    @app.post("/api/rooms/{room}/actions", status_code=202)
    async def room_action(room: str, body: ActionBody, request: HttpRequest):
        role = require_role(body.token, request)
        hub.check_action(room, body.action, role, body.params)
        ctx = campus.check_user_action(body.action, role, body.params)  # ownership, own-session scoping
        req = await hub.submit(action=body.action, role=role, params=body.params, ctx=ctx or None)
        return _accepted(req)

    @app.get("/api/rooms/{room}/diagnostics")
    async def room_diagnostics(room: str):
        """Staff / judge view: the board's own numbers (infer_ms, mask_pct, sensor_age_ms, frame_id,
        boot/seq/rev, source/scene, Sound Key result), metrics from board frames only."""
        if room in hub.fixtures:
            return {"room": room, "fixture": True, "computed_from": "fixture", "source": "simulator",
                    "state": hub.fixtures[room]["state"]["state"]}
        if room != hub.room:
            raise ApiError(404, "unknown_room", room)
        return campus.diagnostics()

    @app.get("/api/rooms/{room}/bookings")
    async def room_bookings(room: str):
        """The booking system's entries for a room (no owner identities)."""
        if room != hub.room and room not in hub.fixtures:
            raise ApiError(404, "unknown_room", room)
        return {"room": room, "generation": campus.store.generation,
                "bookings": [e.public() for e in campus.store.bookings(room)],
                "loans": [e.public() for e in campus.store.entries.values() if e.room == room and e.kind == "loan"]}

    @app.get("/api/me/bookings")
    async def my_bookings(request: HttpRequest):
        require_role("", request, "owner")
        mine = [e for e in campus.store.entries.values()
                if e.kind == "booking" and e.owner == settings.owner_account]
        return {"account": settings.owner_account,
                "bookings": [{**e.public(), "keep_until_end": e.keep_until_end} for e in mine]}

    @app.post("/api/bookings", status_code=202)
    async def create_booking(body: BookingBody, request: HttpRequest):
        """Create a booking for the instrumented room from the calendar UI."""
        require_role(body.token, request, "owner")
        if body.room is not None and body.room != campus.room:
            raise ApiError(409, "room_not_bookable", "only the connected instrumented room accepts live bookings")
        try:
            entry = campus.store.create_booking(campus.room, body.start, body.end,
                                                settings.owner_account, settings.demo_owner_email,
                                                body.lend_ok)
        except ValueError as exc:
            raise ApiError(400, "bad_booking", str(exc)) from None
        except WritebackConflict as exc:
            raise ApiError(409, exc.code, exc.detail) from None
        campus.publish_bookings()
        campus._spawn(campus.sync_store_to_board())
        return {"status": "created", "booking": entry.public()}

    @app.post("/api/bookings/{booking_id}/cancel", status_code=202)
    async def cancel_booking(booking_id: int, body: TokenBody, request: HttpRequest):
        """Owner cancels a booking. The room's current booking -> `release` to the board (R10), and the
        store is written back on the board's ack. A later booking -> cancelled in the store directly."""
        require_role(body.token, request, "owner")
        e = campus.store.get(booking_id)
        if e is None or e.kind != "booking":
            raise ApiError(404, "unknown_booking", str(booking_id))
        if e.owner != settings.owner_account:
            raise ApiError(403, "not_owner", "this owner token does not own that booking")
        if e.status != "booked":
            raise ApiError(409, "not_active", f"booking is {e.status}")
        if e.room == hub.room and campus.board_booking_id() == booking_id:
            ctx = {"booking_id": booking_id, "cancel": True}
            req = await hub.submit(action="release", role="owner", params={}, origin=f"cancel:{booking_id}", ctx=ctx)
            return {**_accepted(req), "via": "board_release"}
        campus.store.release(booking_id, None, None, cancel=True)
        campus.publish_bookings()
        return {"request_id": None, "status": "cancelled_in_store", "cmd_id": None, "via": "store"}

    # ------------------------------------------------------------ requests
    @app.get("/api/requests")
    async def list_requests(limit: int = 50):
        limit = max(1, min(limit, 500))
        items = list(hub.requests.values())[-limit:]
        return [r.public() for r in reversed(items)]

    @app.get("/api/requests/{request_id}")
    async def get_request(request_id: int):
        req = hub.requests.get(request_id)
        if req is None:
            raise ApiError(404, "unknown_request", str(request_id))
        return req.public()

    @app.post("/api/requests/{request_id}/retry", status_code=202)
    async def retry_request(request_id: int, body: TokenBody, request: HttpRequest):
        role = require_role(body.token, request)
        req = await hub.retry(request_id, role)
        return _accepted(req)

    # ------------------------------------------------------------ SSE
    @app.get("/api/events")
    async def events(request: HttpRequest):
        q, replay = hub.bus.subscribe(request.headers.get("last-event-id"))
        snapshot = [("bridge", dict(hub.bridge_msg))]
        if hub.state is not None:
            snapshot.append(("state", hub.state))
        heartbeat = settings.sse_heartbeat_s

        async def stream():
            try:
                yield "retry: 2000\n\n"
                for eid, ev, data in replay:
                    yield format_sse(ev, data, eid)
                for ev, data in snapshot:  # current picture, no id (does not move Last-Event-ID)
                    yield format_sse(ev, data)
                while True:
                    try:
                        item = await asyncio.wait_for(q.get(), timeout=heartbeat)
                    except asyncio.TimeoutError:
                        yield ": ping\n\n"
                        continue
                    if item is None:
                        break
                    eid, ev, data = item
                    yield format_sse(ev, data, eid)
            finally:
                hub.bus.unsubscribe(q)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
        )

    # ------------------------------------------------------------ metrics / health
    @app.get("/api/metrics")
    async def metrics():
        return hub.metrics.snapshot()

    @app.get("/api/notices")
    async def notices(limit: int = 50):
        """User-visible messages (write-back conflicts, restore results). Also SSE `notice`."""
        limit = max(1, min(limit, 200))
        return list(reversed(list(campus.notices)))[:limit]

    # ------------------------------------------------------------ Sound Key (§11.4 / §12.2)
    def _soundkey_ready(room: str):
        if room != hub.room:
            raise ApiError(404, "unknown_room", room)
        key, dev = campus.soundkey_key()
        if key is None:
            raise ApiError(503, "soundkey_not_configured",
                           "set SOUNDKEY_ROOM_KEY_HEX (or SOUNDKEY_DEV=1 for the public dev key) in backend/.env")
        return dev

    def _owned_current_booking():
        e = campus.current_entry()
        if e is None or e.status != "booked":
            raise ApiError(409, "no_booking", "the room has no current booking")
        if e.owner != settings.owner_account:
            raise ApiError(403, "not_owner", "only the booker of the current booking can fetch its chime")
        return e

    def _wav(payload: int, booking_id: int, window: int, dev: bool, extra: dict | None = None) -> Response:
        headers = {
            "Cache-Control": "no-store",
            "X-Soundkey-Booking": str(booking_id),
            "X-Soundkey-Window": str(window),
            "X-Soundkey-Valid-Until": str((window + 2) * sk.WINDOW_S),
            "X-Soundkey-Codec": sk.CODEC_SOURCE,
            "X-Soundkey-Dev-Key": "1" if dev else "0",
            **(extra or {}),
        }
        return Response(content=sk.render_wav(payload), media_type="audio/wav", headers=headers)

    @app.get("/api/soundkey/{room}/chime.wav")
    async def soundkey_chime(room: str, request: HttpRequest):
        """The booker's one-time check-in chime (owner token; the HMAC code of the current 30-s window)."""
        require_role("", request, "owner")
        dev = _soundkey_ready(room)
        e = _owned_current_booking()
        payload, w = campus.chime_payload(e.id, int(time.time()))
        return _wav(payload, e.id, w, dev)

    @app.get("/api/soundkey/{room}/current")
    async def soundkey_current(room: str, request: HttpRequest):
        require_role("", request, "owner")
        dev = _soundkey_ready(room)
        e = _owned_current_booking()
        now = int(time.time())
        payload, w = campus.chime_payload(e.id, now, record=False)
        valid_until = (w + 2) * sk.WINDOW_S
        st = campus.board_state() or {}
        return {
            "room": room, "booking_id": e.id, "window": w, "payload_hex": code32_hex(payload),
            "epoch_s": now, "valid_until_epoch_s": valid_until, "valid_for_s": valid_until - now,
            "next_window_in_s": (w + 1) * sk.WINDOW_S - now, "already_used": (e.id, w) in campus.used,
            "board_key": st.get("key"), "dev_key": dev, "codec": sk.CODEC_SOURCE,
            "ui_hint": "valid ~1 min, single use",
        }

    @app.get("/api/soundkey/{room}/expired.wav")
    async def soundkey_expired(room: str, request: HttpRequest):
        """Director demo: a correctly signed chime from epoch - 75 s (window w-2 or w-3) -> "expired"."""
        require_role("", request, "director")
        dev = _soundkey_ready(room)
        e = campus.current_entry()
        if e is None:
            raise ApiError(409, "no_booking", "the room has no current booking")
        payload, w = campus.chime_payload(e.id, int(time.time()) - 75, record=False)
        return _wav(payload, e.id, w, dev, {"X-Soundkey-Demo": "expired"})

    @app.get("/api/health")
    async def health():
        return {
            "ok": True,
            "room": hub.room,
            "link": hub.link_view(),
            "sse_subscribers": hub.bus.subscriber_count,
            "event_log": hub.log.enabled,
            "open_requests": sum(1 for r in hub.requests.values() if r.status in ("pending", "checking")),
        }

    @app.post("/api/whoami")
    async def whoami(body: TokenBody, request: HttpRequest):
        return {"role": require_role(body.token, request)}

    # ------------------------------------------------------------ demo (director)
    @app.get("/api/demo/tokens")
    async def demo_tokens(request: HttpRequest):
        require_demo()
        if not _is_local(request):
            raise ApiError(403, "local_only", "demo tokens are only served to a same-origin page on 127.0.0.1 / ::1 "
                                              "(loopback Host, no proxy headers)")
        return {"tokens": dict(settings.role_tokens), "generated_at_startup": settings.role_tokens_generated}

    @app.post("/api/demo/scenario", status_code=202)
    async def demo_scenario(body: ScenarioBody, request: HttpRequest):
        require_demo()
        require_role(body.token, request, "director")
        if body.name != "hero":
            raise ApiError(400, "unknown_scenario", "only 'hero' exists")
        req = await hub.hero_scenario(body.policy_time, body.clock_scale, reset=body.reset)
        return {**_accepted(req), "fixtures_reset": True,
                "booking": req.params.get("booking"), "next_booking": req.params.get("next_booking")}

    @app.post("/api/demo/clock", status_code=202)
    async def demo_clock(body: ClockBody, request: HttpRequest):
        require_demo()
        role = require_role(body.token, request, "director")
        params = {"policy_time": body.policy_time, "clock_scale": body.clock_scale}
        hub.check_action(hub.room, "set_clock", role, params)
        return _accepted(await hub.submit(action="set_clock", role=role, params=params, origin="demo:clock"))

    @app.post("/api/demo/inject_key", status_code=202)
    async def demo_inject_key(body: InjectKeyBody, request: HttpRequest):
        """Director demo: inject a Sound Key code as if the board had decoded a chime (inject_key)."""
        require_demo()
        role = require_role(body.token, request, "director")
        room = body.room or hub.room
        _soundkey_ready(room)
        now = int(time.time())
        if body.code32 is not None:
            code, variant, w = body.code32, "explicit", None
        else:
            e = campus.current_entry()
            if e is None:
                raise ApiError(409, "no_booking", "the room has no current booking")
            variant = body.variant
            if variant == "current":
                payload, w = campus.chime_payload(e.id, now)
            elif variant == "expired":
                payload, w = campus.chime_payload(e.id, now - 75, record=False)
            elif variant == "garbled":
                payload, w = campus.chime_payload(e.id, now, record=False)
                payload = sk.garble(payload)
            elif variant == "wrong_booking":
                key, _dev = campus.soundkey_key()
                payload = sk.make_payload(key, room, e.id + 16, now)  # same tag, other booking -> invalid
                w = sk.window_of_epoch(now)
            elif variant == "replay":
                used = sorted(w for (b, w) in campus.used if b == e.id)
                if not used:
                    raise ApiError(409, "nothing_to_replay", "no code of this booking was accepted yet")
                w = used[-1]
                payload = campus.served.get((e.id, w))
                if payload is None:
                    payload, _ = campus.chime_payload(e.id, w * sk.WINDOW_S, record=False)
            else:
                raise ApiError(400, "bad_variant", "variant: current | expired | garbled | wrong_booking | replay")
            code = code32_hex(payload)
        params = {"code32": code}
        hub.check_action(room, "inject_key", role, params)
        req = await hub.submit(action="inject_key", role=role, params=params, origin=f"demo:inject_key:{variant}")
        return {**_accepted(req), "variant": variant, "code32": code, "window": w}

    @app.post("/api/demo/restore", status_code=202)
    async def demo_restore(body: TokenBody, request: HttpRequest):
        """Director: an explicit restore from the last logged board state (§12.4). The automatic one
        runs once per fresh session; a refused restore is never re-sent automatically."""
        require_role(body.token, request, "director")
        req = await campus.send_restore("demo:restore")
        return {**_accepted(req), "restore": (campus.restore_info or {}).get("restore"),
                "from_log_at": (campus.restore_info or {}).get("from_log_at")}

    @app.post("/api/demo/bookings/{booking_id}/external_edit")
    async def demo_external_edit(booking_id: int, body: ExternalEditBody, request: HttpRequest):
        """Director demo: someone changes the booking directly in the booking system (MRBS), so the
        next write-back from the board meets a conflict."""
        require_demo()
        require_role(body.token, request, "director")
        if body.op not in ("cancel", "move", "restore"):
            raise ApiError(400, "bad_op", "op: cancel | move | restore")
        from .protocol import hhmm_to_min
        for t in (body.start, body.end):
            if t is not None and hhmm_to_min(t) is None:
                raise ApiError(400, "bad_params", "start/end must be HH:MM")
        try:
            e = campus.store.external_edit(booking_id, body.op, body.start, body.end)
        except KeyError:
            raise ApiError(404, "unknown_booking", str(booking_id)) from None
        campus.publish_bookings()
        return {"booking": e.public()}

    @app.get("/api/demo/inbox")
    async def demo_inbox(request: HttpRequest):
        """The demo mailbox of the booker (owner) - the director's judge drawer may read it too. Holds
        the magic links, so it needs a token (SSE `email` only carries summaries). The recipient address is
        masked unless the booker (owner) reads it: the judge drawer is projected."""
        require_demo()
        role = require_role("", request, "owner", "director")
        emails = campus.mail.inbox()
        if role != "owner":
            emails = [{**e, "to": mask_email(e.get("to"))} for e in emails]
        return {"emails": emails, "smtp_configured": campus.smtp.configured}

    # ------------------------------------------------------------ magic links (§12.3: GET shows, POST acts)
    _NOCACHE = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex"}

    @app.get("/api/magic/{token}", response_class=HTMLResponse)
    async def magic_get(token: str):
        code, html = campus.magic_get(token)
        return HTMLResponse(html, status_code=code, headers=_NOCACHE)

    @app.post("/api/magic/{token}", response_class=HTMLResponse)
    async def magic_post(token: str):
        code, html = await campus.magic_post(token)
        return HTMLResponse(html, status_code=code, headers=_NOCACHE)

    @app.post("/api/demo/source_mode", status_code=202)
    async def demo_source_mode(body: SourceModeBody, request: HttpRequest):
        require_demo()
        role = require_role(body.token, request, "director")
        params = {"source": body.source, "scene": body.scene}
        hub.check_action(hub.room, "set_source_mode", role, params)
        return _accepted(await hub.submit(action="set_source_mode", role=role, params=params,
                                          origin="demo:source_mode"))

    # ------------------------------------------------------------ the web app at "/"
    # Mounted last, so /api/* and /ws/* routes always win; an unknown /api path is a JSON 404.
    @app.api_route("/api/{rest:path}", methods=["GET", "POST"])
    async def api_not_found(rest: str):
        raise ApiError(404, "not_found", f"/api/{rest}")

    if settings.web_dir is not None and settings.web_dir.is_dir():
        from fastapi.staticfiles import StaticFiles

        class _RevalidatingStatic(StaticFiles):
            """The PWA's files with `Cache-Control: no-cache`: the browser keeps its copy but asks
            first (ETag/Last-Modified -> 304), so a phone never runs a stale index.html/app.js
            after an update (seen in a real browser on Fri night)."""

            async def get_response(self, path, scope):
                resp = await super().get_response(path, scope)
                resp.headers.setdefault("Cache-Control", "no-cache")
                return resp

        app.mount("/", _RevalidatingStatic(directory=str(settings.web_dir), html=True), name="web")

    return app


def _accepted(req) -> dict:
    return {"request_id": req.request_id, "status": req.status, "cmd_id": req.cmd_id}


def _banner(settings: Settings, hub: Hub) -> None:
    lines = [
        "HANDOVER backend up",
        f"  instrumented room: {settings.instrumented_room}   ack timeout: {settings.ack_timeout_s}s",
        f"  event log: {settings.event_log_path if hub.log.enabled else 'off'}",
        f"  web app: {settings.web_dir if settings.web_dir else 'not served'} at /",
        "  sound key: " + ("room key from SOUNDKEY_ROOM_KEY_HEX" if settings.soundkey_key else
                           "PUBLIC DEV KEY (SOUNDKEY_DEV=1) - demo only" if settings.soundkey_dev else
                           "not configured (chime.wav -> 503)") + f", codec {sk.CODEC_SOURCE}",
        "  email: demo inbox" + (" + SMTP (STARTTLS)" if settings.smtp_configured else " only (SMTP not configured)"),
        "  role tokens: GET /api/demo/tokens from 127.0.0.1 (localhost only)"
        + ("; random for this run (set BORROWER_TOKEN.. in .env to keep them)" if settings.role_tokens_generated else ""),
    ]
    if settings.bridge_token_generated:
        fp = hashlib.sha256(settings.bridge_token.encode()).hexdigest()[:12]
        if sys.stdout.isatty():   # an interactive console only: never into a redirected log file
            lines.append(f"  WARNING: BRIDGE_TOKEN not set; generated for this run only: {settings.bridge_token}")
        else:
            lines.append(f"  WARNING: BRIDGE_TOKEN not set; generated for this run (sha256 {fp}..., not printed "
                         "because stdout is not a console): set BRIDGE_TOKEN in .env for the backend and the bridge")
    if not settings.demo_mode:
        lines.append("  DEMO_MODE=0: demo-only actions and /api/demo/* are refused")
    print("\n".join(lines), flush=True)


app = create_app()
