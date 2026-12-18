CREATE EXTENSION IF NOT EXISTS unaccent;

CREATE OR REPLACE FUNCTION match_name(name TEXT) RETURNS TEXT LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT NULLIF(btrim(regexp_replace(regexp_replace(
        regexp_replace(replace(lower(public.unaccent('public.unaccent', name)), '''', ''), '^(.*), (the|a|an)$', '\2 \1'),
        '^(the|a|an) ', ''), '[^a-z0-9]+', ' ', 'g')), '')
$$;
