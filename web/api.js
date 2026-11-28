// HTTP + SSE client for backend/ (CONTRACTS §7, §11.4, §11.5). Relative paths by default
// (the backend serves this app at "/"); ?api=http://127.0.0.1:8000 overrides for a dev server
// (app.js accepts only this origin or a loopback backend there, so a link cannot redirect the tokens).
// Tokens travel only in the JSON body or the Authorization header, never in a URL.

const ROLES = ["borrower", "owner", "staff", "director"];

export class ApiError extends Error {
  constructor(status, code, detail) {
    super(detail || code || `HTTP ${status}`);
    this.status = status;
    this.code = code || `http_${status}`;
  }
}

async function readError(res) {
  const body = await res.json().catch(() => ({}));
  let detail = body.detail;
  if (Array.isArray(detail)) detail = detail.map((d) => d.msg || JSON.stringify(d)).join("; ");
  return new ApiError(res.status, body.error || body.reason, typeof detail === "string" ? detail : body.error);
}

export class HandoverApi {
  constructor(baseUrl) {
    this.baseUrl = (baseUrl || "").replace(/\/$/, "");
    this.tokens = {};
    this.es = null;
    this.listeners = {};
    this.lastServerOffsetMs = 0;
    try {
      const saved = JSON.parse(sessionStorage.getItem("handover.tokens") || "{}");
      for (const r of ROLES) if (typeof saved[r] === "string" && saved[r]) this.tokens[r] = saved[r];
    } catch { /* storage blocked: tokens come from /api/demo/tokens */ }
  }

  url(path) { return `${this.baseUrl}${path}`; }

  setBaseUrl(url) {
    this.baseUrl = (url || "").replace(/\/$/, "");
    this.disconnectSse();
  }

  setTokens(map, persist = false) {
    for (const r of ROLES) if (typeof map[r] === "string" && map[r].trim()) this.tokens[r] = map[r].trim();
    if (persist) {
      try { sessionStorage.setItem("handover.tokens", JSON.stringify(this.tokens)); } catch { /* ignore */ }
    }
  }

  hasToken(role) { return Boolean(this.tokens[role]); }

  on(type, fn) { (this.listeners[type] ||= []).push(fn); }

  emit(type, payload) { for (const fn of this.listeners[type] || []) fn(payload); }

  noteServerDate(res) {
    const d = res.headers.get("date");
    const ms = d ? Date.parse(d) : NaN;
    if (!Number.isNaN(ms)) this.lastServerOffsetMs = ms - Date.now();
  }

  async getJson(path, role = null) {
    const headers = {};
    if (role && this.tokens[role]) headers.Authorization = `Bearer ${this.tokens[role]}`;
    const res = await fetch(this.url(path), { headers, cache: "no-store" });
    if (!res.ok) throw await readError(res);
    this.noteServerDate(res);
    return res.json();
  }

  async postJson(path, body) {
    const res = await fetch(this.url(path), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      cache: "no-store",
    });
    if (!res.ok) throw await readError(res);
    return res.json().catch(() => ({}));
  }

  async loadDemoTokens() {
    try {
      const data = await this.getJson("/api/demo/tokens");
      const map = data && data.tokens && typeof data.tokens === "object" ? data.tokens : data;
      if (map && typeof map === "object") {
        this.setTokens(map, false);
        return true;
      }
    } catch { /* not local, or the backend is offline */ }
    return false;
  }

  fetchRooms() { return this.getJson("/api/rooms"); }
  fetchRoom(room) { return this.getJson(`/api/rooms/${encodeURIComponent(room)}`); }
  fetchBookings(room) { return this.getJson(`/api/rooms/${encodeURIComponent(room)}/bookings`); }
  fetchMyBookings() { return this.getJson("/api/me/bookings", "owner"); }
  createBooking(room, start, end, lend_ok = true) {
    return this.postJson("/api/bookings", { room, start, end, lend_ok, token: this.tokens.owner || "" });
  }
  cancelBooking(bookingId) {
    return this.postJson(`/api/bookings/${encodeURIComponent(bookingId)}/cancel`, { token: this.tokens.owner || "" });
  }
  async fetchMetrics() { try { return await this.getJson("/api/metrics"); } catch { return null; } }
  fetchHealth() { return this.getJson("/api/health"); }

  /** 202 {request_id, status:"pending", cmd_id}. The board's ack decides the outcome. */
  sendAction(room, action, role, params = {}) {
    return this.postJson(`/api/rooms/${encodeURIComponent(room)}/actions`, {
      action, params, token: this.tokens[role] || "",
    });
  }

  retryRequest(requestId, role) {
    return this.postJson(`/api/requests/${encodeURIComponent(requestId)}/retry`, { token: this.tokens[role] || "" });
  }

  runScenario(name = "hero", extra = {}) {
    return this.postJson("/api/demo/scenario", { name, token: this.tokens.director || "", ...extra });
  }

  setClock(policy_time, clock_scale) {
    return this.postJson("/api/demo/clock", { policy_time, clock_scale, token: this.tokens.director || "" });
  }

  /** Director: re-apply the last board-acked state from the backend's log (§12.4). */
  restore() {
    return this.postJson("/api/demo/restore", { token: this.tokens.director || "" });
  }

  /** Director demo: the board "hears" a code (labelled injected_observation). {code32} or {variant}. */
  injectKey(body) {
    return this.postJson("/api/demo/inject_key", { token: this.tokens.director || "", ...body });
  }

  async fetchNotices() {
    try { return await this.getJson("/api/notices"); } catch { return []; }
  }

  async fetchInbox() {
    const role = this.tokens.director ? "director" : (this.tokens.owner ? "owner" : null);
    const data = await this.getJson("/api/demo/inbox", role);
    const list = Array.isArray(data) ? data : (data.messages || data.emails || data.items || data.inbox || []);
    return Array.isArray(list) ? list : [];
  }

  /**
   * GET /api/soundkey/{room}/chime.wav with the booker's (owner) token in the Authorization
   * header. The director's demo uses file="expired.wav" (a correctly signed code from ~75 s ago).
   */
  async fetchChime(room, role = "owner", file = "chime.wav") {
    const headers = { Accept: "audio/wav" };
    if (this.tokens[role]) headers.Authorization = `Bearer ${this.tokens[role]}`;
    const res = await fetch(this.url(`/api/soundkey/${encodeURIComponent(room)}/${file}`), { headers, cache: "no-store" });
    if (!res.ok) throw await readError(res);
    this.noteServerDate(res);
    const blob = await res.blob();
    return {
      blob,
      fetchedAt: Date.now(),
      serverOffsetMs: this.lastServerOffsetMs,
      window: res.headers.get("x-soundkey-window"),
      validUntil: res.headers.get("x-soundkey-valid-until"),
    };
  }

  connectSse() {
    this.disconnectSse();
    const es = new EventSource(this.url("/api/events"));
    this.es = es;
    es.onopen = () => this.emit("status", { state: "connected" });
    es.onerror = () => this.emit("status", { state: es.readyState === EventSource.CLOSED ? "closed" : "error" });
    const dispatch = (kind, raw) => {
      let parsed;
      try { parsed = JSON.parse(raw); } catch { return; }
      const frame = parsed && parsed.frame && typeof parsed.frame === "object" ? parsed.frame : parsed;
      this.emit(kind, frame);
    };
    for (const kind of ["state", "ack", "evt", "bridge", "request", "inbox", "email", "notice", "bookings"]) {
      es.addEventListener(kind, (e) => dispatch(kind, e.data));
    }
  }

  disconnectSse() {
    if (this.es) {
      this.es.close();
      this.es = null;
    }
  }
}
