BEGIN TRANSACTION;
CREATE TABLE divisions (
    id INTEGER PRIMARY KEY,
    guild_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    season TEXT NOT NULL DEFAULT 'Season 1',
    fixtures_channel_id INTEGER,
    results_channel_id INTEGER,
    post_time TEXT NOT NULL DEFAULT '18:00',      -- HH:MM, league timezone
    matchdays_per_post INTEGER NOT NULL DEFAULT 1,
    promote_count INTEGER NOT NULL DEFAULT 0,      -- top N highlighted green
    relegate_count INTEGER NOT NULL DEFAULT 0,     -- bottom N highlighted red
    status TEXT NOT NULL DEFAULT 'setup',          -- setup | running | finished
    next_matchday INTEGER NOT NULL DEFAULT 1,      -- next matchday to announce
    last_post_date TEXT,                           -- YYYY-MM-DD of last daily post
    recapped_through INTEGER NOT NULL DEFAULT 0,   -- last matchday whose results were posted
    champion_announced INTEGER NOT NULL DEFAULT 0, auto_register INTEGER NOT NULL DEFAULT 0, tier INTEGER,
    UNIQUE (guild_id, name, season)
);
CREATE TABLE fixtures (
    id INTEGER PRIMARY KEY,
    division_id INTEGER NOT NULL REFERENCES divisions(id),
    matchday INTEGER NOT NULL,
    home_id INTEGER NOT NULL REFERENCES players(id),
    away_id INTEGER NOT NULL REFERENCES players(id),
    home_goals INTEGER,
    away_goals INTEGER,
    status TEXT NOT NULL DEFAULT 'scheduled',  -- scheduled | pending | confirmed | disputed
    reported_by INTEGER,                       -- discord id of reporter
    report_message_id INTEGER,                 -- bot message awaiting confirmation
    reported_at TEXT,
    confirmed_at TEXT,
    note TEXT
);
CREATE TABLE meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
INSERT INTO "meta" VALUES('admin_channel_id','1579462384131768371');
INSERT INTO "meta" VALUES('guild_id','1579452554708779040');
INSERT INTO "meta" VALUES('cursor:1579462384131768371','1579498260278812766');
CREATE TABLE players (
    id INTEGER PRIMARY KEY,
    division_id INTEGER NOT NULL REFERENCES divisions(id),
    discord_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    team TEXT, avatar TEXT,
    UNIQUE (division_id, discord_id)
);
CREATE TABLE screenshots (
    id INTEGER PRIMARY KEY,
    fixture_id INTEGER NOT NULL REFERENCES fixtures(id),
    path TEXT NOT NULL,                 -- relative to the website folder
    message_id INTEGER,
    uploaded_by INTEGER,
    status TEXT NOT NULL DEFAULT 'new', -- new | read | failed | skipped
    stats TEXT,                         -- JSON, oriented home/away
    error TEXT,
    created_at TEXT
);
COMMIT;
