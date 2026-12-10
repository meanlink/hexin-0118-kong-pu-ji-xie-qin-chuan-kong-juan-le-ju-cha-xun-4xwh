CREATE TABLE IF NOT EXISTS demo_manifest (
    fixture TEXT PRIMARY KEY,
    installed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE piano_rolls (
    roll TEXT PRIMARY KEY,
    box TEXT NOT NULL,
    channels INTEGER NOT NULL CHECK(channels BETWEEN 8 AND 96),
    width_mm REAL NOT NULL CHECK(width_mm>0),
    material TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    state TEXT NOT NULL DEFAULT 'stored' CHECK(state IN ('stored','friable')),
    UNIQUE(box,roll)
);
