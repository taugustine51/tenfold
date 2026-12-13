PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS version (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    revision INTEGER NOT NULL
);
INSERT OR IGNORE INTO version VALUES (1, 0);

CREATE TABLE IF NOT EXISTS players (
    id TEXT PRIMARY KEY,
    session_hash TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 100 AND 3000),
    role TEXT NOT NULL,
    avatar INTEGER NOT NULL CHECK (avatar BETWEEN 0 AND 8)
);

CREATE TABLE IF NOT EXISTS matches (
    id TEXT PRIMARY KEY,
    host TEXT NOT NULL REFERENCES players(id),
    demo INTEGER NOT NULL CHECK (demo IN (0, 1)),
    status TEXT NOT NULL CHECK (status IN ('ready', 'live', 'finished', 'cancelled')),
    created_at REAL NOT NULL,
    deadline REAL,
    finished_at REAL,
    winner TEXT CHECK (winner IN ('A', 'B')),
    CHECK ((status = 'finished') = (winner IS NOT NULL)),
    CHECK ((status IN ('ready','live')) = (deadline IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS expirations ON matches(deadline) WHERE deadline IS NOT NULL;

-- A seat is either waiting (NULL) or reserved. Never delete and reinsert it
-- during a ready check, so requeues retain their original arrival order.
CREATE TABLE IF NOT EXISTS seats (
    player_id TEXT PRIMARY KEY REFERENCES players(id),
    joined_at REAL NOT NULL,
    match_id TEXT REFERENCES matches(id)
);
CREATE INDEX IF NOT EXISTS assignments ON seats(match_id, joined_at);

-- Immutable profile snapshots keep old results accurate after a profile edit.
-- Synthetic players only exist in this table and never occupy real seats.
CREATE TABLE IF NOT EXISTS roster (
    match_id TEXT NOT NULL REFERENCES matches(id),
    id TEXT NOT NULL,
    name TEXT NOT NULL,
    rating INTEGER NOT NULL,
    role TEXT NOT NULL,
    avatar INTEGER NOT NULL,
    team TEXT NOT NULL CHECK (team IN ('A', 'B')),
    accepted INTEGER NOT NULL DEFAULT 0 CHECK (accepted IN (0,1)),
    PRIMARY KEY (match_id, id)
);
CREATE INDEX IF NOT EXISTS personal_history ON roster(id, match_id);
