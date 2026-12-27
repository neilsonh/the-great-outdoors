CREATE TABLE towns (
    osm_id BIGINT PRIMARY KEY,
    name TEXT NOT NULL,
    state TEXT,
    size TEXT NOT NULL CHECK (size IN ('city', 'town', 'village', 'hamlet')),
    population INTEGER,
    geom geometry(Point, 4326) NOT NULL
);
