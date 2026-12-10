CREATE TABLE roll_scans (
    scan TEXT PRIMARY KEY,
    roll TEXT NOT NULL REFERENCES piano_rolls(roll),
    reader TEXT NOT NULL,
    ticks INTEGER NOT NULL CHECK(ticks>=12),
    direction INTEGER NOT NULL CHECK(direction IN (-1,1)),
    step_ms REAL NOT NULL CHECK(step_ms>0),
    revision INTEGER NOT NULL DEFAULT 1,
    state TEXT NOT NULL DEFAULT 'checked' CHECK(state IN ('checked','rejected'))
);
