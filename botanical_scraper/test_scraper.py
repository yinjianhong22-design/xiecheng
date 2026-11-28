import contextlib
import csv
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import CSV_FIELDS, SPOT_NAME
from models import Comment, normalize_date, read_csv, write_csv
from platforms.ctrip import CtripScraper
from main import load_targets, main, run_platform


class ModelTests(unittest.TestCase):
    def test_five_fields_roundtrip_preserves_long_multiline_content(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reviews.csv"
            comment = Comment("带父母出游，\n" + "全文" * 2000, "2026-11-25", "ctrip", SPOT_NAME,
                              "https://you.ctrip.com/sight/test/123.html")
            write_csv([comment], path)
            self.assertEqual(read_csv(path), [comment])
            with path.open(encoding="utf-8-sig", newline="") as stream:
                self.assertEqual(next(csv.reader(stream)), CSV_FIELDS)
            self.assertEqual(len(CSV_FIELDS), 5)

    def test_legacy_file_can_be_read_without_inventing_date_or_url(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.csv"
            path.write_text("platform,spot_name,content\nctrip,厦门园林植物园,正文\n", encoding="utf-8-sig")
            comments = read_csv(path)
            self.assertEqual(comments[0].publish_date, "")
            self.assertEqual(comments[0].url, "")
            self.assertEqual(comments[0].content, "正文")

    def test_existing_five_column_csv_does_not_conflict_with_old_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw_comments.csv"
            comment = Comment("正文", "", "ctrip", SPOT_NAME, "https://you.ctrip.com/")
            write_csv([comment], path)
            backup = path.with_suffix(".csv.legacy.bak")
            backup.write_bytes(b"old backup")
            write_csv([comment], path)
            self.assertEqual(read_csv(path), [comment])
            self.assertEqual(backup.read_bytes(), b"old backup")

    def test_malformed_csv_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.csv"
            path.write_text("content\n正文\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                read_csv(path)

    def test_explicit_dates_are_normalized(self):
        for text in ("2026年11月5日 发布点评", "2026/11/05", "2026-11-05T12:30:00+08:00"):
            with self.subTest(text=text):
                self.assertEqual(normalize_date(text), "2026-11-05")

    def test_missing_relative_or_invalid_dates_are_not_guessed(self):
        for text in (None, "", "昨天", "11月5日", "2026", "2026-02-30"):
            with self.subTest(text=text):
                self.assertEqual(normalize_date(text), "")


class CtripTests(unittest.TestCase):
    def test_resource_id_is_last_url_component_not_city_id(self):
        self.assertEqual(CtripScraper.resource_id("https://you.ctrip.com/sight/xiamen21/12345.html"), 12345)
        with self.assertRaises(ValueError):
            CtripScraper.resource_id("https://you.ctrip.com/sight/xiamen136544.html")

    def test_api_mapping_keeps_full_content_and_does_not_fabricate_permalink(self):
        scraper = CtripScraper(url="https://you.ctrip.com/sight/xiamen21/12345.html",
                               city="厦门", spot_id="12345", spot_name="厦门园林植物园")
        payload = {"code": 200, "result": {"items": [
            {"content": "全文" * 1000, "publishTypeTag": "2026年11月5日 发布点评", "commentId": 999},
            {"content": "另一条正文"},
        ]}}
        comments = scraper.parse_response(payload, scraper.url)
        self.assertEqual(comments[0].content, "全文" * 1000)
        self.assertEqual(comments[0].publish_date, "2026-11-05")
        self.assertEqual(comments[0].url, scraper.url)
        self.assertEqual(comments[1].publish_date, "")

    def test_api_error_is_not_reported_as_empty_success(self):
        scraper = CtripScraper()
        with self.assertRaises(ValueError):
            scraper.parse_response({"status": "failed", "code": "11010"}, "https://you.ctrip.com/")
        with self.assertRaises(ValueError):
            scraper.parse_response({"code": 200}, "https://you.ctrip.com/")

    def test_explicit_empty_items_is_empty(self):
        self.assertEqual(CtripScraper().parse_response({"code": 200, "result": {"items": None}},
                                                     "https://you.ctrip.com/"), [])

    def test_missing_url_does_not_launch_browser(self):
        scraper = CtripScraper()
        self.assertEqual(scraper.scrape(5), [])
        self.assertEqual(scraper.status, "missing_url")


class BrowserExtractionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        from platforms.base import browser_options
        cls.playwright = sync_playwright().start()
        try:
            cls.browser = cls.playwright.chromium.launch(headless=True, **browser_options("auto"))
        except Exception:
            cls.playwright.stop()
            raise

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def setUp(self):
        self.page = self.browser.new_page()
        self.scraper = CtripScraper(url="https://you.ctrip.com/sight/xiamen21/12345.html",
                                    city="厦门", spot_id="12345", spot_name="厦门园林植物园")

    def tearDown(self):
        self.page.close()

    def load(self, html):
        self.page.route("https://you.ctrip.com/**", lambda route: route.fulfill(body=html, content_type="text/html; charset=utf-8"))
        self.page.goto(self.scraper.url)

    def test_date_and_link_belong_to_same_card(self):
        self.load('''<h1>厦门园林植物园</h1>
        <article class="commentItem"><a href="/members/person">用户主页</a>
          <div class="commentDetail">第一条全文</div><time>2026年11月5日</time>
          <a href="/review/111.html">查看点评</a></article>
        <article class="commentItem"><div class="commentDetail">第二条全文</div></article>''')
        comments = self.scraper._extract_comments(self.page)
        self.assertEqual(comments[0].publish_date, "2026-11-05")
        self.assertEqual(comments[0].url, "https://you.ctrip.com/review/111.html")
        self.assertEqual(comments[1].publish_date, "")
        self.assertEqual(comments[1].url, self.scraper.url)

    def test_user_and_external_links_are_not_review_links(self):
        self.load('''<article class="commentItem"><a href="https://other.example/review/1">广告</a>
        <a href="/members/1">用户主页</a><div class="commentDetail">正文</div></article>''')
        self.assertEqual(self.scraper._extract_comments(self.page)[0].url, self.scraper.url)

    def test_expand_before_reading_full_content(self):
        self.load('''<article class="commentItem"><div class="commentDetail">短预览</div>
        <button onclick="this.previousElementSibling.textContent='展开后的完整正文';this.remove()">展开全文</button>
        </article>''')
        self.assertEqual(self.scraper._extract_comments(self.page)[0].content, "展开后的完整正文")

    def test_unexpandable_truncated_text_is_not_saved_as_full(self):
        self.load('''<article class="commentItem"><div class="commentDetail">正文预览…</div>
        <button disabled>展开全文</button></article>''')
        self.assertEqual(self.scraper._extract_comments(self.page), [])

    def test_dates_in_user_body_are_not_publish_dates(self):
        self.load('''<article class="commentItem"><div class="commentDetail">2018-01-01 来过这里</div></article>''')
        self.assertEqual(self.scraper._extract_comments(self.page)[0].publish_date, "")

    def test_dynamic_target_name_must_match_city_and_resource_id(self):
        scraper = CtripScraper(url="https://you.ctrip.com/sight/hangzhou14/25434.html",
                               city="杭州", spot_id="25434")
        self.page.set_content('<title>杭州植物园攻略</title><h1>杭州植物园</h1>')
        with patch.object(scraper, "resource_id", return_value=25434):
            self.assertTrue(scraper._spot_confirmed(self.page))
        self.assertEqual(scraper.spot_name, "杭州植物园")
        self.page.set_content('<title>武汉植物园攻略</title><h1>武汉植物园</h1>')
        with patch.object(scraper, "resource_id", return_value=25434):
            self.assertFalse(scraper._spot_confirmed(self.page))

    def test_recommendation_heading_does_not_confirm_wrong_spot(self):
        scraper = CtripScraper(city="杭州")
        self.page.set_content('<title>杭州酒店</title><h1>酒店</h1><h2>推荐杭州植物园</h2>')
        from platforms.base import BaseScraper
        self.assertFalse(BaseScraper._spot_confirmed(scraper, self.page))

    def test_response_before_title_confirmation_gets_verified_name(self):
        scraper = CtripScraper(city="杭州")
        scraper.response_comments = [{"code": 200, "result": {"items": [{"content": "真实评论"}]}}]
        scraper.spot_name = "杭州植物园"
        self.page.set_content('<h1>杭州植物园</h1>')
        comments = scraper._extract_comments(self.page)
        self.assertEqual(comments[0].spot_name, "杭州植物园")

    def test_robots_disallow_stops_before_browser_launch(self):
        with patch("platforms.base.robotparser.RobotFileParser") as factory, \
                patch("platforms.base.urlopen"):
            factory.return_value.can_fetch.return_value = False
            self.assertEqual(self.scraper.scrape(5), [])
            self.assertEqual(self.scraper.status, "robots_denied")


class TargetLoadingTests(unittest.TestCase):
    def test_discovery_csv_only_loads_unverified_main_gardens(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "links.csv"
            path.write_text("city,title,url,source_url,search_url,query,scope,verification_status\n"
                            "杭州,杭州植物园,https://you.ctrip.com/sight/hangzhou14/25434.html,x,s,q,garden_candidate,candidate_unverified\n"
                            "武汉,武汉植物园,https://you.ctrip.com/sight/wuhan145/50963.html,x,s,q,garden_candidate,candidate_unverified\n"
                            "杭州,杜鹃园,https://you.ctrip.com/sight/hangzhou14/2045241.html,x,s,q,subspot_candidate,candidate_unverified\n",
                            encoding="utf-8-sig")
            targets = load_targets(path)
            self.assertEqual([target["city"] for target in targets], ["杭州", "武汉"])
            self.assertEqual(targets[0]["url"], "https://you.ctrip.com/sight/hangzhou14/25434.html")
            self.assertEqual(targets[0]["spot_id"], "25434")
            self.assertEqual(targets[0]["platform"], "ctrip")
            self.assertIsNone(targets[0]["spot_name"])

    def test_wrong_domain_is_rejected_before_collection(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "targets.json"
            path.write_text('{"ctrip": "https://evil.example/sight/hangzhou14/25434.html"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_targets(path)

    def test_json_targets_do_not_assume_xiamen_for_other_cities(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "targets.json"
            path.write_text('{"ctrip": "https://you.ctrip.com/sight/hangzhou14/25434.html"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_targets(path)

    def test_csv_cli_saves_correct_names_without_touching_existing_data(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "links.csv"
            path.write_text("city,url,scope,verification_status\n"
                            "杭州,https://you.ctrip.com/sight/hangzhou14/25434.html,garden_candidate,candidate_unverified\n"
                            "武汉,https://you.ctrip.com/sight/wuhan145/50963.html,garden_candidate,candidate_unverified\n",
                            encoding="utf-8-sig")
            output = Path(directory) / "batch.csv"
            states = []

            def collect(scraper, max_count):
                scraper.spot_name = scraper.city + "植物园"
                scraper.on_batch([Comment("正文-" + scraper.city, "", "ctrip", scraper.spot_name, scraper.url)])
                scraper.status = "max_reached"
                scraper.reason = "达到本次上限"

            with patch("main.load_checkpoint", return_value={}), \
                    patch("main.save_checkpoint", side_effect=lambda state, filepath=None: states.append(state.copy())), \
                    patch("platforms.ctrip.CtripScraper.scrape", collect), patch("time.sleep"):
                command = ["--platform", "ctrip", "--targets", str(path),
                           "--output", str(output), "--max", "1"]
                self.assertEqual(main(command), 0)
                self.assertEqual(main(command), 0)
            comments = read_csv(output)
            self.assertEqual([comment.spot_name for comment in comments], ["杭州植物园", "武汉植物园"])
            self.assertTrue(all(len(comment.to_row()) == 5 for comment in comments))
            self.assertTrue(output.with_suffix(".report.json").exists())
            self.assertEqual(states[-1]["ctrip:50963"]["city"], "武汉")

    def test_batch_stops_after_first_platform_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "links.csv"
            path.write_text("city,url,scope,verification_status\n"
                            "杭州,https://you.ctrip.com/sight/hangzhou14/25434.html,garden_candidate,candidate_unverified\n"
                            "武汉,https://you.ctrip.com/sight/wuhan145/50963.html,garden_candidate,candidate_unverified\n",
                            encoding="utf-8-sig")
            with patch("main.run_platform", return_value={"count": 0, "status": "limited", "reason": "HTTP 429"}) as run, \
                    patch("main.save_report") as report:
                result = main(["--targets", str(path), "--output", str(Path(directory) / "reviews.csv")])
                self.assertEqual(result, 1)
                self.assertEqual(run.call_count, 1)
                self.assertEqual(len(report.call_args.args[0]), 1)

    def test_duplicate_targets_are_loaded_only_once(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "links.csv"
            row = "杭州,https://you.ctrip.com/sight/hangzhou14/25434.html,garden_candidate,candidate_unverified\n"
            path.write_text("city,url,scope,verification_status\n" + row * 2, encoding="utf-8-sig")
            self.assertEqual(len(load_targets(path)), 1)

    def test_all_targets_share_platform_daily_limit(self):
        from datetime import date
        from config import PLATFORMS
        state = {"ctrip": {"date": date.today().isoformat(), "daily_count": 2000}}
        limits = {"ctrip": {"daily_limit": 2000, "domains": ("ctrip.com",)}}
        with tempfile.TemporaryDirectory() as directory, patch("main.load_checkpoint", return_value=state), \
                patch("main.PLATFORMS", limits), \
                patch("platforms.ctrip.CtripScraper.scrape") as scrape:
            result = run_platform("ctrip", 3, url="https://you.ctrip.com/sight/wuhan145/50963.html",
                                  city="武汉", spot_id="50963", output=Path(directory) / "unused.csv")
            self.assertEqual(result["status"], "daily_limit")
            scrape.assert_not_called()

    def test_invalid_targets_do_not_create_output(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "targets.json"
            output = Path(directory) / "reviews.csv"
            path.write_text('{"ctrip": "https://evil.example/sight/hangzhou14/25434.html"}', encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(["--targets", str(path), "--output", str(output)])
            self.assertFalse(output.exists())

    def test_json_targets_still_have_ctrip_spot_id(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "targets.json"
            path.write_text('{"ctrip": "https://you.ctrip.com/sight/xiamen21/8625.html"}', encoding="utf-8")
            self.assertEqual(load_targets(path)[0]["spot_id"], "8625")


if __name__ == "__main__":
    unittest.main()
