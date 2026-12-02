from engine import wtn


def test_state_pulls_return_dicts():
    # Both loaders read data/wtn/<month>/<state>.json and must return a dict
    # keyed by TennisLink id (a merge once dropped load_state_pulls' return).
    dbl = wtn.load_state_pulls("doubles")
    assert isinstance(dbl, dict) and dbl
    assert all(isinstance(v, (int, float)) for v in list(dbl.values())[:50])
    tl = wtn.by_tl_id()
    assert isinstance(tl, dict) and tl
