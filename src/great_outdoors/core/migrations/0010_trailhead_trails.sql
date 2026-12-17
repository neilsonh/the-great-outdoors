CREATE TABLE IF NOT EXISTS trailhead_trails (
    trailhead_id TEXT NOT NULL REFERENCES things(id),
    trail_id TEXT NOT NULL REFERENCES things(id),
    PRIMARY KEY (trailhead_id, trail_id)
);

CREATE INDEX IF NOT EXISTS trailhead_trails_trail ON trailhead_trails (trail_id);
