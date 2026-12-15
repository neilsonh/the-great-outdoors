import unittest

from great_outdoors.climbing import refine


class ClimbingLinkTests(unittest.TestCase):
    def test_a_mountain_project_link_gives_the_route_number(self):
        tags = {"climbing:url:mountainproject": "https://www.mountainproject.com/v/107054239"}
        self.assertEqual(refine.mountain_project_id(tags), "107054239")
        tags = {"climbing:url:mountainproject": "https://www.mountainproject.com/route/105717310/stolen-chimney"}
        self.assertEqual(refine.mountain_project_id(tags), "105717310")
        self.assertIsNone(refine.mountain_project_id({}))

    def test_the_route_number_becomes_the_openbeta_id(self):
        self.assertEqual(refine.openbeta_id("105717310"), "7fde8e9e-12f8-58b3-8215-1c6983dee392")
