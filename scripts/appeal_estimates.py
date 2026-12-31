"""Our estimate of the computer's rating for everyone at the end of a finished rating year:
data/appeal_estimates_<year>.json, {TennisLink id: estimate}. engine/build_directory.py reads it to tell which way a
year-end appeal went outside Nevada, where we have no list from before the appeals.

    python scripts/appeal_estimates.py 2026     (about 3 minutes)

Run it once after the year's last counted match (Nov 8) is crawled, before the year-end lists come out."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main(year: int) -> None:
    from engine import bump as B, crawl_events as C, ratings as R
    from engine.build_directory import _par1
    from engine.crawl_history import person_player_keys
    data = json.loads((ROOT / "data" / "players.json").read_text())
    data = data.get("players", data) if isinstance(data, dict) else data
    players = list(data.values()) if isinstance(data, dict) else data
    pbn = R._build_players_by_name(players)
    B.GENDER.update(B.load_genders())
    events, starts, letters, playoffs, levels, _ = B.year_end_inputs(players, pbn, year)
    playoffs = playoffs - B.little_known_playoffs(events, playoffs)
    starts = {k: s if k.startswith("tl::") or k in B.TR_STARTS else
              B.mid_level_start((levels.get(k) or (None,))[0], s) for k, s in starts.items()}
    est, counts = B.fit_year_end(events, starts, letters, playoffs, known_through={})

    def is_nv(k: str) -> bool:
        return B.is_nv_crawl_key(k) if k.startswith("tl::") else (pbn[k].get("state") or "NV").upper() == "NV" if k in pbn else False
    est = B.recenter_levels(est, counts, levels, is_nv)
    crawl = C.load_crawl(year)
    core = person_player_keys(players, crawl)
    key_of = {p.get("id"): k for k, p in pbn.items()}
    out = {}
    for cpid, p in crawl["people"].items():
        tl = p.get("tl_pid") or _par1(p.get("history_url"))
        k = "tl::" + cpid if "tl::" + cpid in est else key_of.get((core.get(cpid) or {}).get("id"))
        if tl and k in est and counts.get(k, 0) >= B.MIN_MATCHES:
            out.setdefault(tl, round(est[k], 2))
    f = ROOT / "data" / f"appeal_estimates_{year}.json"
    f.write_text("{\n" + ",\n".join(f"{json.dumps(k)}: {v}" for k, v in sorted(out.items())) + "\n}\n")
    print(f"{len(out)} players -> {f}")


if __name__ == "__main__":
    main(int(sys.argv[1]))
