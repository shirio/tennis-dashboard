-- One row per page view. Visitor fields are copied onto each row so every
-- breakdown can filter every other one. No IP address or user agent is kept.
CREATE TABLE hits (
  id      INTEGER PRIMARY KEY,
  ts      INTEGER NOT NULL,          -- unix ms
  day     TEXT    NOT NULL,          -- YYYY-MM-DD, Pacific time
  vid     TEXT    NOT NULL,          -- random id kept in the visitor's browser
  sid     TEXT    NOT NULL,          -- random id per visit (browser session)
  item    TEXT    NOT NULL,          -- canonical page key (see lib.pageInfo)
  kind    TEXT    NOT NULL,          -- home, player, team, league, match, ...
  st      TEXT    NOT NULL DEFAULT '',  -- site state the page is about (nv, ut, ...)
  src     TEXT    NOT NULL DEFAULT '',  -- where the visit came from (Direct, Google, Reddit, ...)
  device  TEXT    NOT NULL DEFAULT '',  -- Phone, Tablet, Desktop
  browser TEXT    NOT NULL DEFAULT '',
  os      TEXT    NOT NULL DEFAULT '',
  country TEXT    NOT NULL DEFAULT '',
  region  TEXT    NOT NULL DEFAULT '',  -- US state code for US visitors
  new     INTEGER NOT NULL DEFAULT 0    -- 1 on a visitor's first day
);
CREATE INDEX hits_day ON hits(day);
CREATE INDEX hits_day_vid ON hits(day, vid);
CREATE INDEX hits_sid ON hits(sid);

-- page labels (player or team name) shown in the top-pages lists
CREATE TABLE pages (
  item  TEXT PRIMARY KEY,
  label TEXT NOT NULL,
  path  TEXT NOT NULL
);

-- site searches, with how many results each showed
CREATE TABLE searches (
  id      INTEGER PRIMARY KEY,
  ts      INTEGER NOT NULL,
  day     TEXT    NOT NULL,
  vid     TEXT    NOT NULL,
  sid     TEXT    NOT NULL,
  q       TEXT    NOT NULL,          -- lowercased, as typed
  n       INTEGER NOT NULL,          -- results shown
  kind    TEXT    NOT NULL DEFAULT '',  -- page the search was typed on
  st      TEXT    NOT NULL DEFAULT '',
  src     TEXT    NOT NULL DEFAULT '',
  device  TEXT    NOT NULL DEFAULT '',
  browser TEXT    NOT NULL DEFAULT '',
  os      TEXT    NOT NULL DEFAULT '',
  country TEXT    NOT NULL DEFAULT '',
  region  TEXT    NOT NULL DEFAULT '',
  new     INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX searches_day ON searches(day);

-- first day each visitor was seen (decides new vs returning server-side)
CREATE TABLE visitors (
  vid   TEXT PRIMARY KEY,
  first TEXT NOT NULL
);
