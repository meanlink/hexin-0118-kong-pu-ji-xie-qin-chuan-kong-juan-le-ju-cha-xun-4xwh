CREATE TABLE matches (
    match_key TEXT PRIMARY KEY,
    segment TEXT NOT NULL REFERENCES segments(segment),
    tune TEXT NOT NULL REFERENCES tunes(tune),
    segment_revision INTEGER NOT NULL,
    tune_revision INTEGER NOT NULL,
    lag_ms REAL,
    ratio REAL,
    similarity REAL,
    state TEXT NOT NULL DEFAULT 'valid' CHECK(state IN ('valid','stale')),
    UNIQUE(segment,tune,segment_revision,tune_revision)
);
