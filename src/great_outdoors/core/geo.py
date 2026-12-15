import io
import xml.etree.ElementTree as ET
import zipfile

from great_outdoors.core import net
from great_outdoors.core.config import DATA
from great_outdoors.core.names import km

URL = "https://www2.census.gov/geo/tiger/GENZ2023/kml/cb_2023_us_state_20m.zip"
CENSUS_ZIP = DATA / "census" / "cb_2023_us_state_20m.zip"
NS = {"k": "http://www.opengis.net/kml/2.2"}


def load_kml(path, url=URL, request=net.request):
    if not path.exists():
        status, data = request(url)
        if status != 200:
            raise IOError(f"census: HTTP {status} on {url}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    with zipfile.ZipFile(path) as zf:
        name = next(n for n in zf.namelist() if n.endswith(".kml"))
        return zf.read(name)


def parse(kml_bytes):
    out = []
    for pm in ET.parse(io.BytesIO(kml_bytes)).getroot().iter("{%s}Placemark" % NS["k"]):
        code = next((d.text for d in pm.iter("{%s}SimpleData" % NS["k"]) if d.get("name") == "STUSPS"), None)
        rings = []
        for coords in pm.iterfind(".//k:outerBoundaryIs//k:coordinates", NS):
            ring = []
            for pair in coords.text.split():
                lon, lat = pair.split(",")[:2]
                ring.append((float(lat), float(lon)))
            rings.append(ring)
        if code and rings:
            pts = [p for r in rings for p in r]
            box = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
            out.append((code, rings, box))
    return out


def inside(lat, lon, ring):
    hit = False
    j = len(ring) - 1
    for i in range(len(ring)):
        (yi, xi), (yj, xj) = ring[i], ring[j]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            hit = not hit
        j = i
    return hit


def state_at(shapes, lat, lon, max_km=30):
    for code, rings, (a, b, c, d) in shapes:
        if a <= lat <= c and b <= lon <= d and any(inside(lat, lon, r) for r in rings):
            return code
    best = None
    for code, rings, (a, b, c, d) in shapes:
        if not (a - 0.5 <= lat <= c + 0.5 and b - 0.7 <= lon <= d + 0.7):
            continue
        for ring in rings:
            for plat, plon in ring:
                dist = km(lat, lon, plat, plon)
                if dist <= max_km and (best is None or dist < best[0]):
                    best = (dist, code)
    return best[1] if best else None
