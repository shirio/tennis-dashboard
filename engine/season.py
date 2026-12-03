"""When Bump forecasts are shown.

Bump forecasts only make sense from July through November, once enough of the season is in and before
the year-end lists come out (Shirin, 2026-12-03, matching Home's "EoY Bump watch" months). Off-season
the site hides every forecast: the directory's Bump columns, the player page's Bump box and the dashed
step on its rating graph, and the Home follow card's Bump line. assets/site.js has the same check
(TM.bumpSeason) for the parts drawn in the browser.

TM_BUMP_SEASON=1 / 0 forces it on or off for a build (previews and screenshots).
"""
import os
from datetime import date

BUMP_MONTHS = range(7, 12)  # July to November


def bump_season(today: date | None = None) -> bool:
    force = os.environ.get("TM_BUMP_SEASON")
    if force in ("0", "1"):
        return force == "1"
    return (today or date.today()).month in BUMP_MONTHS
