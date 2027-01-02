"""
engine/shiq.py
Make ShiQ v9 (engine/ratings_v9.py) the rating every page shows.

run_ratings() (v8) still runs first, because it fills baselines, Dec numbers
and other fields the pages read. apply_v9() then overwrites the ShiQ fields
with v9 values:

    global_rating, current_division_rating, rating_30, rating_35
        -> v9 shared rating (doubles strength)
    rating_timeline_30/35      -> v9 rating going INTO each match date
    rating_post_timeline_30/35 -> v9 rating after the last match that date

and adds:

    shiq_doubles  v9 shared rating r
    shiq_singles  r + singles offset (only for players with a singles line)
    shiq_singles_matches / shiq_matches  match counts behind those numbers
    shiq_v8       the old v8 number, kept for reference
    shiq_timeline {date: [ShiQ going in, ShiQ after]} across every level
    shiq_lines    {"match id|line": [ShiQ going in, ShiQ after]}, one per line

Players with no scored match keep their baseline, as before.
"""
from __future__ import annotations

import json
import os
import re
from typing import Optional

from engine import ratings as R
from engine import ratings_v9 as V9


def _div_key(division: str) -> str | None:
    if division == "3.5":
        return "35"
    if division in ("3.0", "2.5"):
        return "30"
    return None


# Start of season = every earlier season we have crawled, rolled forward
# (Shirin, 2026-11-27). Each player starts the FIRST crawled season they appear
# in at that season's roster level - 0.25 and is carried through every later
# match. Tested on 2026's 26.9k lines: chaining 2024 -> 2025 -> 2026 beats
# the 2025-only start a little; keeping the Dec 2025 TennisRecord number at
# half weight for core players beats dropping it.
HISTORY_YEARS = (2024, 2025)
SETTLED_MATCHES = 5          # enough earlier matches to drop the provisional boost
TR_CORE_WEIGHT = 0.5         # core players: blend the carried rating with Dec 2025 TennisRecord
TR_HISTORY_ENOUGH = 10       # ... only when they have fewer TennisLink matches than this in 2024-25
                             # (backtest 2026-11-27: TR adds nothing once a player has 10+ matches)
TR_DEC2023_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                               "data", "tr_dec2023_baselines.json")


def tr_dec2023_starts(crawl: dict, keys: dict[str, str], pbn: dict) -> dict[str, float]:
    """Hand-entered TennisRecord ratings as of Dec 2023 (last black rating),
    keyed like this year's events. They start the 2024 history chain for
    players with little TennisLink history, in place of roster level - 0.25,
    and replace the Dec 2025 TennisRecord blend for them."""
    try:
        with open(TR_DEC2023_FILE) as f:
            rows = json.load(f).get("players", [])
    except (OSError, ValueError):
        return {}
    by_name: dict[str, str] = {}
    for pid, k in keys.items():
        by_name.setdefault(crawl["people"][pid]["name"].lower(), k)
    for k, x in pbn.items():
        by_name[x["name"].lower()] = k
    out = {}
    for r in rows:
        k = by_name.get((r.get("name") or "").lower())
        if k and r.get("tr_rating") is not None:
            out[k] = float(r["tr_rating"])
    return out


def fill_line_starts(events: list, start: dict, have=()) -> int:
    """Players with no starting guess at all (no TennisRecord number, USTA level or level played) start at their
    first line's level - 0.25 (a combo line: half of it), never the engine's flat 3.0 (Shirin, 2026-12-10: no
    baselines presumed 3.0). Returns how many were filled."""
    n = 0
    for e in events:
        try:
            lv = float(e.division)
        except (TypeError, ValueError):
            continue
        v = (lv / 2 if lv > 5.5 else lv) - 0.25
        for k in e.winner_keys + e.loser_keys:
            if start.get(k) is None and k not in have:
                start[k] = v
                n += 1
    return n


def history_state(crawl: dict, keys: dict[str, str], pbn: dict, skip_refs: set,
                  years: tuple[int, ...] = HISTORY_YEARS,
                  known_starts: Optional[dict[str, float]] = None,
                  warm: Optional[dict[str, float]] = None, warm_prov: frozenset = frozenset()) -> V9.V9Result:
    """v9 run over every earlier crawled season, keyed like this year's
    events. People are matched across years by their TennisLink history link
    (stable per person), NV names by players.json key. Lines already in this
    year's events (``skip_refs``) or in an earlier year's crawl are dropped."""
    from engine import crawl_events as C
    by_url = {v.get("history_url"): keys[pid] for pid, v in crawl.get("people", {}).items()
              if v.get("history_url") and pid in keys}
    start: dict[str, float] = {}
    events = []
    seen = set(skip_refs)
    # people seen only in earlier seasons: {key: (crawl person id, person)}, newest season last
    past: dict[str, tuple] = {}
    current = set(keys.values())
    for year in years:
        old = C.load_crawl(year)
        if not old:
            continue
        ev, old_keys = C.crawl_events(old, pbn, [])
        remap = {}
        for pid, k in old_keys.items():
            url = old["people"][pid].get("history_url")
            remap[k] = by_url.get(url) or (f"url:{url}" if url else k)
            person = old["people"][pid]
            if remap[k] not in current:
                past[remap[k]] = (pid, person)
            try:
                b = float(person.get("ntrp")) - 0.25     # that season's roster level
            except (TypeError, ValueError):
                b = C.baseline_for(person, old.get("matches"))
            if b is not None:
                start.setdefault(remap[k], b)
        for e in ev:
            if sum(V9.games_won(e.score)) <= 0 or len(e.winner_keys) != len(e.loser_keys):
                continue
            ref = V9.line_ref(e)
            if ref in seen:
                continue
            seen.add(ref)
            e.winner_keys = [remap.get(x, x) for x in e.winner_keys]
            e.loser_keys = [remap.get(x, x) for x in e.loser_keys]
            events.append(e)
    events.sort(key=R._date_sort_key)
    fill_line_starts(events, start)
    known_starts = known_starts or {}
    start.update(known_starts)      # a real earlier rating beats a roster guess
    prov = frozenset(k for k in start if k not in known_starts)
    if warm:
        start.update(warm)
        prov = frozenset(k for k in prov if k not in warm or k in warm_prov)
    res = V9.run_v9(events, start, timelines=True, provisional_keys=prov)
    res.past_people = past
    res.events, res.start, res.provisional_keys = events, start, prov
    return res


# Season-end line placement (Shirin, 2026-12-02): where captains played someone,
# read against how strong that team was over the whole season, says something
# the scores don't. Per line: placement +1 (top line of that format in the
# match) .. -1 (bottom), plus the team's full-season match share (2*W/(W+L)-1,
# needs 3 decided matches), so D3 on an undefeated team ~ D1 on a .500 team.
# The published shIQ adds PLACEMENT_WEIGHT x the player's season average
# (3+ lines). Fit on 2024 -> 2025, checked 2025 -> 2026: Brier 0.1678 -> 0.1670
# (placement alone 0.1677). Per-match timelines stay unadjusted.
PLACEMENT_WEIGHT = 0.06
PLACEMENT_MIN_LINES = 3


def _line_no(label) -> Optional[int]:
    import re
    m = re.search(r"#\s*(\d+)", label or "")
    return int(m.group(1)) if m else None


def placement_adjustments(crawl: dict, keys: dict[str, str]) -> dict[str, float]:
    """{rating key: shIQ adjustment} from one season's crawl."""
    if not crawl:
        return {}
    matches = crawl.get("matches") or {}
    from engine.crawl_events import is_mixed
    rec: dict[str, list[int]] = {}
    for m in matches.values():
        if is_mixed(m):
            continue
        t = m.get("teams") or []
        if len(t) != 2:
            continue
        won = [sum(1 for ln in m.get("lines") or [] if ln.get("winner") == sd) for sd in ("home", "away")]
        if won[0] == won[1]:
            continue
        w = 0 if won[0] > won[1] else 1
        rec.setdefault(t[w], [0, 0])[0] += 1
        rec.setdefault(t[1 - w], [0, 0])[1] += 1
    out = {}
    for pid, person in (crawl.get("people") or {}).items():
        k = keys.get(pid)
        if not k:
            continue
        vals = []
        for mid, line, side in person.get("matches") or []:
            m = matches.get(mid) or {}
            if is_mixed(m):
                continue
            t = m.get("teams") or []
            x = _line_no(line)
            if len(t) != 2 or not x:
                continue
            singles = "Singles" in line
            n = max([_line_no(l.get("line")) or 0 for l in m.get("lines") or []
                     if ("Singles" in (l.get("line") or "")) == singles] or [0])
            if n < 2:
                continue
            w, l = rec.get(t[0] if side == "home" else t[1], (0, 0))
            team = (2 * w / (w + l) - 1) if w + l >= 3 else 0.0
            vals.append(1 - 2 * (x - 1) / (n - 1) + team)
        if len(vals) >= PLACEMENT_MIN_LINES:
            out[k] = PLACEMENT_WEIGHT * sum(vals) / len(vals)
    return out


# Rolling restart (Shirin, 2026-12-09, after how USTA sets a new player's rating): nobody's first matches
# lock in a guessed start. Every 3 months, a player still in their first year gets a new starting rating
# from all their matches so far (shrunk toward the old guess by n/(n+5)), and the whole history is rerun,
# so everyone who played them is re-scored against that number too. Graded forward (each quarter predicted
# from the run at its start): Brier 2025 0.2103 -> 0.2099, 2026 0.1990 -> 0.1985.
ROLL_MONTHS = 3
ROLL_SHRINK = 5.0
ROLL_ITERS = 2


def _event_day(e) -> Optional["datetime.date"]:
    import datetime
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(e.date))
    if m:
        return datetime.date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", str(e.date))
    return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def appeal_downs(key_par1: dict) -> dict[str, tuple[float, int]]:
    """{key: (appealed level - 0.25, first year it applies)} for players whose newest year-end rating is an
    appeal (A). rolling_starts uses it only when it's below the player's start: an appeal down is USTA saying
    the old level was too high (Shirin, 2026-12-16: Jill Spencer self-rated 4.0, appealed down to 3.5, plays
    like a 3.1, but her 3-line start kept most of the 4.0)."""
    import glob
    from urllib.parse import unquote
    by_par1: dict[str, tuple[float, int]] = {}
    from engine.ntrp_lists import list_files
    # state and section year-end lists (engine/ntrp_lists.py; not the lookups dict, which crashed apply_v9
    # 2026-12-26, nor the NV computer-calls list). The last appeal wins, so a section list's newer pull
    # beats the December state list. A later C doesn't undo an appeal down (Jeff Morrell: 3.5 A, then 3.5 C).
    for f, _, _ in list_files():
        try:
            rows = json.load(open(f))
        except (OSError, ValueError):
            continue
        for r in rows:
            m = re.search(r"par1=([^&]+)", r.get("history_url") or "")
            d = str(r.get("rating_date") or "")
            if not m or r.get("rating_type") != "A" or not d[-4:].isdigit():
                continue
            try:
                lv = float(r.get("level"))
            except (TypeError, ValueError):
                continue
            by_par1[unquote(m.group(1))] = (lv - 0.25, int(d[-4:]) + (1 if d.startswith("12/31") else 0))
    return {k: by_par1[p] for k, p in key_par1.items() if p in by_par1}


def rolling_starts(events: list, start: dict, provisional: set,
                   appeals: Optional[dict] = None) -> tuple[dict[str, float], frozenset]:
    """Warm starting ratings from quarterly restarts over ``events`` (chronological): {key: start}, and the
    keys still provisional at the end. ``appeals`` (appeal_downs): from the year an appeal down applies, the
    player's restarts lean on the appealed level instead of the old one, even after their start froze.
    Clean forward test (2026-12-16): 2026 Brier unchanged (.19306 vs .19307); Jill Spencer 3.35 -> 3.17."""
    appeals = appeals or {}
    import datetime
    days = [_event_day(e) for e in events]
    first: dict[str, "datetime.date"] = {}
    for e, d in zip(events, days):
        if d:
            for k in e.winner_keys + e.loser_keys:
                first.setdefault(k, d)
    if not first:
        return {}, frozenset(provisional)
    lo, hi = min(first.values()), max(d for d in days if d)
    bounds, y, m = [], lo.year, ((lo.month - 1) // ROLL_MONTHS) * ROLL_MONTHS + 1
    while datetime.date(y, m, 1) <= hi:
        y, m = (y + 1, m + ROLL_MONTHS - 12) if m + ROLL_MONTHS > 12 else (y, m + ROLL_MONTHS)
        bounds.append(datetime.date(y, m, 1))
    cur, prov = dict(start), set(provisional)
    frozen: dict[str, float] = {}  # key -> the prior its start froze with

    def prior(k, b):
        a = appeals.get(k)
        s0 = start.get(k) or 3.0
        return a[0] if a and b.year >= a[1] and a[0] < s0 - 1e-9 else s0
    for b in bounds:
        before = [e for e, d in zip(events, days) if d and d < b]
        if not before:
            continue
        for _ in range(ROLL_ITERS):
            r = V9.run_v9(before, cur, provisional_keys=frozenset(prov))
            for k, n in r.matches.items():
                if k not in first:
                    continue
                pr = prior(k, b)
                if k in frozen:
                    if frozen[k] == pr:
                        continue
                    frozen[k] = pr
                w = n / (n + ROLL_SHRINK)
                cur[k] = w * r.rating[k] + (1 - w) * pr
                if n >= SETTLED_MATCHES:
                    prov.discard(k)
        for k, f in first.items():
            if (b - f).days >= 365 and k not in frozen:
                frozen[k] = prior(k, b)
    return {k: v for k, v in cur.items() if k in first}, frozenset(prov)


def compute(players: list[dict], use_crawl: bool = True):
    """Run v9 over the standings data plus the TennisLink team crawl."""
    from engine import crawl_events as C
    pbn = R._build_players_by_name(players)
    events = R._collect_court_events(R._discover_standings_files(), pbn)
    baselines = V9.baselines_from_players(players)
    provisional: set[str] = set()
    crawl = C.load_rated_crawl() if use_crawl else None
    people = {}
    state = None
    if crawl:
        extra, keys = C.crawl_events(crawl, pbn, events)
        events += extra
        for pid, k in keys.items():
            if k.startswith("tl::"):
                baselines[k] = C.baseline_for(crawl["people"][pid], crawl.get("matches"))
                provisional.add(k)
                people[k] = crawl["people"][pid]
        dec23 = tr_dec2023_starts(crawl, keys, pbn)
        skip = {V9.line_ref(e) for e in events}
        state = history_state(crawl, keys, pbn, skip, known_starts=dec23)
        # rolling restart: warm starts from quarterly reruns over every season, then the real run
        allev = sorted(state.events + [e for e in events if e.winner_keys and len(e.winner_keys) == len(e.loser_keys)],
                       key=R._date_sort_key)
        key_par1 = {k: pid for pid, k in keys.items()}
        for k in {x for e in allev for x in e.winner_keys + e.loser_keys if x.startswith("url:")}:
            m = re.search(r"par1=([^&]+)", k)
            if m:
                from urllib.parse import unquote
                key_par1[k] = unquote(m.group(1))
        warm, warm_prov = rolling_starts(allev, {**baselines, **state.start},
                                         set(state.provisional_keys) | provisional, appeal_downs(key_par1))
        state = history_state(crawl, keys, pbn, skip, known_starts=dec23,
                              warm={k: v for k, v in warm.items() if k in state.start}, warm_prov=warm_prov)
        for k, v in warm.items():
            if k not in state.start:
                baselines[k] = v
                if k not in warm_prov:
                    provisional.discard(k)
        for k in list(state.rating):
            n = state.matches.get(k, 0)
            # Out-of-state playoff opponents with a hand-collected TennisRecord
            # number and little history keep that number.
            if k.startswith("tl::") and people.get(k) and C.tr_baseline(people[k]) is not None \
                    and n < SETTLED_MATCHES:
                del state.rating[k]
                continue
            if n < TR_HISTORY_ENOUGH and k not in dec23 and not k.startswith("tl::") and not k.startswith("url:") \
                    and baselines.get(k) is not None:
                state.rating[k] = TR_CORE_WEIGHT * baselines[k] + (1 - TR_CORE_WEIGHT) * state.rating[k]
            if n >= SETTLED_MATCHES:
                provisional.discard(k)
            else:
                provisional.add(k)
    events.sort(key=R._date_sort_key)
    before_fill = {k for k, v in baselines.items() if v is not None}
    if fill_line_starts(events, baselines, have=set(state.rating) if state is not None else ()):
        provisional |= {k for k, v in baselines.items() if v is not None and k not in before_fill}
    res = V9.run_v9(events, baselines, timelines=True,
                    provisional_keys=frozenset(provisional), state=state)
    if state is not None:
        # Earlier seasons' per-match shIQ, so player pages show it on 2024-25
        # rows too (Shirin, 2026-12-01). Older entries first: the page reads
        # them in insertion order.
        for k, tl in state.timeline.items():
            res.timeline[k] = {**tl, **res.timeline.get(k, {})}
        for k, tl in state.line_timeline.items():
            res.line_timeline[k] = {**tl, **res.line_timeline.get(k, {})}
        for k, tl in getattr(state, "line_singles", {}).items():
            res.line_singles[k] = {**tl, **res.line_singles.get(k, {})}
    res.crawl_people = people
    # players who sat out this season keep their earlier seasons' shIQ (Shirin, 2026-12-03: Tamara Vargas,
    # 2024-25 only, had a page with no shIQ)
    res.past_state = state
    # Season-end placement adjustment on the published number
    res.placement_adj = placement_adjustments(crawl, keys) if crawl else {}
    for k, adj in res.placement_adj.items():
        if k in res.rating:
            res.rating[k] += adj
    return pbn, res


def _all_levels_timeline(res, k: str) -> dict[str, list[float]]:
    """date -> [ShiQ going into that date's first match, ShiQ after its last],
    across every level and league (rating_timeline_30/35 cover 3.0/3.5 only)."""
    by_date: dict[str, list[float]] = {}
    # res.timeline entries were created in match order, so the first entry
    # for a date holds the earliest pre and later entries the later posts.
    for (_div, date), (pre, post) in res.timeline.get(k, {}).items():
        if date in by_date:
            by_date[date][1] = round(post, 4)
        else:
            by_date[date] = [round(pre, 4), round(post, 4)]
    return by_date


def _line_timeline(res, k: str) -> dict[str, list[float]]:
    """{"match id|line": [ShiQ going in, ShiQ after]}: each line's own change,
    so two matches on one day each show theirs."""
    return {ref: [round(a, 4), round(b, 4)] for ref, (a, b) in res.line_timeline.get(k, {}).items()}


SINGLES_SHRINK = 10.0  # singles offset shrunk by n/(n+10) singles lines, as Sharks and Matchups use it


def _line_singles(res, k: str) -> dict[str, list[float]]:
    """{"match id|line": [singles strength going in, after]} for singles lines (engine scale, no no-singles
    penalty): shIQ + singles offset shrunk by n/(n+10) singles lines, as of that line (Shirin, 2026-12-23:
    a singles line shows the singles rating)."""
    def ss(r, o, n):
        return round(r + o * n / (n + SINGLES_SHRINK), 4)
    return {ref: [ss(*v[:3]), ss(*v[3:6])] for ref, v in (getattr(res, "line_singles", {}) or {}).get(k, {}).items()}


def _write_crawl_people(res) -> int:
    """ShiQ for crawled players who aren't in players.json."""
    from engine.shiq_display import lp_pack
    out = {}
    top = _levels_played(res)
    form = _level_form(res, top)
    s_today, asof = _strength_anchors(res, _own_levels(res, getattr(res, "_pbn", {}) or {}))
    for k, person in getattr(res, "crawl_people", {}).items():
        if k not in res.matches:
            continue
        sm = res.singles_matches.get(k, 0)
        out[k[4:]] = {"name": person["name"], "area": person.get("area"),
                      "level": person.get("level"),
                      "shiq": round(res.rating[k], 4), "matches": res.matches[k],
                      "shiq_singles": round(res.singles(k), 4) if sm else None,
                      "singles_matches": sm,
                      "timeline": _all_levels_timeline(res, k),
                      "lines": _line_timeline(res, k),
                      "level_played": s_today.get(k, _level_played(top, k, person.get("level"), form)),
                      "lp_dates": lp_pack(asof.get(k, ({}, {}))[0])}
    st = getattr(res, "past_state", None)
    for k, (pid, person) in (getattr(st, "past_people", None) or {}).items():
        # this season's run carries the earlier seasons' state, so their numbers are in res as well
        src = res if k in res.matches and k in res.rating else st
        if pid in out or k not in src.matches or k not in src.rating:
            continue
        sm = src.singles_matches.get(k, 0)
        out[pid] = {"name": person["name"], "area": person.get("area"),
                    "level": person.get("level"),
                    "shiq": round(src.rating[k], 4), "matches": src.matches[k],
                    "shiq_singles": round(src.singles(k), 4) if sm else None,
                    "singles_matches": sm,
                    "timeline": _all_levels_timeline(res, k),
                    "lines": _line_timeline(res, k),
                    "level_played": s_today.get(k, _level_played(top, k, person.get("level"), form)),
                    "lp_dates": lp_pack(asof.get(k, ({}, {}))[0]),
                    "past": True}
    from engine.crawl_people import save_crawl_people
    save_crawl_people(out, R.PLAYERS_JSON.parent)
    # singles strength per singles line, beside it
    sl = {}
    for k, person in getattr(res, "crawl_people", {}).items():
        if k[4:] in out and (v := _line_singles(res, k)):
            sl[k[4:]] = v
    for k, (pid, person) in (getattr(st, "past_people", None) or {}).items():
        if pid in out and pid not in sl and (v := _line_singles(res, k)):
            sl[pid] = v
    (R.PLAYERS_JSON.parent / "shiq_crawl_slines.json").write_text(json.dumps(sl, separators=(",", ":")))
    return len(out)


def _level_num(text) -> Optional[float]:
    try:
        v = float(str(text or "").split()[0])
    except (ValueError, IndexError):
        return None
    return v if 1.0 <= v <= 5.5 else None   # 6.0+ are combo (sum) levels


def _levels_played(res) -> dict[str, float]:
    """Highest single NTRP level each player has played a line at (combo,
    mixed and unknown divisions ignored)."""
    # only lines in the FORM_DAYS before the player's last line: a level that aged out of the form window left a
    # bare ceiling with no results behind it (Anahi Sanchez: one lost 4.5 line in Apr 2024 anchored her at a flat
    # 4.5 from Apr 2026, while her 4.0 play was what counted)
    def day(d):
        try:
            m, dd, y = (int(x) for x in d.split("/"))
            return y * 372 + m * 31 + dd
        except (ValueError, AttributeError):
            return None
    st = getattr(res, "past_state", None)
    last: dict[str, int] = {}
    for e, _ in list(getattr(st, "pre_match", None) or []) + list(res.pre_match):
        t = day(e.date)
        if t is not None:
            for k in e.winner_keys + e.loser_keys:
                last[k] = max(last.get(k, t), t)
    top: dict[str, float] = {}
    for e, _ in res.pre_match:
        lv, t = _level_num(e.division), day(e.date)
        if lv is None:
            continue
        for k in e.winner_keys + e.loser_keys:
            if t is not None and last.get(k, t) - t > FORM_DAYS:
                continue
            if lv > top.get(k, 0.0):
                top[k] = lv
    return top


FORM_DAYS = 744      # results at the top level played: lines in the two years before the player's last line
FORM_PRIOR = 5       # game share shrunk toward 50% by n / (n + FORM_PRIOR) lines
FORM_SLOPE = 1.4     # display ceiling vs that game share: 50% -> level - 0.20, 60% -> level - 0.06, 75% -> level + 0.15
FORM_AT_50 = -0.20


def _level_form(res, top: dict) -> dict[str, tuple[int, float]]:
    """{player: (lines, game share)} at their top level played, over the FORM_DAYS
    before their last line (Shirin, 2026-12-07: showing 3.5-4.0 says "a 4.0
    player", which needs results at 3.5 to back it, not just a high engine number)."""
    from engine.ratings_v9 import games_won

    def day(d):
        try:
            m, dd, y = (int(x) for x in d.split("/"))
            return y * 372 + m * 31 + dd
        except (ValueError, AttributeError):
            return None
    st = getattr(res, "past_state", None)   # earlier seasons are a separate run: count their lines too
    events = list(getattr(st, "pre_match", None) or []) + list(res.pre_match)
    last: dict[str, int] = {}
    for e, _ in events:
        t = day(e.date)
        if t is not None:
            for k in e.winner_keys + e.loser_keys:
                last[k] = max(last.get(k, t), t)
    acc: dict[str, list] = {}
    for e, _ in events:
        lv, t = _level_num(e.division), day(e.date)
        if lv is None or t is None:
            continue
        w, l = games_won(e.score or "")
        if w + l == 0:
            continue
        for k, g in [(k, w) for k in e.winner_keys] + [(k, l) for k in e.loser_keys]:
            if top.get(k) == lv and last[k] - t <= FORM_DAYS:
                a = acc.setdefault(k, [0, 0, 0])
                a[0] += 1; a[1] += g; a[2] += w + l
    return {k: (n, g / tot) for k, (n, g, tot) in acc.items() if tot}


def _level_played(top: dict, k: str, own, form: Optional[dict] = None) -> Optional[float]:
    """Display ceiling anchor (shiq_display eases anything above it toward
    anchor + CEILING_UP). Starts from the higher of the player's own level and
    the highest level they've played; when that is the level they've played,
    their game share there over the last year moves it: about 50% keeps them
    inside that level's band, about 75% lets them show as a low next level."""
    vals = [v for v in (top.get(k), _level_num(own)) if v]
    if not vals:
        return None
    lv = max(vals)
    f = (form or {}).get(k)
    if not f or top.get(k) != lv:
        return lv
    from engine.shiq_display import CEILING_UP
    n, share = f
    s = 0.5 + (share - 0.5) * n / (n + FORM_PRIOR)
    cap = lv + max(-0.45, min(CEILING_UP, FORM_AT_50 + FORM_SLOPE * (s - 0.5)))
    return round(cap - CEILING_UP, 4)


def _level_played_asof(res) -> dict[str, tuple[dict, dict]]:
    """{player: ({date: anchor}, {"match id|line": anchor})}: the display ceiling anchor as it stood on each date the
    player played, from the levels they had played up to that day and their results at the top one over the
    FORM_DAYS before it (Shirin, 2026-12-15: Nicole Palichat's January 2024 lines were capped by her 2026 play at
    3.5; you can't show a level you hadn't played yet). Same rule as _level_played, without hindsight."""
    from engine.ratings_v9 import games_won, line_ref
    from engine.shiq_display import CEILING_UP

    def day(d):
        try:
            m, dd, y = (int(x) for x in d.split("/"))
            return y * 372 + m * 31 + dd
        except (ValueError, AttributeError):
            return None
    st = getattr(res, "past_state", None)
    events = [e for e, _ in list(getattr(st, "pre_match", None) or []) + list(res.pre_match)]
    events = [(day(e.date), e) for e in events]
    events = sorted((t, i, e) for i, (t, e) in enumerate(events) if t is not None)
    lvs: dict[str, list] = {}    # player -> [(day, level)]
    seen: dict[str, list] = {}   # player -> [(day, level, games won, games played)]
    out: dict[str, tuple[dict, dict]] = {}
    # a date's anchor counts every line played that day (they're on court at that level)
    by_day: dict[int, list] = {}
    for t, _i, e in events:
        by_day.setdefault(t, []).append(e)
    for t in sorted(by_day):
        es = by_day[t]
        for e in es:
            lv = _level_num(e.division)
            w, l = games_won(e.score or "")
            for k, g in [(k, w) for k in e.winner_keys] + [(k, l) for k in e.loser_keys]:
                if lv is not None:
                    lvs.setdefault(k, []).append((t, lv))
                if lv is not None and w + l:
                    seen.setdefault(k, []).append((t, lv, g, w + l))
        for e in es:
            for k in e.winner_keys + e.loser_keys:
                # top level within the form window (same rule as _levels_played)
                lv = max((x for d, x in lvs.get(k, []) if t - d <= FORM_DAYS), default=None)
                if lv is None:
                    continue
                at = [(g, n) for d, x, g, n in seen.get(k, []) if x == lv and t - d <= FORM_DAYS]
                anc = lv
                if at:
                    n, share = len(at), sum(g for g, _ in at) / sum(n_ for _, n_ in at)
                    sv = 0.5 + (share - 0.5) * n / (n + FORM_PRIOR)
                    anc = round(lv + max(-0.45, min(CEILING_UP, FORM_AT_50 + FORM_SLOPE * (sv - 0.5))) - CEILING_UP, 4)
                dates, refs = out.setdefault(k, ({}, {}))
                dates[e.date] = anc
                refs[line_ref(e)] = anc
    return out


def _own_levels(res, pbn: dict) -> dict:
    """{player key: own NTRP level} for players.json people and crawled people (this and earlier seasons)."""
    out = {k: _level_num(p.get("ntrp_rating")) for k, p in (pbn or {}).items()}
    st = getattr(res, "past_state", None)
    for k, (_pid, person) in (getattr(st, "past_people", None) or {}).items():
        out.setdefault(k, _level_num(person.get("level")))
    for k, person in getattr(res, "crawl_people", {}).items():
        out[k] = _level_num(person.get("level")) or out.get(k)
    return {k: v for k, v in out.items() if v is not None}


STRENGTH_PRIOR = 5.0   # proven strength leans toward the player's own NTRP level - 0.20 until n / (n + 5) lines


def _strength_anchors(res, own_levels: dict) -> tuple[dict, dict]:
    """Display ceiling anchors from PROVEN STRENGTH (Shirin, 2026-12-24: "8 games off Seda says a ton about my
    level"; the ceiling must judge whom you played, not the NTRP of the flight). Each line's "plays like" =
    the opponents' SHOWN rating going into the line + the strength gap the game share implies, minus half the
    partner's edge over you (wins next to a much stronger partner prove less). The anchor is the mean over the
    FORM_DAYS before the date, shrunk toward own level - 0.20 by n / (n + STRENGTH_PRIOR); the display then eases
    toward anchor + CEILING_UP. Shown ratings come from the earlier level-and-games anchors (_level_played_asof),
    so this is one pass over them. Returns ({player: anchor today}, {player: ({date: anchor}, {ref: anchor})}).
    Trial 2026-12-24: Nevada teammates 0.10+ apart in the engine shown in the wrong order 468 -> 278."""
    from engine.ratings_v9 import games_won, line_ref
    from engine.shiq_display import to_display
    from engine.bump import implied_gap
    cached = getattr(res, "_strength_anchor_cache", None)
    if cached is not None:
        return cached

    def day(d):
        try:
            m, dd, y = (int(x) for x in d.split("/"))
            return y * 372 + m * 31 + dd
        except (ValueError, AttributeError):
            return None
    old = _level_played_asof(res)
    st = getattr(res, "past_state", None)
    lt: dict = {}
    for src in (getattr(st, "line_timeline", None) or {}, res.line_timeline):
        for k, refs in src.items():
            lt.setdefault(k, {}).update(refs)
    events = [e for e, _ in list(getattr(st, "pre_match", None) or []) + list(res.pre_match)]
    seen_refs = set()
    pl: dict[str, list] = {}
    top_by: dict[str, list] = {}
    for e in events:
        t = day(e.date)
        if t is None or not e.winner_keys or len(e.winner_keys) != len(e.loser_keys):
            continue
        ref = line_ref(e)
        if ref in seen_refs:
            continue
        seen_refs.add(ref)
        lv = _level_num(e.division)
        if lv is not None:
            for k in e.winner_keys + e.loser_keys:
                top_by.setdefault(k, []).append((t, lv))
        w, l = games_won(e.score or "")
        if w + l == 0:
            continue

        def shown(k):
            pre = (lt.get(k) or {}).get(ref)
            if not pre:
                return None
            o = old.get(k)
            anc = o[1].get(ref, o[0].get(e.date)) if o else None
            return to_display(pre[0], anc)
        sw = [shown(k) for k in e.winner_keys]
        sl = [shown(k) for k in e.loser_keys]
        if None in sw or None in sl:
            continue
        for own, opp, keys, g in ((sw, sl, e.winner_keys, w), (sl, sw, e.loser_keys, l)):
            od = sum(opp) / len(opp)
            gap = implied_gap(g / (w + l))
            for i, k in enumerate(keys):
                partner = [x for j, x in enumerate(own) if j != i]
                v = od + gap - ((partner[0] - own[i]) / 2 if partner else 0.0)
                pl.setdefault(k, []).append((t, e.date, ref, v))

    def anchor(k, vs, t):
        lv = own_levels.get(k)
        if lv is None:
            lv = max((x for d, x in top_by.get(k, []) if d <= t and t - d <= FORM_DAYS), default=None)
        prior = lv - 0.20 if lv is not None else sum(vs) / len(vs)
        return round((sum(vs) + STRENGTH_PRIOR * prior) / (len(vs) + STRENGTH_PRIOR), 4)
    today: dict[str, float] = {}
    asof: dict[str, tuple[dict, dict]] = {}
    for k, rows in pl.items():
        rows.sort()
        last = rows[-1][0]
        today[k] = anchor(k, [v for t, _, _, v in rows if last - t <= FORM_DAYS], last)
        dates, refs = asof.setdefault(k, ({}, {}))
        for t, d, ref, _v in rows:
            a = anchor(k, [v for t2, _, _, v in rows if t2 <= t and t - t2 <= FORM_DAYS], t)
            dates[d] = a
            refs[ref] = a
    # people with no rated line keep the level-and-games anchors
    for k, v in old.items():
        asof.setdefault(k, v)
    res._strength_anchor_cache = (today, asof)
    return today, asof


def _c_level(ntrp: Optional[str]) -> Optional[float]:
    parts = (ntrp or "").split()
    if len(parts) == 2 and parts[1] == "C":
        try:
            return float(parts[0])
        except ValueError:
            return None
    return None


def _fit_display_map(pbn: dict, res) -> None:
    """Fit and save the shIQ display map (engine/shiq_display.py) on Nevada
    players with a computer rating."""
    from engine import shiq_display as D
    pairs = []
    for k, p in pbn.items():
        lv = _c_level(p.get("ntrp_rating"))
        if lv and (p.get("state") or "NV").upper() == "NV" and k in res.matches:
            pairs.append((res.rating[k], lv))
    for k, person in getattr(res, "crawl_people", {}).items():
        lv = _c_level(person.get("level"))
        if lv and person.get("area") == "NEVADA" and k in res.matches:
            pairs.append((res.rating[k], lv))
    m = D.fit(pairs)
    D.save(m)
    print(f"  [shiq display] map fit on {m['players']} NV C-rated players {m['levels']}")


def apply_v9(players: list[dict] | None = None, save: bool = True) -> dict:
    from engine.shiq_display import lp_pack
    own = players is None
    if own:
        players = R._load(R.PLAYERS_JSON, [])
    pbn, res = compute(players)
    top = _levels_played(res)
    form = _level_form(res, top)
    s_today, asof = _strength_anchors(res, _own_levels(res, pbn))
    n = 0
    for k, p in pbn.items():
        # Call right after run_ratings(), while global_rating is still v8's.
        p["shiq_v8"] = p.get("global_rating")
        if k not in res.matches:
            for f in ("shiq_singles", "shiq_doubles", "shiq_matches",
                      "shiq_singles_matches", "shiq_timeline", "shiq_lines", "shiq_slines",
                      "shiq_level_played", "shiq_lp_dates", "shiq_lp_lines"):
                p.pop(f, None)
            bl = p.get("dynamic_rating_baseline")
            if bl is not None:
                for f in ("global_rating", "current_division_rating",
                          "rating_30", "rating_35"):
                    p[f] = bl
                for div in ("30", "35"):
                    p[f"rating_timeline_{div}"] = {}
                    p[f"rating_post_timeline_{div}"] = {}
            continue
        p["shiq_level_played"] = s_today.get(k, _level_played(top, k, p.get("ntrp_rating"), form))
        p["shiq_lp_dates"], p["shiq_lp_lines"] = (lp_pack(x) for x in asof.get(k, ({}, {})))
        r = round(res.rating[k], 4)
        for f in ("global_rating", "current_division_rating", "rating_30", "rating_35"):
            p[f] = r
        p["shiq_doubles"] = r
        p["shiq_matches"] = res.matches[k]
        sm = res.singles_matches.get(k, 0)
        p["shiq_singles_matches"] = sm
        if sm:
            p["shiq_singles"] = round(res.singles(k), 4)
        else:
            p.pop("shiq_singles", None)
        for div in ("30", "35"):
            p[f"rating_timeline_{div}"] = {}
            p[f"rating_post_timeline_{div}"] = {}
        p["shiq_timeline"] = _all_levels_timeline(res, k)
        p["shiq_lines"] = _line_timeline(res, k)
        if sl := _line_singles(res, k):
            p["shiq_slines"] = sl
        else:
            p.pop("shiq_slines", None)
        for (division, date), (pre, post) in res.timeline.get(k, {}).items():
            dk = _div_key(division)
            if dk is None:
                continue
            p[f"rating_timeline_{dk}"][date] = round(pre, 4)
            p[f"rating_post_timeline_{dk}"][date] = round(post, 4)
        n += 1
    n_crawl = 0
    if own and save:
        R._save(R.PLAYERS_JSON, players)
        n_crawl = _write_crawl_people(res)
        _fit_display_map(pbn, res)
    print(f"  [shiq v9] {n} players rated from {len(res.pre_match)} court lines"
          f" (+{n_crawl} crawled players not in players.json)")
    return {"players": n, "lines": len(res.pre_match)}


if __name__ == "__main__":
    apply_v9()
