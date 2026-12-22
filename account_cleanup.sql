CREATE TABLE IF NOT EXISTS nomo_cleanup (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    revision INTEGER NOT NULL,
    entries TEXT NOT NULL
);
INSERT OR IGNORE INTO nomo_cleanup (id, revision, entries) VALUES (1, 0, '{}');
