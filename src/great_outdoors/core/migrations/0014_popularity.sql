CREATE TABLE IF NOT EXISTS popularity (
    thing_id TEXT PRIMARY KEY REFERENCES things(id),
    measure TEXT NOT NULL,
    amount BIGINT NOT NULL,
    area TEXT,
    popular BOOLEAN NOT NULL DEFAULT false
);
