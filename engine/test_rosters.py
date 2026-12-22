"""sitedata/<st>/rosters.js: every team's roster names for Team matchups' search (Shirin, 2026-12-22)."""
import json
import tempfile
import unittest
from pathlib import Path

from engine.build_site import write_rosters


class RostersTest(unittest.TestCase):
    def test_names_per_team(self):
        seasons = [
            {"state": "NV", "year": 2024, "P": [["p1", "Valerie Witherspoon"], ["p2", "Shi Oskooi"]],
             "teams": {"spring-a": {"ro": [[0, "3.5", 3.3], [1, "3.5", 3.2]]}}},
            {"state": "NV", "year": 2026, "P": [["p1", "Valerie Witherspoon"]],
             "teams": {"fall-b": {"ro": [["~Guest Player", "3.0", None], [0, "3.5", 3.8]]}, "fall-c": {}}},
        ]
        with tempfile.TemporaryDirectory() as d:
            write_rosters(Path(d), seasons)
            s = (Path(d) / "rosters.js").read_text(encoding="utf-8")
        out = json.loads(s[s.index("{"):s.rindex("}") + 1])
        names = {k: [out["N"][i] for i in v] for k, v in out["R"].items()}
        self.assertEqual(names, {"2024~spring-a": ["Valerie Witherspoon", "Shi Oskooi"],
                                 "2026~fall-b": ["Guest Player", "Valerie Witherspoon"], "2026~fall-c": []})


if __name__ == "__main__":
    unittest.main()
