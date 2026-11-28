"""Fixture rooms (CONTRACTS §0/§7): static, backend-simulated, always "fixture": true.
v1.1: booking ids (they match the booking store, bookings.py), colour and claimed.

They are read-only context for the corridor/signpost views and must be labelled
as fixtures in the UI. They never pretend to be board data: source="simulator".
"""
from __future__ import annotations

import copy

_DEFAULTS: list[dict] = [
    {
        "room": "Z.3.04a",
        "distance": "35 m",
        "label": "Groupwork room Z.3.04a",
        "step_free": False,
        "seats": 8,
        "state": "IN_USE",
        "presence": "person",
        "booking": {"id": 3, "start": "13:00", "end": "15:00", "lend_ok": False},
        "eco": False,
        "color": "red",
        "claimed": True,
    },
    {
        "room": "Smart Box 1",
        "distance": "15 m",
        "label": "Smart Box 1",
        "step_free": True,
        "seats": 4,
        "state": "FREE",
        "presence": "none",
        "booking": None,
        "eco": False,
        "color": "green",
        "claimed": False,
    },
    {
        "room": "Smart Box 2",
        "distance": "18 m",
        "label": "Smart Box 2",
        "step_free": False,
        "seats": 4,
        "state": "BOOKED_HELD",
        "presence": "person",
        "booking": {"id": 5, "start": "14:00", "end": "15:00", "lend_ok": False},
        "eco": False,
        "color": "red",
        "claimed": True,
    },
    {
        "room": "Smart Box 3",
        "distance": "20 m",
        "label": "Smart Box 3",
        "step_free": False,
        "seats": 2,
        "state": "FREE",
        "presence": "none",
        "booking": None,
        "eco": False,
        "color": "green",
        "claimed": False,
    },
    {
        "room": "Smart Box 4",
        "distance": "24 m",
        "label": "Smart Box 4",
        "step_free": False,
        "seats": 2,
        "state": "ECO",
        "presence": "none",
        "booking": {"id": 6, "start": "16:00", "end": "17:00", "lend_ok": True},
        "eco": True,
        "color": "green",
        "claimed": False,
    },
]


def default_fixtures() -> dict[str, dict]:
    """Fresh copies keyed by room name, shaped like a board `state` frame + metadata."""
    out: dict[str, dict] = {}
    for f in copy.deepcopy(_DEFAULTS):
        out[f["room"]] = {
            "room": f["room"],
            "fixture": True,
            "label": f["label"],
            "distance": f["distance"],  # walking distance from Z.2.11b (signpost; illustrative)
            "step_free": f["step_free"],
            "seats": f["seats"],
            "state": {
                "v": 1,
                "kind": "state",
                "fixture": True,
                "room": f["room"],
                "state": f["state"],
                "presence": f["presence"],
                "source": "simulator",
                "scene": "na",
                "local_hold": False,
                "booking": f["booking"],
                "lease": None,
                "notice_remaining_s": 0,
                "desk": {"zone": "none", "status": "no_baseline"},
                "eco": f["eco"],
                "color": f["color"],      # v1.1 §11.2 (static: fixtures do not tick)
                "claimed": f["claimed"],
            },
            "booking": f["booking"],
            "color": f["color"],
            "color_source": "fixture",
            "link": None,
        }
    return out
