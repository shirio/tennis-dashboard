# Bringing a new region onto Tennis Menace

Use this every time Shirin says "add <region>". A region is done only when every box is ticked and the
audit at the bottom shows no gaps. Work goes in separate PRs; Shirin merges on her go.

Region code: the two-letter code the site uses (`ut`, `co`, `sf` ...). Check it doesn't collide with a real
state code before picking it: NorCal's lists are `ntrp_nc_*` but `NC` is North Carolina, so NorCal's site
code is `SF`.

## 1. Data (TennisLink pulls run on Shirin's Mac, through the Crawl thread)

- [ ] **Year-end NTRP lists** for every year we show: `data/ntrp_<code>_<year>.json` (the list in force for the
      season, plus next year's list once it's out). Every player we have must have a current official level.
- [ ] **Match crawl** for each season we show: `data/crawl/<year>/<code>.json` (walk TennisLink's per-year list
      for the area). Shirin decides how many past years (UT/ID/CO/MT/WY: 2026 only, 2026-12-03).
- [ ] **Twice-weekly crawls** (Mon + Thu mornings) include the region; every crawl ends with an engine rerun +
      rebuild.
- [ ] **Team rosters + captains**: every league team has a roster and a captain (`scrapers/tl_team_captains.py`).
      Captains name renamed playoff teams ("NV · Edge").
- [ ] **"Then" NTRP for every roster slot**: the year-end list level, else the level on that season's team roster
      (`build_site.season_level`, `build_directory._tl_year_levels`), else `data/opponent_rosters`. Mid-year moves up
      show as D. Target: 0 blanks for the region's own players.
- [ ] **WTN pull**: `data/wtn/<month>/<code>.json` (USTA profile, Mac).
- [ ] **League schedule**: `data/schedule/<code>-<year>.json` for the schedule page and Home card.
- [ ] **Deadlines and key dates** for the coming year, each in the schedule's Key dates (with its Playoffs filter):
      registration open/close per league, Districts/area playoff dates, and the section's Sectionals dates and
      entry deadlines plus Nationals in `data/schedule/events-<year>.json` (`python -m engine.schedule`; "Not posted
      yet" clears itself). League pages' Playoffs tab shows the same dates.
- [ ] **Registration polls**: next year's teams as they form (`data/tl_rosters_<year>_<code>.json`, Mac), so
      Key dates and Match days chips open the teams being formed.
- [ ] **Re-crawl next year's list** at month end while appeals land (Dec 30 task) and include the region.

## Things only Shirin can get (ask her early, in one message)

Some sources block scripts or exist only as PDFs, so these need her by hand. List every one that applies in the
first gap table, as an ask, with the link to the page she should open.

- [ ] **League schedule**: the region's yearly league calendar (PDF, Google Sheet or web page). If the host is
      blocked from the cloud or shows a bot check (e.g. idtennis.com, utahtennis.com, constantcontact PDFs), ask
      her for full-page screenshots or an upload. Sources so far: memory `schedule-sources`.
- [ ] **Sectionals and Nationals dates** for the coming year, when the section's page isn't readable.
- [ ] **Playoff rules**: how many teams each area or district sends to Sectionals, wildcards and runner-up spots,
      and the knockout format. Our data shows results, not who qualified or why (2026-12-11: Goldman 4.5b went
      to NorCal Sectionals after losing its area playoff).
- [ ] **TennisLink sign-in** on her Mac when a crawl hits a CAPTCHA (the crawler stops instead of retrying).
- [ ] **TennisRecord numbers**, only if the seeding check says the region needs them (TR blocks scripts).

Never ask her for something TennisLink can't give: past year-end lists can't be pulled, so previous levels
always come from past team rosters (Shirin, 2026-12-21).

## 2. Ratings

- [ ] **shIQ runs on all their matches** (engine reads every `data/crawl/<year>/*.json`). Check every own-region
      player with a non-mixed match has a shIQ.
      **Audit by count, not by presence or accuracy:** report `players with shIQ / own-region players with a
      non-mixed match` for the area (check both `players.json` and `data/shiq_crawl_people/`). Anything under ~95% means
      the engine was not run on that area; run it before checking anything else. (2026-12-09: NorCal had shIQ for
      ~2,000 of 15,700 players, only opponents of NV/Nationals teams. The audit missed it because it measured pick
      accuracy, which quietly skipped lines where nobody had a rating, and a few players having shIQ looked like ✓.)
- [ ] **Seeding decision, told to Shirin**: say plainly whether the region needs TennisRecord seeding. TR blocks
      scripts, so any TR numbers need her browser. Measure first: compare early-season pick accuracy (lines where
      someone has < 4 matches) against Nevada, which starts from 2024-25 history + TR.
- [ ] **Bump** calls for the region (needs the season's list levels) and, when next year's list lands, a score
      against it before Shirin trusts it.
- [ ] **WTN fold check** for Bump on the region (`WTN_BLEND`), like UT/ID/CO.

## 3. Site parity (all-states build: `ALL_STATES=1`, deploy builds everything in CI)

- [ ] **Pickers + map**: region in `STATE_NAMES` (engine/build_site.py); section in `AREA_SECTION` /
      `AREA_DISTRICT` (build_site.py) and `AREA_SEC` / `SEC_SHORT` (assets/site.js) if it's outside
      Intermountain; map shape in `assets/maps.js`. Selectable and colored on the section map, the state map
      and the State menu on EVERY page type (root pages, directories, player pages via `sitedata/states.js`).
      Never "no data yet" for a region with data.
- [ ] **Player pages** in the region's folder (`players/<code>/` for Intermountain states, a section folder
      otherwise) for everyone we have data on, any year. Player pages show the region in the header.
- [ ] **Players directory** `<code>_directory.html`: current + next-year levels, roster fills, shIQ (singles and
      doubles), WTN, W-L, Bump.
- [ ] **League, team, match, playoff pages**: `sitedata/<code>/` for each season.
- [ ] **Schedule page** and Home schedule card.
- [ ] **Home, every seasonal card** (site.js `homeMode`; preview any month with `?panel=`): check each has rows
      in `sitedata/<code>/index.js` (`home`, `bumpWatch`), ups only, levels in gender color, no Bump score:
      - **Bumped** (Dec-Jan): ups from the newest year-end list vs the year before (levels from past rosters).
      - **shIQ watch** (Feb-Jun): **Rising** (biggest shIQ gain over the 30 days ending at the region's newest
        rated match) and **Winning** (best record this season), 5 each.
      - **EoY Bump watch** (Jul-Nov): likely ups, top 10.
      - **Follows** and the **schedule card**.
      - A region with an area picker (NorCal, VA, MD): each area's top lists too, and the cards follow the area.
- [ ] **Search**: region's people and teams in `sitedata/<code>/people.js` + index.
- [ ] **Out-of-region playoff opponents** link to their own pages (state/section folders).
- [ ] **Sitemap + R2**: deploy picks up the new files (check the CI log's `[site]` line lists the region).
- [ ] **Hard-coded Nevada**: grep `"NEVADA"`, `"NV"`, `IM_AREAS`, `_STATE_CODES` for spots that skip the region.
- [ ] **FAQ numbers** if shIQ/Bump accuracy tables change.

## 4. Check before saying it's done

- [ ] Staging republished and the link sent with the report.
- [ ] Spot-check on the live site (after deploy): one player page, the directory, a team page, a playoff page,
      Home with the region picked, search for a player, and the map from a player page.
- [ ] Gap table posted to Shirin, with anything that needs her (TR seeding, Mac pulls) stated as an ask.
