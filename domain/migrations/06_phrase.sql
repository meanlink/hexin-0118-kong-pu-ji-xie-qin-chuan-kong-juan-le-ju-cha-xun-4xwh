-- 乐句查寻展柜：定位证与晚到验孔记录（Solo-BingwuYear-11）。
-- 定位证是签认时的不可变快照；验孔把某一遍独有的端孔标成破口后，
-- 只翻转证的效力状态（state='revoked'），证上起点坐标保持签认值。

CREATE TABLE IF NOT EXISTS phrase_holes (
    case_id TEXT NOT NULL,
    pass_id TEXT NOT NULL,
    track INTEGER NOT NULL CHECK(track>0),
    time_ms REAL NOT NULL CHECK(time_ms>=0),
    tick INTEGER,
    role TEXT NOT NULL DEFAULT 'plain' CHECK(role IN ('phrase','end','plain')),
    verdict TEXT NOT NULL DEFAULT 'intact' CHECK(verdict IN ('intact','tear')),
    PRIMARY KEY(case_id,pass_id,track,time_ms)
);

CREATE TABLE IF NOT EXISTS phrase_inspections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL,
    pass_id TEXT NOT NULL,
    track INTEGER NOT NULL CHECK(track>0),
    time_ms REAL NOT NULL CHECK(time_ms>=0),
    verdict TEXT NOT NULL CHECK(verdict IN ('intact','tear')),
    note TEXT NOT NULL DEFAULT '',
    recorded_by TEXT NOT NULL DEFAULT 'hole-inspector',
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS phrase_certificates (
    cert_no TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    roll TEXT NOT NULL,
    pass_id TEXT NOT NULL,
    tune TEXT NOT NULL,
    title TEXT NOT NULL,
    start_ms REAL NOT NULL,
    start_cell INTEGER NOT NULL,
    start_tick REAL NOT NULL,
    step_ms REAL NOT NULL,
    phrase_cells TEXT NOT NULL,
    phrase_ms TEXT NOT NULL,
    snapshot_json TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'valid' CHECK(state IN ('valid','revoked')),
    signed_by TEXT NOT NULL DEFAULT 'restorer',
    signed_at TEXT NOT NULL,
    revoked_at TEXT,
    revoked_reason TEXT
);

CREATE INDEX IF NOT EXISTS idx_phrase_cert_case
    ON phrase_certificates(case_id, state);
CREATE INDEX IF NOT EXISTS idx_phrase_holes_case
    ON phrase_holes(case_id, pass_id);
