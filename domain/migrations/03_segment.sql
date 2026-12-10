CREATE TABLE segments (
    segment TEXT PRIMARY KEY,
    scan TEXT NOT NULL REFERENCES roll_scans(scan),
    from_tick INTEGER NOT NULL,
    to_tick INTEGER NOT NULL CHECK(to_tick>from_tick),
    staff TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1,
    spool_revision INTEGER NOT NULL DEFAULT 1,
    UNIQUE(scan,from_tick,to_tick)
);
CREATE TABLE holes (
    segment TEXT NOT NULL REFERENCES segments(segment),
    track INTEGER NOT NULL CHECK(track>0),
    tick INTEGER NOT NULL CHECK(tick>=0),
    visible TEXT NOT NULL DEFAULT 'yes' CHECK(visible IN ('yes','no')),
    PRIMARY KEY(segment,track,tick)
);
