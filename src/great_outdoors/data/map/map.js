const DATA = window.GREAT_OUTDOORS;
const BUCKETS = [
  { key: "b5", label: "90%+", test: b => b >= 0.9 },
  { key: "b4", label: "75–90", test: b => b >= 0.75 && b < 0.9 },
  { key: "b3", label: "50–75", test: b => b >= 0.5 && b < 0.75 },
  { key: "b2", label: "25–50", test: b => b >= 0.25 && b < 0.5 },
  { key: "b1", label: "<25%", test: b => b < 0.25 },
  { key: "b0", label: "No data", test: b => b == null },
];
const OWNERS = [["all", "All"], ["federal", "Federal"], ["state", "State parks"]];
const HOME = { center: [39.5, -98.5], zoom: 4 };
const filters = { owner: "all", type: "all", state: "", q: "", off: new Set() };
const css = getComputedStyle(document.documentElement);
let map, clusters, markers, byId, halo, selected = null;

if (typeof L === "undefined" || !DATA) offline();
else start();

function start() {
  byId = new Map(DATA.places.map(p => [p.id, p]));
  const saved = readHash();
  map = L.map("map", { preferCanvas: true }).setView(saved.center, saved.zoom);
  basemap();
  clusters = L.markerClusterGroup({
    chunkedLoading: true, showCoverageOnHover: false, maxClusterRadius: 48, iconCreateFunction: clusterIcon,
  });
  map.addLayer(clusters);
  markers = DATA.places.map(marker);
  controls();
  map.on("moveend", () => { if (!selected) list(); writeHash(); });
  document.addEventListener("keydown", e => { if (e.key === "Escape" && selected) deselect(); });
  window.addEventListener("hashchange", () => location.reload());
  document.getElementById("sub").textContent = summary();
  refresh();
  if (byId.has(saved.place)) select(byId.get(saved.place));
}

function offline() {
  document.getElementById("map").innerHTML =
    `<div class="offline">${DATA ? "The map needs an internet connection to load its tiles and map library." : "No data found. Run great-outdoors map to build it."}</div>`;
}

function readHash() {
  const h = new URLSearchParams(location.hash.slice(1));
  const [zoom, lat, lon] = (h.get("map") || "").split("/").map(Number);
  filters.owner = OWNERS.some(([v]) => v === h.get("owner")) ? h.get("owner") : "all";
  filters.type = DATA.types[h.get("type")] ? h.get("type") : "all";
  filters.state = DATA.states[h.get("state")] ? h.get("state") : "";
  filters.q = (h.get("q") || "").trim();
  filters.off = new Set((h.get("off") || "").split(",").filter(k => BUCKETS.some(b => b.key === k)));
  const valid = [zoom, lat, lon].every(Number.isFinite) && h.has("map");
  return { center: valid ? [lat, lon] : HOME.center, zoom: valid ? zoom : HOME.zoom, place: Number(h.get("place")) };
}

function basemap() {
  L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}", {
    maxZoom: 18, attribution: "Tiles &copy; Esri, HERE, Garmin, USGS, NPS",
  }).addTo(map);
  map.attributionControl.addAttribution("Booking: Recreation.gov, state park sites");
}

function clusterIcon(cluster) {
  const scores = cluster.getAllChildMarkers().map(m => m.place.booked).filter(b => b != null);
  const mean = scores.length ? scores.reduce((a, b) => a + b, 0) / scores.length : null;
  const n = cluster.getChildCount();
  const size = n < 20 ? 30 : n < 200 ? 38 : 46;
  return L.divIcon({
    html: `<div class="cluster" style="width:${size}px;height:${size}px;background:${colour(bucketOf(mean))}">${n}</div>`,
    className: "", iconSize: [size, size],
  });
}

function marker(p) {
  const m = L.circleMarker([p.lat, p.lon], {
    radius: 7, weight: 2, color: "#fff", fillOpacity: 0.95, fillColor: colour(bucketOf(p.booked)),
  });
  m.place = p;
  m.bindTooltip(esc(p.name), { direction: "top", offset: [0, -6] });
  m.on("click", () => select(p));
  return m;
}

function controls() {
  segmented("owner", "owner", OWNERS);
  segmented("type", "type", [["all", "All"], ...typesPresent()]);
  legend();
  states();
  search();
  locate();
}

function typesPresent() {
  const present = new Set(DATA.places.map(p => p.type));
  return Object.entries(DATA.types).filter(([key]) => present.has(key)).map(([key, t]) => [key, t.many]);
}

function segmented(id, key, options) {
  const el = document.getElementById(id);
  el.innerHTML = options.map(([v, label]) => `<button type="button" data-v="${v}">${esc(label)}</button>`).join("");
  const mark = () => el.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b.dataset.v === filters[key]));
  mark();
  el.addEventListener("click", e => {
    const b = e.target.closest("button");
    if (!b) return;
    filters[key] = b.dataset.v;
    mark();
    changed();
  });
}

function legend() {
  const el = document.getElementById("legend");
  el.innerHTML = BUCKETS.map(b =>
    `<button type="button" data-k="${b.key}" aria-pressed="${!filters.off.has(b.key)}"><i style="background:${colour(b.key)}"></i>${b.label}</button>`
  ).join("");
  el.addEventListener("click", e => {
    const b = e.target.closest("button");
    if (!b) return;
    const k = b.dataset.k;
    filters.off.has(k) ? filters.off.delete(k) : filters.off.add(k);
    b.setAttribute("aria-pressed", !filters.off.has(k));
    changed();
  });
}

function states() {
  const sel = document.getElementById("state");
  const codes = [...new Set(DATA.places.map(p => p.state).filter(Boolean))].sort((a, b) => stateName(a).localeCompare(stateName(b)));
  sel.innerHTML += codes.map(c => `<option value="${c}">${esc(stateName(c))}</option>`).join("");
  sel.value = filters.state;
  sel.addEventListener("change", () => {
    filters.state = sel.value;
    changed();
    const places = shown().map(m => m.place);
    if (places.length) map.fitBounds(L.latLngBounds(places.map(p => [p.lat, p.lon])).pad(0.05), { maxZoom: 9 });
  });
}

function search() {
  const input = document.getElementById("q");
  input.value = filters.q;
  let timer;
  input.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(() => { filters.q = input.value.trim(); changed(); }, 150);
  });
}

function locate() {
  const control = L.control({ position: "topleft" });
  control.onAdd = () => {
    const box = L.DomUtil.create("div", "leaflet-bar");
    box.innerHTML = `<button type="button" class="locate" title="Show places near me">Near me</button>`;
    const button = box.firstChild;
    L.DomEvent.disableClickPropagation(box);
    button.addEventListener("click", () => { button.textContent = "Finding you…"; map.locate({ setView: true, maxZoom: 10 }); });
    map.on("locationfound", () => { button.textContent = "Near me"; });
    map.on("locationerror", () => { button.textContent = "Location unavailable"; });
    return box;
  };
  control.addTo(map);
}

function changed() {
  if (selected) deselect();
  refresh();
}

function refresh() {
  const visible = shown();
  clusters.clearLayers();
  clusters.addLayers(visible);
  const places = visible.map(m => m.place);
  document.getElementById("s-shown").textContent = places.length.toLocaleString();
  document.getElementById("s-states").textContent = new Set(places.map(p => p.state).filter(Boolean)).size;
  document.getElementById("s-hard").textContent = places.filter(p => p.booked >= 0.9).length.toLocaleString();
  if (!selected) list();
  writeHash();
}

function shown() {
  return markers.filter(m => matches(m.place));
}

function matches(p) {
  if (filters.type !== "all" && p.type !== filters.type) return false;
  if (filters.owner === "federal" && !p.federal) return false;
  if (filters.owner === "state" && p.federal) return false;
  if (filters.state && p.state !== filters.state) return false;
  if (filters.off.has(bucketOf(p.booked))) return false;
  if (filters.q && !`${p.name} ${p.park || ""} ${p.site}`.toLowerCase().includes(filters.q.toLowerCase())) return false;
  return true;
}

function list() {
  const bounds = map.getBounds();
  const inView = shown().map(m => m.place).filter(p => bounds.contains([p.lat, p.lon]));
  const ranked = inView.filter(p => p.booked != null).sort((a, b) => b.booked - a.booked).slice(0, 40);
  const panel = document.getElementById("panel");
  panel.innerHTML = `<h2>Hardest to get in this view · ${inView.length.toLocaleString()} places</h2>` + (ranked.length
    ? ranked.map(row).join("")
    : `<div class="empty">Nothing with booking data here. Zoom out or loosen the filters.</div>`);
  panel.querySelectorAll(".row").forEach(el => el.addEventListener("click", () => {
    const p = byId.get(Number(el.dataset.id));
    map.flyTo([p.lat, p.lon], Math.max(map.getZoom(), 11), { duration: 0.8 });
    select(p);
  }));
}

function row(p) {
  return `
    <button type="button" class="row" data-id="${p.id}">
      <span><span class="n">${esc(p.name)}</span><span class="m">${esc([p.park, stateName(p.state), p.site].filter(Boolean).join(" · "))}</span></span>
      <span class="pill" style="background:${colour(bucketOf(p.booked))}">${pct(p.booked)}</span>
    </button>`;
}

function select(p) {
  selected = p;
  ring(p);
  document.getElementById("panel").innerHTML = detail(p);
  document.getElementById("back").addEventListener("click", deselect);
  document.getElementById("back").focus({ preventScroll: true });
  writeHash();
}

function deselect() {
  selected = null;
  ring(null);
  list();
  writeHash();
}

function ring(p) {
  if (halo) map.removeLayer(halo);
  halo = p ? L.circleMarker([p.lat, p.lon], { radius: 14, weight: 3, color: "#1d2a24", fill: false, interactive: false }).addTo(map) : null;
}

function detail(p) {
  const key = bucketOf(p.booked);
  const reserve = safeUrl(p.url);
  const photos = "https://www.google.com/search?tbm=isch&q=" + encodeURIComponent(`${p.name} ${p.park || ""} ${stateName(p.state) || ""}`);
  const directions = `https://www.google.com/maps/dir/?api=1&destination=${p.lat},${p.lon}`;
  return `
    <div class="detail">
      <button type="button" class="back" id="back">← Back to the list</button>
      <h3>${esc(p.name)}</h3>
      ${p.park ? `<div class="park">${esc(p.park)}</div>` : ""}
      <div class="tags">
        <span class="tag">${esc(stateName(p.state) || "Unknown state")}</span>
        <span class="tag">${p.federal ? "Federal" : "State park"}</span>
        <span class="tag">${esc(p.site)}</span>
        <span class="tag">${esc(DATA.types[p.type]?.one || p.type)}</span>
      </div>
      <div class="gauge">
        <div class="big" style="color:${colour(key)}">${pct(p.booked)}</div>
        <div class="bar"><i style="width:${(p.booked || 0) * 100}%;background:${colour(key)}"></i></div>
        <div class="cap">${caption(p)}</div>
      </div>
      <div class="facts">
        <div><b>${pct(p.weekend)}</b><span>weekends booked</span></div>
        <div><b>${pct(p.cabins)}</b><span>cabins booked</span></div>
        <div><b>${p.sites ?? "—"}</b><span>sites</span></div>
        <div><b>${p.lat.toFixed(3)}, ${p.lon.toFixed(3)}</b><span>${p.approx ? "park's location, approximate" : "location"}</span></div>
      </div>
      <div class="actions">
        ${reserve ? `<a class="btn primary" href="${esc(reserve)}" target="_blank" rel="noopener">Reserve on ${esc(p.site)} ↗</a>` : ""}
        <a class="btn" href="${photos}" target="_blank" rel="noopener">Photos ↗</a>
        <a class="btn" href="${directions}" target="_blank" rel="noopener">Directions ↗</a>
      </div>
    </div>`;
}

function caption(p) {
  if (p.booked == null) return "Not enough open nights read yet to say how hard it is to get.";
  const days = p.readings === 1 ? "1 day" : `${p.readings} days`;
  return `of nights booked over the next 60 days${p.weekend != null ? ", Friday and Saturday nights" : ""}, averaged over ${days} of readings.`;
}

function writeHash() {
  const c = map.getCenter();
  const h = new URLSearchParams();
  if (filters.owner !== "all") h.set("owner", filters.owner);
  if (filters.type !== "all") h.set("type", filters.type);
  if (filters.state) h.set("state", filters.state);
  if (filters.q) h.set("q", filters.q);
  if (filters.off.size) h.set("off", [...filters.off].join(","));
  if (selected) h.set("place", selected.id);
  const view = `map=${map.getZoom()}/${c.lat.toFixed(4)}/${c.lng.toFixed(4)}`;
  history.replaceState(null, "", "#" + [view, h.toString()].filter(Boolean).join("&"));
}

function summary() {
  const missing = DATA.unmapped ? ` · ${DATA.unmapped.toLocaleString()} without a location yet` : "";
  return `${DATA.places.length.toLocaleString()} places · booking read ${DATA.day || "not yet"}${missing}`;
}

function stateName(code) {
  return DATA.states[code] || code;
}

function colour(key) {
  return css.getPropertyValue("--" + key).trim();
}

function bucketOf(b) {
  return BUCKETS.find(x => x.test(b)).key;
}

function pct(b) {
  return b == null ? "—" : Math.round(b * 100) + "%";
}

function safeUrl(u) {
  try {
    const url = new URL(u);
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : null;
  } catch {
    return null;
  }
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}
