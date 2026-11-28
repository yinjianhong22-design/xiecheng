import base64
import csv
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))

from discover_ctrip import (
    Candidate, FIELDS, build_query, build_search_url, extract_candidates,
    normalize_sight_url, read_cities, save_candidates,
)


class DiscoveryTests(unittest.TestCase):
    def test_query_contains_city_and_site_restriction(self):
        self.assertEqual(build_query("杭州"), "site:ctrip.com 杭州 植物园")
        query = parse_qs(urlsplit(build_search_url("武汉", 2)).query)
        self.assertEqual(query["q"], ["site:ctrip.com 武汉 植物园"])
        self.assertEqual(query["first"], ["11"])

    def test_city_file_ignores_comments_blanks_and_duplicates(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cities.txt"
            path.write_text("# 城市\n杭州\n\n武汉\n杭州\n", encoding="utf-8-sig")
            self.assertEqual(read_cities([], path), ["杭州", "武汉"])
        self.assertEqual(read_cities(["杭州", "武汉", "杭州"], None), ["杭州", "武汉"])

    def test_desktop_url_removes_tracking(self):
        self.assertEqual(normalize_sight_url(
            "https://you.ctrip.com/sight/xiamen21/8625.html?renderPlatform=#ctm_ref=test"),
            "https://you.ctrip.com/sight/xiamen21/8625.html")

    def test_mobile_sight_maps_to_candidate_desktop_url(self):
        self.assertEqual(normalize_sight_url("https://gs.ctrip.com/html5/you/sight/hangzhou14/25434.html"),
                         "https://you.ctrip.com/sight/hangzhou14/25434.html")

    def test_bing_redirect_is_decoded_without_following_it(self):
        target = "https://you.ctrip.com/sight/hangzhou14/25434.html"
        encoded = base64.urlsafe_b64encode(target.encode()).decode().rstrip("=")
        self.assertEqual(normalize_sight_url("https://www.bing.com/ck/a?u=a1" + encoded), target)

    def test_wrong_hosts_lists_products_and_photos_are_rejected(self):
        for url in (
            "https://ctrip.com.evil.example/sight/hangzhou14/25434.html",
            "https://you.ctrip.com@evil.example/sight/hangzhou14/25434.html",
            "https://user:password@you.ctrip.com/sight/hangzhou14/25434.html",
            "javascript:alert(1)",
            "https://you.ctrip.com/sight/xiamen136544.html",
            "https://you.ctrip.com/photos/sight/hangzhou14/r25434.html",
            "https://huodong.ctrip.com/ottd-activity/dest/t14768268.html",
            "https://www.bing.com/ck/a?u=a1not_valid",
        ):
            with self.subTest(url=url):
                self.assertIsNone(normalize_sight_url(url))

    def test_city_and_garden_must_appear_in_title_or_snippet(self):
        items = [
            {"title": "杭州杭州植物园游玩攻略", "href": "https://you.ctrip.com/sight/hangzhou14/25434.html", "snippet": ""},
            {"title": "武汉植物园游玩攻略", "href": "https://you.ctrip.com/sight/wuhan145/456.html", "snippet": ""},
            {"title": "杭州西湖游玩攻略", "href": "https://you.ctrip.com/sight/hangzhou14/789.html", "snippet": ""},
        ]
        result = extract_candidates("杭州", items, build_search_url("杭州", 1))
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].verification_status, "candidate_unverified")

    def test_main_garden_and_subspot_are_not_conflated(self):
        items = [
            {"title": "杭州杭州植物园-杜鹃园游玩攻略", "href": "https://gs.ctrip.com/html5/you/sight/hangzhou14/2045241.html", "snippet": ""},
            {"title": "杭州杭州植物园游玩攻略", "href": "https://gs.ctrip.com/html5/you/sight/hangzhou14/25434.html", "snippet": ""},
            {"title": "杭州杭州植物园游玩攻略", "href": "https://you.ctrip.com/sight/hangzhou14/25434.html", "snippet": ""},
        ]
        main = extract_candidates("杭州", items, build_search_url("杭州", 1))
        self.assertEqual(len(main), 1)
        self.assertEqual(main[0].scope, "garden_candidate")
        self.assertEqual(main[0].source_url, items[1]["href"])
        all_rows = extract_candidates("杭州", items, build_search_url("杭州", 1), include_subspots=True)
        self.assertEqual(len(all_rows), 2)
        self.assertEqual(all_rows[0].scope, "subspot_candidate")

    def test_rerun_merges_output_without_duplicate_city_url_pairs(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "links.csv"
            candidate = Candidate("杭州", "杭州植物园游玩攻略", "https://you.ctrip.com/sight/hangzhou14/25434.html",
                                  "https://gs.ctrip.com/html5/you/sight/hangzhou14/25434.html",
                                  build_search_url("杭州", 1), build_query("杭州"), "garden_candidate")
            self.assertEqual(save_candidates(path, [candidate]), 1)
            self.assertEqual(save_candidates(path, [candidate]), 1)
            self.assertTrue(path.read_bytes().startswith(b"\xef\xbb\xbf"))
            with path.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream)
                self.assertEqual(reader.fieldnames, FIELDS)
                self.assertEqual(len(list(reader)), 1)


if __name__ == "__main__":
    unittest.main()
