CREATE TABLE IF NOT EXISTS hikes (
    trail_id TEXT PRIMARY KEY REFERENCES things(id),
    area_id TEXT NOT NULL REFERENCES things(id),
    trip TEXT CHECK (trip IN ('out_and_back', 'loop', 'one_way')),
    start_id TEXT REFERENCES things(id),
    end_id TEXT REFERENCES things(id),
    trip_m DOUBLE PRECISION,
    facts JSONB NOT NULL DEFAULT '{}',
    path geometry(LineString, 4326)
);

CREATE INDEX IF NOT EXISTS hikes_area ON hikes (area_id);
