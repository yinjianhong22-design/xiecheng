# -*- coding: utf-8 -*-
"""最终合并：为回复类评论补上被回复的父评论内容，输出最终版。不改原文件。"""
import csv
import json
import re
from pathlib import Path
from datetime import datetime

ROOT = Path(r'D:\coding\test 12\botanical_scraper\output')
CUR = ROOT / 'valid_with_notes_20261127_232043' / 'merged_valid_all.csv'
SOURCES = [ROOT / 'xhs-zzz-1795755958545' / '评论.csv',
           ROOT / 'xhs-植物园_老年-1795791718929' / '评论.csv']
OUT = ROOT / ('final_merged_' + datetime.now().strftime('%Y%m%d_%H%M%S'))
FIVE = ['content', 'publish_date', 'platform', 'spot_name', 'url']


def main():
    # 建立“评论正文 -> 父评论正文”映射（同一份源文件内按评论ID/父评论ID配对）
    parent_of, paired = {}, 0
    for path in SOURCES:
        rows = list(csv.DictReader(path.open(encoding='utf-8-sig', newline='')))
        by_id = {r.get('评论ID'): (r.get('内容') or '').strip() for r in rows}
        for r in rows:
            text = (r.get('内容') or '').strip()
            pid = (r.get('父评论ID') or '').strip()
            if pid and pid in by_id:
                parent_of[text] = by_id[pid]
                paired += 1

    merged = list(csv.DictReader(CUR.open(encoding='utf-8-sig', newline='')))
    final, audit = [], []
    enriched = 0
    for r in merged:
        content = r['content']
        parent = parent_of.get(content.strip(), '')
        if parent:
            new_content = f'【父评论】{parent} 【本条】{content}'
            enriched += 1
        else:
            new_content = content
        final.append({**{k: r.get(k, '') for k in FIVE}, 'content': new_content})
        audit.append({**{k: r.get(k, '') for k in FIVE},
                      'original_content': content, 'parent_content': parent,
                      'enriched': bool(parent)})

    OUT.mkdir(exist_ok=False)
    with (OUT / 'final_merged.csv').open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIVE)
        w.writeheader()
        w.writerows(final)
    with (OUT / 'final_merged_audit.csv').open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIVE + ['original_content', 'parent_content', 'enriched'])
        w.writeheader()
        w.writerows(audit)

    # 原文不变版，便于回溯
    with (OUT / 'final_merged_plain.csv').open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIVE)
        w.writeheader()
        w.writerows({k: r.get(k, '') for k in FIVE} for r in merged)

    by_plat = {}
    for r in merged:
        by_plat[r['platform']] = by_plat.get(r['platform'], 0) + 1
    report = {
        'exported_at': datetime.now().isoformat(timespec='seconds'),
        '口径': '最终合并；回复类评论在content前补【父评论】原文，便于单独解读；原文件与评论正文本身未改',
        'counts': {'total': len(final), 'by_platform': by_plat,
                   'reply_rows_enriched': enriched, 'source_reply_pairs_found': paired},
        'files': {
            'final_merged.csv': f'{len(final)} 条，最终版（回复已带父评论内容），五字段',
            'final_merged_plain.csv': f'{len(merged)} 条，原文不变版（content未加父评论），五字段',
            'final_merged_audit.csv': '含 original_content / parent_content / enriched 三列',
        },
        'caveats': [
            'final_merged.csv 的 content 列对回复做了“【父评论】…【本条】…”拼接，其余行不变。',
            'final_merged_plain.csv 保持原文，两份行数一致，可一一对应。',
            '日期按原值规范化保留，未因日期异常排除记录。',
            '园区归属未明示者仍标记“待核实”。',
            'url 为笔记/景区链接，非单条评论永久链接；未导出作者昵称与分享令牌。',
            '本文件已含全部历史数据，不可与任何旧 CSV 相加。',
        ],
    }
    (OUT / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'output_directory': str(OUT), 'counts': report['counts'],
                      'files': report['files']}, ensure_ascii=False, indent=2))
    print('\n=== 带父评论内容的行（前12条）===')
    for r in audit:
        if r['enriched']:
            print('父：%s\n本：%s\n' % (r['parent_content'][:56], r['original_content'][:56]))
            enriched -= 1
            if enriched <= 0 or report['counts']['reply_rows_enriched'] - enriched >= 12:
                break


if __name__ == '__main__':
    main()
