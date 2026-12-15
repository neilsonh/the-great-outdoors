CREATE TABLE IF NOT EXISTS thing_layers (
    thing_id TEXT NOT NULL REFERENCES things(id),
    layer TEXT NOT NULL,
    value JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (thing_id, layer)
);

CREATE INDEX IF NOT EXISTS thing_layers_layer ON thing_layers (layer);
CREATE INDEX IF NOT EXISTS thing_layers_value ON thing_layers USING gin (value);
