import math
import re

STATES = {
    "ALABAMA": "AL",
    "ALASKA": "AK",
    "ARIZONA": "AZ",
    "ARKANSAS": "AR",
    "CALIFORNIA": "CA",
    "COLORADO": "CO",
    "CONNECTICUT": "CT",
    "DELAWARE": "DE",
    "DISTRICT OF COLUMBIA": "DC",
    "FLORIDA": "FL",
    "GEORGIA": "GA",
    "HAWAII": "HI",
    "IDAHO": "ID",
    "ILLINOIS": "IL",
    "INDIANA": "IN",
    "IOWA": "IA",
    "KANSAS": "KS",
    "KENTUCKY": "KY",
    "LOUISIANA": "LA",
    "MAINE": "ME",
    "MARYLAND": "MD",
    "MASSACHUSETTS": "MA",
    "MICHIGAN": "MI",
    "MINNESOTA": "MN",
    "MISSISSIPPI": "MS",
    "MISSOURI": "MO",
    "MONTANA": "MT",
    "NEBRASKA": "NE",
    "NEVADA": "NV",
    "NEW HAMPSHIRE": "NH",
    "NEW JERSEY": "NJ",
    "NEW MEXICO": "NM",
    "NEW YORK": "NY",
    "NORTH CAROLINA": "NC",
    "NORTH DAKOTA": "ND",
    "OHIO": "OH",
    "OKLAHOMA": "OK",
    "OREGON": "OR",
    "PENNSYLVANIA": "PA",
    "RHODE ISLAND": "RI",
    "SOUTH CAROLINA": "SC",
    "SOUTH DAKOTA": "SD",
    "TENNESSEE": "TN",
    "TEXAS": "TX",
    "UTAH": "UT",
    "VERMONT": "VT",
    "VIRGINIA": "VA",
    "WASHINGTON": "WA",
    "WEST VIRGINIA": "WV",
    "WISCONSIN": "WI",
    "WYOMING": "WY",
    "PUERTO RICO": "PR",
    "GUAM": "GU",
    "VIRGIN ISLANDS": "VI",
    "AMERICAN SAMOA": "AS",
    "NORTHERN MARIANA ISLANDS": "MP",
}
CODES = set(STATES.values())
SMALL = {"a", "an", "and", "at", "by", "for", "in", "of", "on", "or", "the", "to"}
KEEP_UPPER = {
    "NF",
    "NP",
    "NRA",
    "BLM",
    "USFS",
    "NPS",
    "COE",
    "RV",
    "CG",
    "OHV",
    "ATV",
    "II",
    "III",
    "IV",
    "KOA",
    "SP",
    "TVA",
    "USA",
    "US",
    "NW",
    "NE",
    "SW",
    "SE",
    "ADA",
    "MC",
}


def state_code(value):
    v = (value or "").strip().upper()
    if v in CODES:
        return v
    return STATES.get(v)


def clean_name(name):
    name = re.sub(r"\s+", " ", (name or "").strip())
    letters = [c for c in name if c.isalpha()]
    if not letters or any(c.islower() for c in letters):
        return name
    words = []
    for i, word in enumerate(name.split(" ")):
        core = re.sub(r"[^A-Z]", "", word)
        if core in KEEP_UPPER or core in CODES and re.fullmatch(r"\(?[A-Z]{2}\)?", word):
            words.append(word)
        elif i and word.lower() in SMALL:
            words.append(word.lower())
        else:
            words.append(re.sub(r"[A-Za-z]+('[a-z]+)?", lambda m: m.group(0).capitalize(), word.lower()))
    return " ".join(words)


US_BOXES = ((17, -180, 72, -64), (51, 172, 54, 180), (13, 144, 21, 147), (-15, -172, -10, -168))


def in_us(lat, lon):
    return any(s <= lat <= n and w <= lon <= e for s, w, n, e in US_BOXES)


def km(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = (
        math.sin((lat2 - lat1) * p / 2) ** 2
        + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2
    )
    return 12742 * math.asin(math.sqrt(a))


def nearest_state(lat, lon, known, max_km=40):
    best = None
    for klat, klon, code in known:
        if abs(klat - lat) > 0.5 or abs(klon - lon) > 0.7:
            continue
        d = km(lat, lon, klat, klon)
        if d <= max_km and (best is None or d < best[0]):
            best = (d, code)
    return best[1] if best else None


OVERNIGHT = re.compile(
    r"camp|site|cabin|yurt|te+pee|tipi|cottage|lodge|house|home|villa|platform|adirondack|backpack|backcountry"
    r"|boat|geodome|overflow|equestrian|horse|group|marine trail|retreat",
    re.I,
)
NOT_OVERNIGHT = re.compile(
    r"day|marina|harbor|moor|slip|staging|conference|delete|monthly|seasonal|museum|event|party|entry|add-on"
    r"|pavilion|shelter|meeting",
    re.I,
)


def sleeps_overnight(kind):
    return bool(OVERNIGHT.search(kind or "")) and not NOT_OVERNIGHT.search(kind or "")
