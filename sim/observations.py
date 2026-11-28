"""
Scripted "camera" for the board simulator.

Produces one `Observation` per frame period (REAL time): a valid/invalid inference, the person-mask
area mask_pct (the board's CONTRACTS §12.7 p_on/p_off thresholds turn it into presence), frame_id,
infer_ms, a desk-zone signature per zone (window/center/door) that the board's desk diff compares
against its captured baseline, and a global-change flag (lighting change / camera moved).

Fault injection: freeze() stops frames entirely (frame_id stops, presence -> unknown after
sensor_ttl_ms); set_valid(False) keeps frames coming but with no valid inference.
Scenarios: timed scripts of camera actions, see SCENARIOS / load_scenario().
"""
from __future__ import annotations

import random
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from sim.policy import CHECKED_ZONES, Observation
except ImportError:  # pragma: no cover - run as a loose file
    from policy import CHECKED_ZONES, Observation  # type: ignore

Step = Tuple[int, str, Tuple[Any, ...]]      # (offset_ms, action, args)


class ScriptedCamera:
    def __init__(self, frame_period_ms: int = 200, seed: int = 7, infer_base_ms: int = 68,
                 first_frame_id: int = 10000, desk_enabled: bool = True):
        self.frame_period_ms = int(frame_period_ms)
        self.infer_base_ms = int(infer_base_ms)
        self.first_frame_id = int(first_frame_id)
        self._rng = random.Random(seed)
        self.presence = "none"          # what the scene shows
        self.valid = True               # the inference produces a valid result
        self.frozen = False             # no frames at all
        self.desk_enabled = desk_enabled
        self.mask_override: Optional[float] = None   # explicit mask area % (threshold tests)
        self.global_change = False      # lighting change / camera moved (> g_max)
        self.desk: Dict[str, int] = {z: 0 for z in CHECKED_ZONES}   # 0 = as on the clean desk
        self._item_serial = 0
        self.frame_id = self.first_frame_id
        self._next_ms: Optional[int] = None
        self._script: List[Tuple[int, int, str, Tuple[Any, ...]]] = []
        self._script_n = 0

    # ---------------------------------------------------------------- scene controls
    def set_presence(self, presence: str) -> None:
        if presence not in ("person", "none"):
            raise ValueError("presence must be person|none")
        self.presence = presence
        self.valid = True
        self.mask_override = None

    def set_mask(self, pct: float) -> None:
        """Frames carry exactly this person-mask area (% of the frame); the board's p_on/p_off
        thresholds decide. Cleared by set_presence()."""
        pct = float(pct)
        if not 0.0 <= pct <= 100.0:
            raise ValueError("mask_pct must be 0..100")
        self.mask_override = pct
        self.valid = True

    def set_global_change(self, on: bool) -> None:
        self.global_change = bool(on)

    def set_valid(self, valid: bool) -> None:
        self.valid = bool(valid)

    def freeze(self) -> None:
        self.frozen = True

    def unfreeze(self, now_ms: Optional[int] = None) -> None:
        self.frozen = False
        if now_ms is not None:
            self._next_ms = now_ms

    def desk_change(self, zone: str) -> None:
        """Something new appears in (or moves within) a desk zone."""
        if zone not in CHECKED_ZONES:
            raise ValueError(f"zone must be one of {CHECKED_ZONES}")
        self._item_serial += 1
        self.desk[zone] = self._item_serial

    def desk_clear(self, zone: Optional[str] = None) -> None:
        """Zone (or all zones) back to exactly how the clean desk looked."""
        zones = CHECKED_ZONES if zone in (None, "all") else (zone,)
        for z in zones:
            if z not in CHECKED_ZONES:
                raise ValueError(f"zone must be one of {CHECKED_ZONES}")
            self.desk[z] = 0

    def reboot(self) -> None:
        """Board reset: the frame counter restarts; the room (scene, faults) stays as it is."""
        self.frame_id = self.first_frame_id
        self._next_ms = None

    def status(self) -> Dict[str, Any]:
        return {"presence": self.presence, "valid": self.valid, "frozen": self.frozen,
                "mask_override": self.mask_override, "global_change": self.global_change,
                "desk": dict(self.desk), "frame_id": self.frame_id,
                "frame_period_ms": self.frame_period_ms, "script_pending": len(self._script)}

    # ---------------------------------------------------------------- scripting
    def schedule(self, at_ms: int, action: str, *args: Any) -> None:
        if action not in _ACTIONS:
            raise ValueError(f"unknown camera action {action!r}")
        self._script_n += 1
        self._script.append((int(at_ms), self._script_n, action, args))
        self._script.sort()

    def load_scenario(self, name: str, t0_ms: int) -> None:
        if name not in SCENARIOS:
            raise ValueError(f"unknown scenario {name!r}; have {sorted(SCENARIOS)}")
        self._script.clear()
        for offset, action, args in SCENARIOS[name]:
            self.schedule(t0_ms + offset, action, *args)

    def _apply_due(self, upto_ms: int) -> None:
        while self._script and self._script[0][0] <= upto_ms:
            at, _, action, args = self._script.pop(0)
            if action == "unfreeze":
                self.unfreeze(at)
            else:
                _ACTIONS[action](self, *args)

    # ---------------------------------------------------------------- frames
    def poll(self, now_ms: int) -> List[Observation]:
        """All frames completed up to now_ms (call often; deterministic for a given seed)."""
        if self._next_ms is None:
            self._next_ms = now_ms
        out: List[Observation] = []
        while self._next_ms <= now_ms:
            t = self._next_ms
            self._apply_due(t)
            if not self.frozen:
                out.append(self._frame(t))
            self._next_ms = t + self.frame_period_ms
        self._apply_due(now_ms)
        return out

    def _frame(self, t: int) -> Observation:
        self.frame_id += 1
        infer = self.infer_base_ms + self._rng.randint(-4, 6)
        if not self.valid:
            presence, mask = None, 0.0
        elif self.mask_override is not None:
            presence, mask = ("person" if self.mask_override > 0 else "none"), self.mask_override
        elif self.presence == "person":
            presence, mask = "person", round(self._rng.uniform(12.0, 24.0), 1)
        else:
            presence, mask = "none", 0.0
        desk = dict(self.desk) if self.desk_enabled else None
        return Observation(frame_id=self.frame_id, t_ms=t, presence=presence,
                           mask_pct=mask, infer_ms=infer, desk=desk,
                           global_change=self.global_change)


_ACTIONS: Dict[str, Callable[..., None]] = {
    "person": lambda cam: cam.set_presence("person"),
    "none": lambda cam: cam.set_presence("none"),
    "invalid": lambda cam: cam.set_valid(False),
    "valid": lambda cam: cam.set_valid(True),
    "freeze": lambda cam: cam.freeze(),
    "unfreeze": lambda cam: cam.unfreeze(),
    "desk_change": lambda cam, zone: cam.desk_change(zone),
    "desk_clear": lambda cam, zone=None: cam.desk_clear(zone),
}

# Named scenarios: (offset_ms from load, action, args)
SCENARIOS: Dict[str, List[Step]] = {
    "empty": [(0, "none", ()), (0, "desk_clear", ())],
    "occupied": [(0, "person", ())],
    # someone works, leaves the umbrella on the window desk, walks out after 8 s
    "leave_item": [(0, "person", ()), (500, "desk_change", ("window",)), (8000, "none", ())],
    # someone works then leaves cleanly after 8 s
    "leave_clean": [(0, "person", ()), (8000, "none", ()), (8000, "desk_clear", ())],
    # empty room, then the camera freezes after 4 s (stale sensor -> presence unknown)
    "stale": [(0, "none", ()), (4000, "freeze", ())],
    # frames keep coming but the model produces no valid result after 4 s
    "no_inference": [(0, "none", ()), (4000, "invalid", ())],
    # flicker: alternating person/none every 1 s (never a complete absence window)
    "flicker": [(i * 1000, "person" if i % 2 == 0 else "none", ()) for i in range(30)],
}
