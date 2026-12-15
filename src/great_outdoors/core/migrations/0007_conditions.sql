CREATE SCHEMA IF NOT EXISTS src_wildfire;

CREATE TABLE IF NOT EXISTS src_wildfire.perimeters (
    id TEXT PRIMARY KEY,
    irwin_id TEXT,
    name TEXT,
    category TEXT,
    state TEXT,
    acres DOUBLE PRECISION,
    discovered_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ,
    attributes JSONB NOT NULL,
    geom geometry(MultiPolygon, 4326),
    current BOOLEAN NOT NULL DEFAULT true,
    first_seen TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS perimeters_geom ON src_wildfire.perimeters USING gist (geom);
CREATE INDEX IF NOT EXISTS perimeters_current ON src_wildfire.perimeters (current);

CREATE SCHEMA IF NOT EXISTS src_avalanche;

CREATE TABLE IF NOT EXISTS src_avalanche.zones (
    id TEXT PRIMARY KEY,
    name TEXT,
    center TEXT,
    center_id TEXT,
    state TEXT,
    timezone TEXT,
    link TEXT,
    geom geometry(MultiPolygon, 4326),
    first_seen TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS zones_geom ON src_avalanche.zones USING gist (geom);

CREATE TABLE IF NOT EXISTS src_avalanche.forecasts (
    zone_id TEXT NOT NULL REFERENCES src_avalanche.zones(id),
    day DATE NOT NULL,
    danger TEXT,
    danger_level INTEGER,
    off_season BOOLEAN,
    starts_at TIMESTAMPTZ,
    ends_at TIMESTAMPTZ,
    travel_advice TEXT,
    warning JSONB,
    read_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (zone_id, day)
);
