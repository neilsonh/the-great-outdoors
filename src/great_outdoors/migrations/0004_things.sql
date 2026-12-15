CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE FUNCTION match_name(name TEXT) RETURNS TEXT LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT NULLIF(btrim(regexp_replace(regexp_replace(
        regexp_replace(replace(lower(name), '''', ''), '^(.*), (the|a|an)$', '\2 \1'),
        '^(the|a|an) ', ''), '[^a-z0-9]+', ' ', 'g')), '')
$$;

CREATE FUNCTION name_likeness(a TEXT, b TEXT) RETURNS REAL LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT COALESCE(GREATEST(
        similarity(match_name(a), match_name(b)),
        similarity(replace(match_name(a), ' ', ''), replace(match_name(b), ' ', ''))), 0)
$$;

CREATE TABLE kinds (
    kind TEXT PRIMARY KEY,
    prefix TEXT NOT NULL UNIQUE CHECK (prefix ~ '^[A-Z]{2}$'),
    label TEXT NOT NULL,
    activities TEXT[] NOT NULL DEFAULT '{}',
    last_number BIGINT NOT NULL DEFAULT 0
);

CREATE TABLE builds (
    id BIGSERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    counts JSONB NOT NULL DEFAULT '{}'
);

CREATE TABLE things (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL REFERENCES kinds(kind),
    name TEXT,
    parent_id TEXT REFERENCES things(id),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'closed', 'gone', 'replaced')),
    replaced_by TEXT REFERENCES things(id),
    geom geometry(Geometry, 4326),
    center geography(Point, 4326) GENERATED ALWAYS AS (ST_Centroid(geom)::geography) STORED,
    cell TEXT GENERATED ALWAYS AS (ST_GeoHash(ST_Centroid(geom), 5)) STORED,
    facts JSONB NOT NULL DEFAULT '{}',
    first_seen TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_build_id BIGINT REFERENCES builds(id)
);

CREATE INDEX things_kind ON things (kind, status);
CREATE INDEX things_parent ON things (parent_id);
CREATE INDEX things_center ON things USING gist (center);
CREATE INDEX things_geom ON things USING gist (geom);
CREATE INDEX things_cell ON things (cell);
CREATE INDEX things_name ON things USING gin (match_name(name) gin_trgm_ops);
CREATE INDEX things_facts ON things USING gin (facts);

CREATE TABLE thing_sources (
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    thing_id TEXT NOT NULL REFERENCES things(id),
    matched_by TEXT NOT NULL,
    confidence REAL NOT NULL DEFAULT 1,
    matched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (source, source_id)
);

CREATE INDEX thing_sources_thing ON thing_sources (thing_id);

CREATE TABLE thing_fields (
    thing_id TEXT NOT NULL REFERENCES things(id),
    field TEXT NOT NULL,
    source TEXT NOT NULL,
    version TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (thing_id, field)
);

CREATE TABLE thing_names (
    thing_id TEXT NOT NULL REFERENCES things(id),
    name TEXT NOT NULL,
    source TEXT NOT NULL,
    PRIMARY KEY (thing_id, name, source)
);

CREATE INDEX thing_names_name ON thing_names USING gin (match_name(name) gin_trgm_ops);

CREATE TABLE possible_matches (
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    thing_id TEXT NOT NULL REFERENCES things(id),
    meters REAL,
    name_likeness REAL,
    found_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (source, source_id, thing_id)
);

CREATE TABLE thing_changes (
    id BIGSERIAL PRIMARY KEY,
    build_id BIGINT NOT NULL REFERENCES builds(id),
    thing_id TEXT NOT NULL REFERENCES things(id),
    change TEXT NOT NULL CHECK (change IN ('added', 'gone', 'returned', 'renamed')),
    detail TEXT
);

CREATE INDEX thing_changes_thing ON thing_changes (thing_id);
