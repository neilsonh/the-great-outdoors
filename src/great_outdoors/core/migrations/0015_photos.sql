CREATE TABLE IF NOT EXISTS thing_photos (
    thing_id TEXT PRIMARY KEY REFERENCES things(id),
    url TEXT NOT NULL,
    page TEXT NOT NULL,
    author TEXT,
    license TEXT,
    license_url TEXT
);
