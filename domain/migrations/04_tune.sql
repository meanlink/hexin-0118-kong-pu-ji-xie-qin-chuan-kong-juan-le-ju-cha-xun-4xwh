CREATE TABLE tunes (
    tune TEXT PRIMARY KEY,
    collection TEXT NOT NULL,
    title TEXT NOT NULL,
    meter INTEGER NOT NULL CHECK(meter BETWEEN 2 AND 12),
    revision INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','retired')),
    UNIQUE(collection,title)
);
CREATE TABLE motif (
    tune TEXT NOT NULL REFERENCES tunes(tune),
    track INTEGER NOT NULL,
    offset_tick INTEGER NOT NULL,
    PRIMARY KEY(tune,track,offset_tick)
);
