CREATE SCHEMA IF NOT EXISTS src_snotel;

CREATE TABLE IF NOT EXISTS src_snotel.stations (
    triplet TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    state TEXT NOT NULL,
    county TEXT,
    huc TEXT,
    elevation_ft REAL,
    lat DOUBLE PRECISION NOT NULL,
    lon DOUBLE PRECISION NOT NULL,
    begin_date DATE,
    end_date DATE,
    seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    geom geometry(Point, 4326) GENERATED ALWAYS AS (ST_SetSRID(ST_MakePoint(lon, lat), 4326)) STORED
);

CREATE INDEX IF NOT EXISTS stations_geom ON src_snotel.stations USING gist (geom);

CREATE TABLE IF NOT EXISTS src_snotel.daily (
    triplet TEXT NOT NULL,
    element TEXT NOT NULL,
    day DATE NOT NULL,
    value REAL,
    unit TEXT,
    PRIMARY KEY (triplet, element, day)
);

CREATE TABLE IF NOT EXISTS src_snotel.years_read (
    triplet TEXT NOT NULL,
    year INTEGER NOT NULL,
    read_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (triplet, year)
);

CREATE TABLE IF NOT EXISTS src_snotel.recent_reads (
    day DATE PRIMARY KEY,
    read_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
