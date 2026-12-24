import os
import unittest

from great_outdoors.core import pg, popularity, things
from tests.core.test_pg import URL


@unittest.skipUnless(URL or os.environ.get("GREAT_OUTDOORS_REQUIRE_PG"), "no PostGIS running: docker compose up -d")
class PopularityTests(unittest.TestCase):
    def setUp(self):
        self.conn = pg.connect(URL)
        self.addCleanup(self.conn.close)
        for (schema,) in self.conn.execute("SELECT nspname FROM pg_namespace WHERE nspname LIKE 'src\\_%'").fetchall():
            self.conn.execute(f"DROP SCHEMA {schema} CASCADE")
        self.conn.execute("DROP SCHEMA public CASCADE")
        self.conn.execute("CREATE SCHEMA public")
        self.conn.commit()
        pg.migrate(self.conn)
        things.register_kind(self.conn, "crag", "CR", "Crag", ("climbing",))
        self.add("CR-big", None)
        self.add("CR-small", None)

    def add(self, thing_id, parent, lon=0):
        self.conn.execute(
            "INSERT INTO things (id, kind, parent_id, geom)"
            " VALUES (%s, 'crag', %s, ST_SetSRID(ST_MakePoint(%s, 40), 4326))",
            (thing_id, parent, lon),
        )

    def popular(self):
        return [r[0] for r in self.conn.execute("SELECT thing_id FROM popularity WHERE popular ORDER BY 1")]

    def rank(self, amounts):
        return popularity.rank(self.conn, "votes", amounts, [popularity.PARENT])

    def test_the_top_fifth_of_each_area_is_popular_whatever_the_size_of_the_numbers(self):
        amounts = []
        for i in range(10):
            self.add(f"CR-b{i}", "CR-big")
            amounts.append((f"CR-b{i}", 1000 - i))
        for i in range(3):
            self.add(f"CR-s{i}", "CR-small")
            amounts.append((f"CR-s{i}", 9 - i))
        self.assertEqual(self.rank(amounts), 3)
        self.assertEqual(self.popular(), ["CR-b0", "CR-b1", "CR-s0"])

    def test_an_area_with_too_few_is_compared_with_what_is_nearby(self):
        for i, lon in enumerate((0, 0.1, 0.2, 5)):
            self.add(f"CR-{i}", "CR-small" if i < 2 else None, lon)
        self.rank([("CR-0", 5), ("CR-1", 4), ("CR-2", 90), ("CR-3", 99)])
        self.assertEqual(self.popular(), ["CR-2"])

    def test_a_new_count_replaces_the_old_one(self):
        for i in range(3):
            self.add(f"CR-{i}", "CR-small")
        self.rank([("CR-0", 3), ("CR-1", 2), ("CR-2", 1)])
        self.rank([("CR-0", 3), ("CR-1", 9), ("CR-2", 1)])
        self.assertEqual(self.popular(), ["CR-1"])
