import unittest

from great_outdoors import hotsprings

FILE = (
    "/* DATA DESCRIPTION:\nCitation:\tNOAA\n*/\n"
    "State (State code)\tLatitude\tLongitude\tName\tOrig val\tTemp\tTemp descr\tID\n"
    "AK\t55.983\t-131.661\tBAILEY HOT SPRING\t198\t92\tB\t76\n"
    "CA\t38.1\t-119.2\tHOT SPRINGS OF THE VALLEY\t\t\t\t\n"
    "NV\t\t\tNO PLACE\t100\t38\tW\t\n"
)


class HotSpringsTests(unittest.TestCase):
    def test_springs_are_read_with_temperatures_and_kind(self):
        rows = hotsprings.parse(FILE)
        self.assertEqual(rows[0], ("AK", "Bailey Hot Spring", 198, 92, "boiling", 55.983, -131.661))

    def test_a_spring_without_a_temperature_keeps_its_place(self):
        self.assertEqual(hotsprings.parse(FILE)[1][1:5], ("Hot Springs of the Valley", None, None, None))

    def test_a_spring_without_coordinates_is_skipped(self):
        self.assertEqual(len(hotsprings.parse(FILE)), 2)
