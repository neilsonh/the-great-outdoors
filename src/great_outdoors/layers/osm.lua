local schema = 'src_osm'

local trails = osm2pgsql.define_way_table('trails', {
    { column = 'kind', type = 'text', not_null = true },
    { column = 'name', type = 'text' },
    { column = 'sac_scale', type = 'text' },
    { column = 'mtb_scale', type = 'text' },
    { column = 'mtb_scale_imba', type = 'text' },
    { column = 'bicycle', type = 'text' },
    { column = 'foot', type = 'text' },
    { column = 'surface', type = 'text' },
    { column = 'piste_type', type = 'text' },
    { column = 'piste_difficulty', type = 'text' },
    { column = 'tags', type = 'jsonb' },
    { column = 'geom', type = 'linestring', projection = 4326, not_null = true },
}, { schema = schema })

local routes = osm2pgsql.define_relation_table('routes', {
    { column = 'route', type = 'text', not_null = true },
    { column = 'name', type = 'text' },
    { column = 'network', type = 'text' },
    { column = 'mtb_scale', type = 'text' },
    { column = 'mtb_scale_imba', type = 'text' },
    { column = 'tags', type = 'jsonb' },
    { column = 'geom', type = 'multilinestring', projection = 4326 },
}, { schema = schema })

local places = osm2pgsql.define_table({
    name = 'places',
    schema = schema,
    ids = { type = 'any', id_column = 'osm_id', type_column = 'osm_type' },
    columns = {
        { column = 'kind', type = 'text', not_null = true },
        { column = 'name', type = 'text' },
        { column = 'tags', type = 'jsonb' },
        { column = 'geom', type = 'point', projection = 4326, not_null = true },
        { column = 'area', type = 'multipolygon', projection = 4326 },
    },
})

local PARK = { park = true, nature_reserve = true }
local PROTECTED = { protected_area = true, national_park = true }
local TOWN = { city = true, town = true, village = true, hamlet = true }
local FOOTWAY_IN_TOWN = { sidewalk = true, crossing = true, access_aisle = true, traffic_island = true }
local CLOSED = { no = true, private = true }

local function has_sport(t, sport)
    for value in string.gmatch(t.sport or '', '[^;]+') do
        if value:match('^%s*(.-)%s*$') == sport then return true end
    end
    return false
end

local function place_kind(t)
    if t.highway == 'trailhead' then return 'trailhead' end
    if t.natural == 'hot_spring' then return 'hot_spring' end
    if t.leisure == 'slipway' then return 'boat_launch' end
    if t.canoe == 'put_in' or t.whitewater == 'put_in' or t.whitewater == 'put_in;egress' then return 'paddle_access' end
    if t.landuse == 'winter_sports' then return 'ski_area' end
    if t.sport == 'climbing' or t.climbing == 'crag' or t.climbing == 'boulder' or t.climbing == 'area' then
        return 'climbing'
    end
    if t.tourism == 'camp_site' then return 'camp_site' end
    if t.cycling == 'pump_track' then return 'pump_track' end
    if t.highway == nil and t.route == nil then
        if t.leisure == 'bikepark' or has_sport(t, 'mtb') then return 'bike_park' end
        if has_sport(t, 'bmx') then return 'bmx_track' end
    end
    if t.boundary == 'administrative' and t.admin_level == '4' and (t['ISO3166-2'] or ''):sub(1, 3) == 'US-' then
        return 'state'
    end
    if t.name and (PARK[t.leisure] or PROTECTED[t.boundary]) then return 'park' end
    return nil
end

local function trail_kind(t)
    if t['piste:type'] then return 'piste' end
    local hw = t.highway
    if hw == 'path' or hw == 'bridleway' then return hw end
    if hw == 'footway' and not FOOTWAY_IN_TOWN[t.footway] then return 'footway' end
    if hw == 'cycleway' and (t['mtb:scale'] or t['mtb:scale:imba']) then return 'cycleway' end
    if hw == 'track' and (t['mtb:scale'] or t['mtb:scale:imba'] or t.sac_scale or t.name) then return 'track' end
    return nil
end

local function add_place(kind, tags, point, area)
    if point then
        places:insert({ kind = kind, name = tags.name, tags = tags, geom = point, area = area })
    end
end

function osm2pgsql.process_node(object)
    local kind = place_kind(object.tags)
    if kind then
        add_place(kind, object.tags, object:as_point())
    elseif TOWN[object.tags.place] and object.tags.name then
        add_place('town', object.tags, object:as_point())
    end
end

function osm2pgsql.process_way(object)
    local t = object.tags
    local kind = place_kind(t)
    if kind then
        if object.is_closed then
            local poly = object:as_polygon()
            add_place(kind, t, poly:centroid(), poly)
        else
            add_place(kind, t, object:as_linestring():centroid())
        end
    end
    local trail = trail_kind(t)
    if trail and not CLOSED[t.access] then
        trails:insert({
            kind = trail,
            name = t.name,
            sac_scale = t.sac_scale,
            mtb_scale = t['mtb:scale'],
            mtb_scale_imba = t['mtb:scale:imba'],
            bicycle = t.bicycle,
            foot = t.foot,
            surface = t.surface,
            piste_type = t['piste:type'],
            piste_difficulty = t['piste:difficulty'],
            tags = t,
            geom = object:as_linestring(),
        })
    end
end

local ROUTES = { mtb = true, hiking = true, foot = true, ski = true, piste = true, bicycle = true }

function osm2pgsql.process_relation(object)
    local t = object.tags
    if t.type == 'route' and ROUTES[t.route] then
        routes:insert({
            route = t.route,
            name = t.name,
            network = t.network,
            mtb_scale = t['mtb:scale'],
            mtb_scale_imba = t['mtb:scale:imba'],
            tags = t,
            geom = object:as_multilinestring(),
        })
        return
    end
    if t.type == 'multipolygon' or t.type == 'boundary' then
        local kind = place_kind(t)
        if kind then
            local area = object:as_multipolygon()
            add_place(kind, t, area:centroid(), area)
        end
    end
end
