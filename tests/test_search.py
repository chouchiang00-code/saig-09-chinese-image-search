"""Offline tests for filtering and text fallback, with generated metadata only."""
import os
from pathlib import Path
import tempfile
import unittest

# Keep test databases isolated even when the user has a real collection.
sandbox = tempfile.TemporaryDirectory()
os.environ["SAIG09_RUNTIME"] = sandbox.name
os.environ["SAIG09_INDEX"] = str(Path(sandbox.name) / "vectors.sqlite3")
os.environ["SAIG_DATA_ROOT"] = sandbox.name

from core import catalogue
from search import Search, parse


def row(key, cam, stamp, caption):
    return dict(id=key, md5=key, cam=cam, stamp=stamp, caption=caption,
                sim=False, source="测试", license="", url="", license_url="")


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.rows = {
            "1": row("1", "甲区", "2025-05-04T15:00", "草地上的黄色帐篷"),
            "2": row("2", "甲区", "2025-05-04T15:01", "河边的黄色帐篷"),
            "3": row("3", "乙区", "2025-05-04T15:01", "黄色帐篷"),
        }
        self.search = Search(self.rows, None)

    def test_empty_catalogue(self):
        rows, counts = catalogue()
        self.assertEqual((rows, counts["eligible"], counts["unpaired"]), ({}, 0, 0))
        self.assertEqual(Search({}, None).query({"q": "帐篷"})["items"], [])

    def test_filter_before_ranking(self):
        result = self.search.query({"q": "甲区下午三点后黄色帐篷"})
        self.assertEqual(result["pool"], 1)
        self.assertEqual([r["id"] for r in result["items"]], ["2"])
        self.assertEqual(result["model_ms"], 0)

    def test_inclusive_range(self):
        stamp = "2025-05-04T15:00"
        result = self.search.query({"q": "", "start": stamp, "end": stamp})
        self.assertEqual([r["id"] for r in result["items"]], ["1"])

    def test_conflicting_camera(self):
        with self.assertRaises(ValueError):
            self.search.query({"cam": "甲区", "q": "乙区的帐篷"})

    def test_invalid_time(self):
        with self.assertRaises(ValueError):
            parse({"q": "下午二十五点"}, [])

    def test_review_is_scoped_to_query(self):
        self.search.rev[("帐篷", "2")] = "相关"
        out = self.search.query({"q": "帐篷", "scope": "reviewed"})
        self.assertEqual([r["id"] for r in out["items"]], ["2"])
        self.assertEqual(self.search.query({"q": "黄色", "scope": "reviewed"})["count"], 0)

    def test_unknown_camera(self):
        with self.assertRaises(ValueError):
            self.search.query({"cam": "丙区"})


def tearDownModule():
    sandbox.cleanup()


if __name__ == "__main__":
    unittest.main()
