"""分片断点隔离、本地上限取消与合并回归测试，不访问网站。"""
import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from checkpoint import load_checkpoint, save_checkpoint
from config import CSV_FIELDS
from main import run_platform
from models import Comment, read_csv, write_csv


class ShardTests(unittest.TestCase):
    def test_headless_flag_reaches_scraper(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def collect(scraper, max_count):
                self.assertTrue(scraper.headless)
                scraper.status = 'no_content'
            with patch('platforms.ctrip.CtripScraper.scrape', collect):
                run_platform('ctrip', 1, url='https://you.ctrip.com/sight/wuhan145/50963.html',
                             city='武汉', spot_id='50963', output=root/'reviews.csv', headless=True)

    def test_browser_launch_uses_headless_value(self):
        from unittest.mock import MagicMock
        from platforms.ctrip import CtripScraper
        for headless in (False, True):
            with self.subTest(headless=headless), patch('playwright.sync_api.sync_playwright') as factory, \
                    patch('platforms.base.browser_options', return_value={}):
                playwright = factory.return_value.__enter__.return_value
                browser = playwright.chromium.launch.return_value
                scraper = CtripScraper(url='https://you.ctrip.com/sight/wuhan145/50963.html', headless=headless)
                scraper.robot_rules = MagicMock()
                with patch.object(scraper, '_robots_allowed', return_value=True), \
                        patch.object(scraper, '_check_blocked', return_value=True):
                    scraper.scrape(1)
                playwright.chromium.launch.assert_called_once_with(headless=headless)
                browser.close.assert_called_once()

    def test_checkpoint_paths_are_isolated(self):
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / 'one.json'
            second = Path(directory) / 'two.json'
            save_checkpoint({'one': 1}, first)
            save_checkpoint({'two': 2}, second)
            self.assertEqual(load_checkpoint(first), {'one': 1})
            self.assertEqual(load_checkpoint(second), {'two': 2})

    def test_ctrip_count_above_2000_is_not_a_daily_limit(self):
        from datetime import date
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            checkpoint = root / 'state.json'
            save_checkpoint({'ctrip': {'date': date.today().isoformat(), 'daily_count': 2500}}, checkpoint)
            def collect(scraper, max_count):
                self.assertEqual(max_count, 3)
                scraper.spot_name = '武汉植物园'
                scraper.on_batch([Comment('评论全文', '', 'ctrip', scraper.spot_name, scraper.url)])
                scraper.status = 'max_reached'
            with patch('platforms.ctrip.CtripScraper.scrape', collect):
                result = run_platform('ctrip', 3, url='https://you.ctrip.com/sight/wuhan145/50963.html',
                                      city='武汉', spot_id='50963', output=root / 'reviews.csv',
                                      checkpoint_path=checkpoint)
            self.assertEqual(result['count'], 1)
            self.assertEqual(load_checkpoint(checkpoint)['ctrip']['daily_count'], 2501)

    def test_default_checkpoint_follows_output_not_shared_global_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def collect(scraper, max_count):
                scraper.spot_name = '武汉植物园'
                scraper.status = 'no_content'
            with patch('platforms.ctrip.CtripScraper.scrape', collect):
                for name in ('one', 'two'):
                    run_platform('ctrip', 1, url='https://you.ctrip.com/sight/wuhan145/50963.html',
                                 city='武汉', spot_id='50963', output=root / (name + '.csv'))
            self.assertEqual(load_checkpoint(root / 'one.checkpoint.json')['ctrip']['daily_count'], 0)
            self.assertTrue((root / 'two.checkpoint.json').exists())

    def test_five_field_merge_preserves_inputs_and_removes_duplicates(self):
        from shard_data import merge_comments
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            a = Comment('观光车方便', '', 'ctrip', '杭州植物园', 'https://you.ctrip.com/sight/hangzhou14/25434.html')
            b = Comment('带父母游玩', '', 'ctrip', '武汉植物园', 'https://you.ctrip.com/sight/wuhan145/50963.html')
            first, second, merged = root/'a.csv', root/'b.csv', root/'merged.csv'
            write_csv([a], first)
            write_csv([a, b], second)
            original = first.read_bytes(), second.read_bytes()
            merge_comments([first, second], merged)
            self.assertEqual(read_csv(merged), [a, b])
            self.assertEqual(original, (first.read_bytes(), second.read_bytes()))
            self.assertEqual(len(CSV_FIELDS), 5)
            with self.assertRaises(ValueError):
                merge_comments([first], first)

    def test_partition_deduplicates_spot_ids_and_rejects_city_conflicts(self):
        from shard_data import partition_targets
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root/'links.csv'
            fields = ['city','url','scope','verification_status']
            rows = [dict(zip(fields, ['杭州','https://you.ctrip.com/sight/hangzhou14/25434.html','garden_candidate','candidate_unverified'])),
                    dict(zip(fields, ['武汉','https://you.ctrip.com/sight/wuhan145/50963.html','garden_candidate','candidate_unverified']))]
            with source.open('w',newline='',encoding='utf-8-sig') as stream:
                writer = csv.DictWriter(stream,fieldnames=fields); writer.writeheader(); writer.writerows(rows+rows[:1])
            paths = partition_targets([source],root/'shards',2)
            ids = []
            for path in paths:
                with path.open(encoding='utf-8-sig',newline='') as stream:
                    ids.append({row['url'] for row in csv.DictReader(stream)})
            self.assertFalse(ids[0] & ids[1])
            self.assertEqual(len(ids[0] | ids[1]),2)
            with self.assertRaises(FileExistsError):
                partition_targets([source],root/'shards',2)


if __name__ == '__main__':
    unittest.main()
