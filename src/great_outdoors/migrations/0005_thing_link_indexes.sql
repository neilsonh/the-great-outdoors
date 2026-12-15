CREATE INDEX IF NOT EXISTS things_replaced_by ON things (replaced_by);
CREATE INDEX IF NOT EXISTS possible_matches_thing ON possible_matches (thing_id);
