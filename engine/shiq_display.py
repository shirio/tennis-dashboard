"""shIQ display scale (Shirin, 2026-11-30).

The engine's shIQ is tuned for prediction: its game-score curve is flat, so
a player who keeps winning 6-0 6-1 climbs far past the NTRP range (a 3.5 C at
5.05). Users read any number like 3.47 as an NTRP rating, so pages show a
*display* number instead: one monotone map from engine shIQ to an NTRP-like
scale. Order never changes, and win odds and Bump still use the engine number,
so accuracy is untouched.

The map is quantile matching on Nevada players with a computer (C) rating:
the k-th lowest engine shIQ maps to the k-th lowest of their "NTRP targets",
where a level-X player's targets are spread evenly over (X - 0.5, X]. So the
displayed numbers are spread the way NTRP levels are, and a typical 3.5 C
shows about 3.25.

Evidence ceiling (Shirin, 2026-11-30): a number like 4.21 tells users "plays
like a 4.5", which needs evidence. So the display never goes more than one
level above the highest level a player has played (or their own level, if
higher): above that level L it eases smoothly toward L + 0.25 and never
reaches it (a low number of the next level at most; Shirin 2026-12-07). Players at or below L are unchanged, and order within a ceiling
is kept.
"""
from __future__ import annotations

import bisect
import copy
import json
import math
from pathlib import Path
from typing import Iterable, Optional

MAP_JSON = Path("data") / "shiq_display_map.json"
KNOTS = 101            # stored quantiles (0%, 1%, ... 100%)
TAIL_SLOPE = 0.5       # beyond the fitted range, move half as fast as the engine number
CEILING_UP = 0.15      # display stays below its anchor + this (Shirin 2026-12-07: 0.5 let Arika Carrier, never at 4.0, show 3.98)
MIN_PLAYERS = 50

_knots: Optional[tuple[list[float], list[float]]] = None


def fit(pairs: Iterable[tuple[float, float]]) -> dict:
    """pairs: (engine shIQ, USTA level) for C-rated players. Returns the map."""
    pairs = [(float(x), float(lv)) for x, lv in pairs if x is not None and lv]
    if len(pairs) < MIN_PLAYERS:
        raise ValueError(f"need {MIN_PLAYERS}+ C-rated players, got {len(pairs)}")
    raw = sorted(x for x, _ in pairs)
    by_level: dict[float, int] = {}
    for _, lv in pairs:
        by_level[lv] = by_level.get(lv, 0) + 1
    target = sorted(lv - 0.5 + 0.5 * (i + 0.5) / n
                    for lv, n in by_level.items() for i in range(n))
    n = len(raw)
    xs, ys = [], []
    for q in range(KNOTS):
        i = round(q * (n - 1) / (KNOTS - 1))
        x, y = raw[i], target[i]
        if xs and x <= xs[-1]:        # ties in the engine number: keep the map a function
            ys[-1] = y
            continue
        xs.append(round(x, 4))
        ys.append(round(max(y, ys[-1]) if ys else y, 4))
    return {"engine": xs, "display": ys, "players": n,
            "levels": {str(k): v for k, v in sorted(by_level.items())}}


def save(m: dict, path: Path = MAP_JSON) -> None:
    global _knots
    path.write_text(json.dumps(m, indent=1))
    _knots = (m["engine"], m["display"])


def _load() -> Optional[tuple[list[float], list[float]]]:
    global _knots
    if _knots is None and MAP_JSON.exists():
        m = json.loads(MAP_JSON.read_text())
        _knots = (m["engine"], m["display"])
    return _knots


def _interp(x: float, xs: list[float], ys: list[float], tail: float) -> float:
    if x <= xs[0]:
        return ys[0] + (x - xs[0]) * tail
    if x >= xs[-1]:
        return ys[-1] + (x - xs[-1]) * tail
    i = bisect.bisect_right(xs, x)
    x0, x1, y0, y1 = xs[i - 1], xs[i], ys[i - 1], ys[i]
    return y0 + (y1 - y0) * (x - x0) / (x1 - x0)


def _ceil(d: float, level: Optional[float]) -> float:
    if not level or d <= level:
        return d
    return level + CEILING_UP * math.tanh((d - level) / CEILING_UP)


def _unceil(d: float, level: Optional[float]) -> float:
    if not level or d <= level:
        return d
    t = min((d - level) / CEILING_UP, 0.999999)
    return level + CEILING_UP * math.atanh(t)


def to_display(x, level: Optional[float] = None):
    """Engine shIQ -> display number. None stays None; no map = unchanged.
    level: highest NTRP level the player has played (the evidence ceiling)."""
    if x is None:
        return None
    k = _load()
    if not k:
        return x
    return round(_ceil(_interp(float(x), k[0], k[1], TAIL_SLOPE), level), 4)


def from_display(y, level: Optional[float] = None):
    """Display number -> engine shIQ (for win odds computed from page data)."""
    if y is None:
        return None
    k = _load()
    if not k:
        return y
    return round(_interp(_unceil(float(y), level), k[1], k[0], 1.0 / TAIL_SLOPE), 4)


_levels_by_name: dict[str, float] = {}


def level_played(name: str) -> Optional[float]:
    """Evidence ceiling of a player seen by display_player, by name."""
    return _levels_by_name.get(" ".join((name or "").lower().split()))


_PLAYER_SCALARS = ("global_rating", "current_division_rating", "rating_30", "rating_35",
                   "shiq_singles", "shiq_doubles", "shiq")


def _map_value(v, level=None):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return to_display(v, level)
    if isinstance(v, str):
        try:
            return to_display(float(v), level)
        except ValueError:
            return v
    if isinstance(v, list):
        return [_map_value(x, level) for x in v]
    return v


def lp_pack(m: dict) -> str:
    """{key: anchor} as one compact string ("key=anchor;..."), to keep the ratings files small."""
    return ";".join(f"{k}={v:.3f}" for k, v in m.items())


def lp_unpack(s) -> dict:
    if isinstance(s, dict):
        return s
    out = {}
    for part in (s or "").split(";"):
        k, _, v = part.rpartition("=")
        if k:
            out[k] = float(v)
    return out


def display_player(p: dict) -> dict:
    """Copy of a players.json / shiq_crawl_people record with every shIQ value
    on the display scale (scalars, per-date timelines, per-line timelines)."""
    q = copy.copy(p)
    level = p.get("shiq_level_played") or p.get("level_played")
    if level and p.get("name"):
        _levels_by_name[" ".join(p["name"].lower().split())] = level
    for f in _PLAYER_SCALARS:
        if q.get(f) is not None:
            q[f] = _map_value(q[f], level)
    # history is capped by what the player had played by then, not by today's evidence (Shirin, 2026-12-15)
    by_date = lp_unpack(p.get("shiq_lp_dates") or p.get("lp_dates"))
    by_line = lp_unpack(p.get("shiq_lp_lines") or p.get("lp_lines"))
    for f, v in p.items():
        if (f.startswith("rating_timeline_") or f.startswith("rating_post_timeline_")
                or f in ("shiq_timeline", "shiq_lines", "shiq_slines", "timeline", "lines")) and isinstance(v, dict):
            asof = by_line if f in ("shiq_lines", "shiq_slines", "lines") else by_date
            q[f] = {d: _map_value(x, asof.get(d, level)) for d, x in v.items()}
    return q


def display_players(players: list[dict]) -> list[dict]:
    return [display_player(p) for p in players]


def display_crawl_people(people: dict) -> dict:
    return {pid: display_player(p) for pid, p in people.items()}
