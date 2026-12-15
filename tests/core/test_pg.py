import os
import tempfile
import unittest
from pathlib import Path

from great_outdoors.core import pg
from great_outdoors.layers import land

TEST_DB = "outdoors_test"


def test_url():
    if os.environ.get("GREAT_OUTDOORS_TEST_DATABASE_URL"):
        return os.environ["GREAT_OUTDOORS_TEST_DATABASE_URL"]
    s = pg.settings()
    if not s.get("POSTGRES_PASSWORD"):
        return None
    try:
        import psycopg

        with psycopg.connect(pg.database_url(s), autocommit=True, connect_timeout=3) as admin:
            if not admin.execute("SELECT 1 FROM pg_database WHERE datname=%s", (TEST_DB,)).fetchone():
                admin.execute(f"CREATE DATABASE {TEST_DB}")
    except Exception:
        return None
    return pg.database_url(s, TEST_DB)


URL = test_url()


@unittest.skipUnless(URL or os.environ.get("GREAT_OUTDOORS_REQUIRE_PG"), "no PostGIS running: docker compose up -d")
class PostgisTests(unittest.TestCase):
    def setUp(self):
        self.conn = pg.connect(URL)
        for (schema,) in self.conn.execute("SELECT nspname FROM pg_namespace WHERE nspname LIKE 'src\\_%'").fetchall():
            self.conn.execute(f"DROP SCHEMA {schema} CASCADE")
        self.conn.execute("DROP SCHEMA public CASCADE")
        self.conn.execute("CREATE SCHEMA public")
        self.conn.commit()
        pg.migrate(self.conn)

    def tearDown(self):
        self.conn.close()

    def place(self, run, source_id, kind, name, lat, lon, **kw):
        return pg.upsert_place(self.conn, run, "test", source_id, kind, name, lat, lon, **kw)

    def test_every_migration_is_applied_once(self):
        self.assertEqual(pg.migrate(self.conn), [])
        self.assertEqual(pg.applied_migrations(self.conn), [name for _, name, _ in pg.migrations()])

    def test_near_finds_places_within_the_radius_closest_first(self):
        run = pg.start_run(self.conn, "test")
        self.place(run, "1", "campground", "Devils Garden", 38.7786, -109.5866)
        self.place(run, "2", "crag", "Wall Street", 38.5560, -109.5940)
        self.place(run, "3", "campground", "Watchman", 37.1985, -112.9867)
        found = pg.near(self.conn, 38.5733, -109.5498, 30)
        self.assertEqual([p["name"] for p in found], ["Wall Street", "Devils Garden"])
        self.assertAlmostEqual(found[0]["miles"], 2.67, places=1)

    def test_near_can_filter_by_kind(self):
        run = pg.start_run(self.conn, "test")
        self.place(run, "1", "campground", "Devils Garden", 38.7786, -109.5866)
        self.place(run, "2", "crag", "Wall Street", 38.5560, -109.5940)
        self.assertEqual([p["name"] for p in pg.near(self.conn, 38.5733, -109.5498, 30, ["crag"])], ["Wall Street"])

    def test_a_reimport_updates_the_row_and_keeps_where_it_first_came_from(self):
        first = pg.start_run(self.conn, "test")
        pid = self.place(first, "1", "crag", "Wall St", 38.55, -109.59, approximate=True)
        pg.finish_run(self.conn, first)
        second = pg.start_run(self.conn, "test")
        again = self.place(second, "1", "crag", "Wall Street", 38.556, -109.594)
        pg.finish_run(self.conn, second)
        row = self.conn.execute(
            "SELECT name, approximate, first_import_id, last_import_id FROM places WHERE id=%s", (pid,)
        ).fetchone()
        self.assertEqual(again, pid)
        self.assertEqual(row, ("Wall Street", False, first, second))
        runs = self.conn.execute("SELECT status, rows_written FROM import_runs ORDER BY id").fetchall()
        self.assertEqual(runs, [("complete", 1), ("complete", 1)])

    def test_a_place_without_coordinates_is_kept_but_never_near_anything(self):
        run = pg.start_run(self.conn, "test")
        self.place(run, "1", "crag", "Somewhere", None, None)
        self.assertEqual(pg.near(self.conn, 38.57, -109.55, 3000), [])
        self.assertEqual(pg.table_counts(self.conn)["places"], 1)
        self.conn.execute("CREATE SCHEMA src_example")
        self.conn.execute("CREATE TABLE src_example.rows (id int)")
        self.conn.execute("INSERT INTO src_example.rows VALUES (1), (2)")
        self.assertEqual(pg.table_counts(self.conn)["src_example.rows"], 2)

    def test_a_layer_load_is_logged_with_its_version_and_row_count(self):
        def fake(schema, table, path, layer):
            self.conn.execute(f"CREATE TABLE {schema}.{table} AS SELECT generate_series(1, 3) AS fid")
            self.conn.commit()

        source = {"version": "v1", "layers": [("roads", "x", "y"), ("trails", "x", "y")]}
        self.assertEqual(land.load_files(self.conn, "demo", source, fake), 6)
        run = self.conn.execute("SELECT source, version, status, rows_written FROM import_runs").fetchone()
        self.assertEqual(run, ("demo", "v1", "complete", 6))

    def test_a_failed_layer_load_is_logged_as_failed(self):
        def broken(*a):
            raise OSError("no such file")

        with self.assertRaises(OSError):
            land.load_files(self.conn, "demo", {"version": "v1", "layers": [("roads", "x", "y")]}, broken)
        self.assertEqual(self.conn.execute("SELECT status FROM import_runs").fetchone()[0], "failed")


class MigrationFileTests(unittest.TestCase):
    def test_migrations_are_numbered_without_gaps_from_one(self):
        self.assertEqual([v for v, _, _ in pg.migrations()], list(range(1, len(pg.migrations()) + 1)))

    def test_two_migrations_with_one_number_are_refused(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "0001_a.sql").write_text("SELECT 1")
            Path(d, "0001_b.sql").write_text("SELECT 1")
            with self.assertRaises(ValueError):
                pg.migrations(Path(d))


class BackupFileTests(unittest.TestCase):
    def test_only_the_newest_backups_are_kept(self):
        with tempfile.TemporaryDirectory() as d:
            for day in range(1, 6):
                Path(d, f"outdoors-202612{day:02d}T031700Z.dump").write_bytes(b"x")
            Path(d, "notes.txt").write_text("keep me")
            pg.prune(d, keep=2)
            self.assertEqual(
                sorted(p.name for p in Path(d).iterdir()),
                ["notes.txt", "outdoors-20261204T031700Z.dump", "outdoors-20261205T031700Z.dump"],
            )

    def test_settings_read_the_env_file(self):
        with tempfile.TemporaryDirectory() as d:
            env = Path(d, ".env")
            env.write_text('# local\nPOSTGRES_USER=alice\nPOSTGRES_PORT="6000"\n')
            s = pg.settings(env)
            self.assertEqual((s["POSTGRES_USER"], s["POSTGRES_PORT"]), ("alice", "6000"))
