"""Small server-rendered HTML pages for email magic links (§12.3: GET confirms, POST acts).

Everything dynamic is HTML-escaped. No scripts, no external resources.
"""
from __future__ import annotations

from html import escape

_STYLE = """
:root{--bg:#f6f7f9;--fg:#15181d;--muted:#5b6270;--card:#fff;--line:#d9dde3;--ok:#1d7a3a;--info:#8a5a00;--err:#a3242a;--btn:#15181d;--btnfg:#fff}
@media (prefers-color-scheme:dark){:root{--bg:#121417;--fg:#eef0f3;--muted:#a2a9b4;--card:#1b1e23;--line:#30353d;--ok:#5fd38a;--info:#f1b84b;--err:#ff7b80;--btn:#eef0f3;--btnfg:#121417}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:560px;margin:0 auto;padding:32px 16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:20px}
h1{font-size:1.3rem;margin:0 0 4px}.de{color:var(--muted);font-size:.95rem;margin:0 0 16px}
.k{color:var(--muted)}.ok{color:var(--ok)}.info{color:var(--info)}.err{color:var(--err)}
button{font:inherit;font-weight:600;background:var(--btn);color:var(--btnfg);border:0;border-radius:10px;padding:12px 18px;width:100%;cursor:pointer;margin-top:12px}
footer{color:var(--muted);font-size:.85rem;margin-top:16px}
"""


def _page(title: str, body: str, status_class: str = "") -> str:
    return (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        "<meta name=\"robots\" content=\"noindex,nofollow\">"
        f"<title>{escape(title)}</title><style>{_STYLE}</style></head>"
        f"<body><main><div class=\"card {status_class}\">{body}</div>"
        "<footer>HANDOVER room assistant (demo). This page never changes anything by itself.</footer>"
        "</main></body></html>"
    )


_ACTION_TEXT = {
    ("owner_on_way", False): ("I'm on my way (+10 min)", "Ich bin unterwegs (+10 Min.)",
                              "The room keeps your booking 10 more minutes (once)."),
    ("release", True): ("Cancel this booking", "Buchung stornieren",
                        "The room becomes free for others."),
    ("release", False): ("Release the rest of my booking", "Restzeit freigeben",
                         "The remaining time becomes free for others."),
    ("keep", False): ("Keep my booking", "Buchung behalten",
                      "The room stays yours until the end; no more reminders for this booking."),
}


def confirm_page(*, action: str, cancel: bool, room: str, start: str, end: str, token: str) -> str:
    en, de, effect = _ACTION_TEXT.get((action, cancel), _ACTION_TEXT.get((action, False), (action, action, "")))
    body = (
        f"<h1>{escape(en)}?</h1><p class=\"de\">{escape(de)}?</p>"
        f"<p><span class=\"k\">Room</span> {escape(room)} &middot; <span class=\"k\">Booking</span> "
        f"{escape(start)}&ndash;{escape(end)}</p><p>{escape(effect)}</p>"
        f"<form method=\"post\" action=\"/api/magic/{escape(token)}\">"
        f"<button type=\"submit\">Confirm / Best&auml;tigen</button></form>"
    )
    return _page(en, body)


def result_page(title_en: str, title_de: str, message: str, kind: str = "ok", extra: str = "") -> str:
    body = (f"<h1 class=\"{escape(kind)}\">{escape(title_en)}</h1><p class=\"de\">{escape(title_de)}</p>"
            f"<p>{escape(message)}</p>{extra}")
    return _page(title_en, body)


def pending_page(token: str, request_id: int | None) -> str:
    extra = (f"<p class=\"k\">Request {escape(str(request_id))}. Reload this page in a few seconds to see "
             "the room's answer.</p>" if request_id is not None else "")
    return result_page("Sent to the room, waiting for its answer", "An den Raum gesendet",
                       "The room has not answered yet. Nothing is assumed until it does.", "info", extra)
