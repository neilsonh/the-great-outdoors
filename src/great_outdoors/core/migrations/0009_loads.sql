CREATE TABLE IF NOT EXISTS loads (
    source TEXT PRIMARY KEY,
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    result TEXT
);
