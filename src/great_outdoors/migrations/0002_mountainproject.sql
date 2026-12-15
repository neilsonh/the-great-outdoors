CREATE SCHEMA IF NOT EXISTS src_mountainproject;

CREATE TABLE IF NOT EXISTS src_mountainproject.sitemaps (
    url TEXT PRIMARY KEY,
    fetched_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS src_mountainproject.routes (
    mp_id BIGINT PRIMARY KEY,
    climb_id UUID NOT NULL UNIQUE,
    url TEXT NOT NULL,
    priority SMALLINT NOT NULL,
    listed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    fetched_at TIMESTAMPTZ,
    status TEXT,
    length_ft INTEGER,
    pitches INTEGER,
    lat DOUBLE PRECISION,
    lon DOUBLE PRECISION,
    stars NUMERIC(3, 1),
    votes INTEGER
);

CREATE INDEX IF NOT EXISTS routes_to_read ON src_mountainproject.routes (priority, mp_id) WHERE fetched_at IS NULL;
