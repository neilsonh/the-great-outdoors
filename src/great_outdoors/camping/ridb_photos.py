import csv
import io
import zipfile

from great_outdoors.core import pg
from great_outdoors.core.config import DATA

EXPORT = DATA / "ridb" / "RIDBFullExport_V1_CSV.zip"
LISTING = "Media_API_v1.csv"
TABLE = """
CREATE SCHEMA IF NOT EXISTS src_ridb;
CREATE TABLE IF NOT EXISTS src_ridb.photos (
    media_id text PRIMARY KEY,
    facility_id text NOT NULL,
    title text,
    description text,
    url text NOT NULL,
    width integer,
    height integer,
    credits text,
    is_primary boolean NOT NULL,
    is_preview boolean NOT NULL
);
CREATE INDEX IF NOT EXISTS photos_facility ON src_ridb.photos (facility_id)
"""
FIELDS = "media_id, facility_id, title, description, url, width, height, credits, is_primary, is_preview"


def photo(row):
    if row["EntityType"] != "Asset" or row["MediaType"] != "Image" or not row["URL"].startswith("https://"):
        return None
    text = {k: (row[k] or "").strip() or None for k in ("Title", "Description", "Credits", "Width", "Height")}
    return (
        row["MediaID"],
        row["EntityID"],
        text["Title"],
        text["Description"],
        row["URL"],
        int(text["Width"]) if text["Width"] else None,
        int(text["Height"]) if text["Height"] else None,
        text["Credits"],
        row["IsPrimary"] == "true",
        row["IsPreview"] == "true",
    )


def load(conn, log=print, path=None):
    conn.execute(TABLE)
    run = pg.start_run(conn, "ridb_photos", "Recreation.gov photos")
    try:
        with zipfile.ZipFile(path or EXPORT) as zf, zf.open(LISTING) as raw:
            listing = csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", newline=""))
            photos = {p[0]: p for p in map(photo, listing) if p}
        conn.execute("DELETE FROM src_ridb.photos")
        with conn.cursor() as cur, cur.copy(f"COPY src_ridb.photos ({FIELDS}) FROM STDIN") as copy:
            for row in photos.values():
                copy.write_row(row)
        conn.commit()
    except BaseException as e:
        conn.rollback()
        pg.finish_run(conn, run, "failed", f"{type(e).__name__}: {e}"[:300], rows=0)
        raise
    pg.finish_run(conn, run, rows=len(photos))
    return len(photos)
