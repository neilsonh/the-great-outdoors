CREATE OR REPLACE FUNCTION without_filler(name TEXT, filler TEXT) RETURNS TEXT LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT NULLIF(btrim(regexp_replace(
        regexp_replace(match_name(regexp_replace(name, '\([^)]*\)', '', 'g')), '\m(' || filler || ')\M', ' ', 'g'), ' +', ' ', 'g')), '')
$$;

CREATE OR REPLACE FUNCTION name_likeness(a TEXT, b TEXT, filler TEXT) RETURNS REAL LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT GREATEST(name_likeness(a, b), COALESCE(similarity(without_filler(a, filler), without_filler(b, filler)), 0))
$$;
