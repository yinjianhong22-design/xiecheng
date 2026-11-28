# -*- coding: utf-8 -*-
"""续采上海温室花园：沿用既有CSV与断点，不修改任何代码。"""
import sys, json
from pathlib import Path
from datetime import date

sys.path.insert(0, r'D:\coding\test 12\botanical_scraper')
from main import run_platform, save_report
from models import read_csv
from dedup import DedupSet
from filter import filter_aged
from checkpoint import load_checkpoint

work = Path(r'D:\coding\test 12\botanical_scraper\output\shanghai_direct_20261127_01')
output = work / 'comments.csv'
checkpoint = work / 'comments.checkpoint.json'

state = load_checkpoint(checkpoint)
if state.get('ctrip', {}).get('status') == 'limited' and state.get('ctrip', {}).get('date') == date.today().isoformat():
    raise SystemExit('平台今日已有受限记录，停止')

before = DedupSet().filter_new(read_csv(output))
print(f'[基线] 原始 {len(before)} 条；关键词候选 {len(filter_aged(before))} 条', flush=True)

result = run_platform('ctrip', 10000,
                      url='https://you.ctrip.com/sight/shanghai2/148886229.html',
                      spot_id='148886229', spot_name='上海温室花园', city='',
                      output=output, checkpoint_path=checkpoint, headless=True)
save_report({'ctrip:148886229': result}, output)
print(json.dumps(result, ensure_ascii=False), flush=True)

after = DedupSet().filter_new(read_csv(output))
print(json.dumps({'raw_total': len(after), 'raw_added': len(after) - len(before),
                  'keyword_total': len(filter_aged(after)),
                  'keyword_added': len(filter_aged(after)) - len(filter_aged(before))}, ensure_ascii=False), flush=True)
