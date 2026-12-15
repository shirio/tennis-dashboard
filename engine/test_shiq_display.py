"""shIQ display evidence ceiling: never more than one level above the highest level played."""
from engine import shiq_display as D


def test_ceiling_eases_toward_one_level_up_and_inverts():
    assert D._ceil(3.4, 3.5) == 3.4                      # at or below level played: unchanged
    for d in (3.6, 3.8, 4.0, 4.2):
        c = D._ceil(d, 3.5)
        assert 3.5 < c < 3.65                             # never reaches anchor + CEILING_UP
        assert abs(D._unceil(c, 3.5) - d) < 1e-6
    assert D._ceil(3.8, 3.5) < D._ceil(4.0, 3.5)          # order kept
    assert D._ceil(4.44, None) == 4.44                     # no evidence info: unchanged


def test_placement_adjustments_reward_top_lines_on_strong_teams():
    from engine.shiq import placement_adjustments, PLACEMENT_WEIGHT
    lines = [{"line": f"#{i} Doubles", "winner": "home"} for i in (1, 2, 3)]
    matches = {f"m{j}": {"teams": ["A", "B"], "lines": lines} for j in range(3)}   # A 3-0
    crawl = {"matches": matches, "people": {
        "top": {"matches": [(f"m{j}", "#1 Doubles", "home") for j in range(3)]},
        "low": {"matches": [(f"m{j}", "#3 Doubles", "away") for j in range(3)]},
        "few": {"matches": [("m0", "#1 Doubles", "home")]}}}
    adj = placement_adjustments(crawl, {"top": "t", "low": "l", "few": "f"})
    assert abs(adj["t"] - PLACEMENT_WEIGHT * 2) < 1e-9     # top line (+1) on a 3-0 team (+1)
    assert abs(adj["l"] - PLACEMENT_WEIGHT * -2) < 1e-9    # bottom line on a 0-3 team
    assert "f" not in adj                                   # under 3 lines
