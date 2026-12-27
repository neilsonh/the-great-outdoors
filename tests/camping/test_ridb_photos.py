import unittest

from great_outdoors.camping import ridb_photos

ROW = {
    "MediaID": "m1",
    "MediaType": "Image",
    "EntityID": "10",
    "EntityType": "Asset",
    "Title": "River ",
    "Description": "",
    "Height": "810",
    "Width": "1440",
    "URL": "https://cdn.test/a.webp",
    "Credits": " ",
    "IsPrimary": "true",
    "IsPreview": "false",
}


class RidbPhotoTests(unittest.TestCase):
    def test_a_campground_photo_keeps_its_caption_size_and_flags(self):
        self.assertEqual(
            ridb_photos.photo(ROW),
            ("m1", "10", "River", None, "https://cdn.test/a.webp", 1440, 810, None, True, False),
        )

    def test_campsite_photos_videos_and_unsafe_links_are_left_out(self):
        for change in ({"EntityType": "Campsite"}, {"MediaType": "Video"}, {"URL": "http://cdn.test/a.webp"}):
            self.assertIsNone(ridb_photos.photo(ROW | change))
