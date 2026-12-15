CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE import_runs (
    id BIGSERIAL PRIMARY KEY,
    source TEXT NOT NULL,
    version TEXT,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'complete', 'failed')),
    rows_written INTEGER NOT NULL DEFAULT 0,
    note TEXT
);

CREATE TABLE places (
    id BIGSERIAL PRIMARY KEY,
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    location geography(Point, 4326),
    approximate BOOLEAN NOT NULL DEFAULT false,
    url TEXT,
    details JSONB NOT NULL DEFAULT '{}',
    first_import_id BIGINT NOT NULL REFERENCES import_runs(id),
    last_import_id BIGINT NOT NULL REFERENCES import_runs(id),
    first_seen TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source, source_id)
);

CREATE INDEX places_location ON places USING gist (location);
CREATE INDEX places_kind ON places (kind);
