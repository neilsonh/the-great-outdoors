ALTER TABLE things ADD COLUMN IF NOT EXISTS shape geometry(Geometry, 4326);

CREATE INDEX IF NOT EXISTS things_shape ON things USING gist (shape);
