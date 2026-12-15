import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from importlib.resources import files
from pathlib import Path

from great_outdoors.core.config import DATA

REPO = Path(__file__).resolve().parents[3]
SERVICE = "db"
KEEP_BACKUPS = 14
METERS_PER_MILE = 1609.344
RESTORE_CHECK_DB = "restore_check"
MIGRATION_NAME = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")


def settings(env_file=None):
    env_file = Path(env_file or REPO / ".env")
    values = {}
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            key, sep, value = line.strip().partition("=")
            if sep and key and not key.startswith("#"):
                values[key.strip()] = value.strip().strip("\"'")
    return values | {k: v for k, v in os.environ.items() if k.startswith(("POSTGRES_", "GREAT_OUTDOORS_", "BACKUP_"))}


def database_url(s=None, dbname=None):
    s = s or settings()
    if s.get("GREAT_OUTDOORS_DATABASE_URL") and not dbname:
        return s["GREAT_OUTDOORS_DATABASE_URL"]
    user, password = s.get("POSTGRES_USER", "outdoors"), s.get("POSTGRES_PASSWORD", "")
    port, name = s.get("POSTGRES_PORT", "5434"), dbname or s.get("POSTGRES_DB", "outdoors")
    return f"postgresql://{user}:{password}@127.0.0.1:{port}/{name}"


def connect(url=None):
    import psycopg

    return psycopg.connect(url or database_url())


def record_load(conn, source, result):
    conn.execute(
        "INSERT INTO loads (source, loaded_at, result) VALUES (%s, now(), %s)"
        " ON CONFLICT (source) DO UPDATE SET loaded_at = now(), result = excluded.result",
        (source, str(result)),
    )
    conn.commit()


def migrations(folder=None):
    folder = folder or files("great_outdoors") / "core" / "migrations"
    found = []
    for path in sorted(folder.iterdir(), key=lambda p: p.name):
        match = MIGRATION_NAME.match(path.name)
        if not match:
            continue
        found.append((int(match.group(1)), path.name, path.read_text()))
    versions = [v for v, _, _ in found]
    if len(set(versions)) != len(versions):
        raise ValueError(f"two migrations share a number: {sorted(versions)}")
    return found


def migrate(conn, folder=None):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations"
        " (version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
    )
    conn.commit()
    done = {r[0] for r in conn.execute("SELECT version FROM schema_migrations")}
    applied = []
    for version, name, sql in migrations(folder):
        if version in done:
            continue
        with conn.transaction():
            conn.execute(sql)
            conn.execute("INSERT INTO schema_migrations (version, name) VALUES (%s, %s)", (version, name))
        applied.append(name)
    conn.commit()
    return applied


def applied_migrations(conn):
    if not conn.execute("SELECT to_regclass('schema_migrations')").fetchone()[0]:
        return []
    return [r[0] for r in conn.execute("SELECT name FROM schema_migrations ORDER BY version")]


def start_run(conn, source, version=None):
    run_id = conn.execute(
        "INSERT INTO import_runs (source, version) VALUES (%s, %s) RETURNING id", (source, version)
    ).fetchone()[0]
    conn.commit()
    return run_id


def finish_run(conn, run_id, status="complete", note=None, rows=None):
    conn.execute(
        "UPDATE import_runs SET finished_at=now(), status=%s, note=%s,"
        " rows_written=COALESCE(%s, (SELECT COUNT(*) FROM places WHERE last_import_id=%s)) WHERE id=%s",
        (status, note, rows, run_id, run_id),
    )
    conn.commit()


def upsert_place(
    conn, run_id, source, source_id, kind, name, lat=None, lon=None, approximate=False, url=None, details=None
):
    return conn.execute(
        "INSERT INTO places (source, source_id, kind, name, location, approximate, url, details,"
        " first_import_id, last_import_id)"
        " VALUES (%(source)s, %(source_id)s, %(kind)s, %(name)s,"
        " CASE WHEN %(lat)s::float8 IS NULL OR %(lon)s::float8 IS NULL THEN NULL"
        " ELSE ST_SetSRID(ST_MakePoint(%(lon)s::float8, %(lat)s::float8), 4326)::geography END,"
        " %(approximate)s, %(url)s, %(details)s, %(run)s, %(run)s)"
        " ON CONFLICT (source, source_id) DO UPDATE SET kind=excluded.kind, name=excluded.name,"
        " location=excluded.location, approximate=excluded.approximate, url=excluded.url,"
        " details=excluded.details, last_import_id=excluded.last_import_id, last_seen=now()"
        " RETURNING id",
        {
            "source": source,
            "source_id": str(source_id),
            "kind": kind,
            "name": name,
            "lat": lat,
            "lon": lon,
            "approximate": approximate,
            "url": url,
            "details": json.dumps(details or {}),
            "run": run_id,
        },
    ).fetchone()[0]


def near(conn, lat, lon, miles, kinds=None):
    rows = conn.execute(
        "SELECT id, kind, name, approximate, url,"
        " ST_Distance(location, ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)::geography) / %(m)s AS miles"
        " FROM places"
        " WHERE ST_DWithin(location, ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)::geography, %(radius)s)"
        " AND (%(kinds)s::text[] IS NULL OR kind = ANY(%(kinds)s::text[]))"
        " ORDER BY miles",
        {"lat": lat, "lon": lon, "m": METERS_PER_MILE, "radius": miles * METERS_PER_MILE, "kinds": kinds},
    ).fetchall()
    return [dict(zip(("id", "kind", "name", "approximate", "url", "miles"), r)) for r in rows]


def docker():
    return shutil.which("docker") or "/usr/local/bin/docker"


def compose(*args, **kw):
    return subprocess.run([docker(), "compose", "--project-directory", str(REPO), *args], check=True, **kw)


def in_db(*args, **kw):
    return compose("exec", "-T", SERVICE, *args, **kw)


def backup_dir(s=None):
    s = s or settings()
    return Path(s.get("BACKUP_DIR") or DATA / "backups").expanduser()


def backups(folder):
    return sorted(Path(folder).glob("outdoors-*.dump"))


def prune(folder, keep=KEEP_BACKUPS):
    old = backups(folder)[:-keep] if keep else backups(folder)
    for path in old:
        path.unlink()
    return old


def backup(folder=None, keep=KEEP_BACKUPS):
    s = settings()
    folder = Path(folder or backup_dir(s))
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"outdoors-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.dump"
    partial = target.with_name(target.name + ".partial")
    try:
        with partial.open("wb") as out:
            in_db(
                "pg_dump", "-Fc", "-U", s.get("POSTGRES_USER", "outdoors"), s.get("POSTGRES_DB", "outdoors"), stdout=out
            )
        partial.rename(target)
    finally:
        partial.unlink(missing_ok=True)
    prune(folder, keep)
    return target


def table_counts(conn):
    tables = conn.execute(
        "SELECT schemaname, tablename FROM pg_tables"
        " WHERE (schemaname = 'public' AND tablename != 'spatial_ref_sys') OR schemaname LIKE 'src\\_%'"
        " ORDER BY 1, 2"
    ).fetchall()
    return {
        (t if s == "public" else f"{s}.{t}"): conn.execute(f'SELECT COUNT(*) FROM "{s}"."{t}"').fetchone()[0]
        for s, t in tables
    }


def restore_into(dump, dbname, s):
    user = s.get("POSTGRES_USER", "outdoors")
    with Path(dump).open("rb") as f:
        in_db("pg_restore", "-U", user, "-d", dbname, "--no-owner", "--exit-on-error", stdin=f)


def check_restore(dump=None):
    s = settings()
    dump = Path(dump) if dump else (backups(backup_dir(s)) or [None])[-1]
    if not dump:
        raise FileNotFoundError(f"no backups in {backup_dir(s)}")
    user = s.get("POSTGRES_USER", "outdoors")
    in_db("dropdb", "-U", user, "--if-exists", RESTORE_CHECK_DB)
    in_db("createdb", "-U", user, RESTORE_CHECK_DB)
    try:
        restore_into(dump, RESTORE_CHECK_DB, s)
        with connect(database_url(s, RESTORE_CHECK_DB)) as conn:
            return {"dump": str(dump), "migrations": applied_migrations(conn), "rows": table_counts(conn)}
    finally:
        in_db("dropdb", "-U", user, "--if-exists", RESTORE_CHECK_DB)


def restore(dump):
    s = settings()
    with connect(database_url(s)) as conn:
        if applied_migrations(conn):
            raise RuntimeError("the database already has data: restore only into a fresh, empty database")
    restore_into(dump, s.get("POSTGRES_DB", "outdoors"), s)
    with connect(database_url(s)) as conn:
        return {"migrations": applied_migrations(conn), "rows": table_counts(conn)}


def cli(args, log=print):
    if args.action == "migrate":
        with connect() as conn:
            log(f"applied: {migrate(conn) or 'nothing new'}")
    elif args.action == "status":
        with connect() as conn:
            log(f"migrations: {applied_migrations(conn)}")
            log(f"rows: {table_counts(conn)}")
        log(f"backups: {[p.name for p in backups(backup_dir())][-3:]}")
    elif args.action == "backup":
        log(f"backup written: {backup()}")
    elif args.action == "check-restore":
        log(f"restore check: {check_restore(args.file)}")
    elif args.action == "restore":
        if not args.file:
            raise SystemExit("restore needs a backup file")
        log(f"restored: {restore(args.file)}")
    return 0
