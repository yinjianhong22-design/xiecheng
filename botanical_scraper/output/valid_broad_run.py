# -*- coding: utf-8 -*-
"""按“沾边即可”口径重提有效数据并并入总数据：日期/园区归属不作排除条件，不改原文件与正文。"""
import ast
import csv
import json
import re
from pathlib import Path
from datetime import datetime

ROOT = Path(r'D:\coding\test 12\botanical_scraper\output')
SRC = ROOT / 'xhs-植物园_老年-1795791718929'
PREV_VALID = ROOT / 'final_valid_20261127_221654' / 'comments.csv'
OUT = ROOT / ('valid_broad_' + datetime.now().strftime('%Y%m%d_%H%M%S'))
FIVE = ['content', 'publish_date', 'platform', 'spot_name', 'url']

SPOT = {
    '6a44e159000000000f01f42a': '成都植物园', '6ab8a6580000000013018519': '成都植物园',
    '6840363f0000000020029c76': '成都植物园', '69ca1a3e000000001a02addf': '成都植物园',
    '68ce543f000000000e031158': '成都植物园', '69ccf5480000000021004595': '成都植物园',
    '69cf6acc0000000022003445': '成都植物园', '6af185e6000000003302924a': '待核实',
    '6aa20d9c0000000012000bc6': '成都植物园', '6ab130f1000000003100e43e': '成都植物园',
    '68bcb437000000001c012e62': '成都植物园', '6aae7356000000001001e522': '成都植物园',
    '699da779000000002801fc1f': '成都植物园', '68c79cff000000001b023743': '待核实',
    '68c5871c000000001d03444b': '成都植物园', '68aead44000000001b037507': '成都植物园',
    '6ae979630000000016030789': '待核实', '69a65b350000000022023600': '待核实',
    '6ab3e84e0000000013019d3d': '成都植物园', '68bea7a2000000001d00b0de': '成都植物园',
    '6b0598b4000000002a02d7c5': '待核实', '689b4087000000001d0181c6': '待核实',
    '6ac4d6e60000000018011622': '成都植物园', '69f086bc000000003503aff5': '待核实',
    '696106b1000000000c037d40': '成都植物园', '6acba9b0000000000b005b56': '待核实',
    '6b01931c000000001603e5bc': '上海植物园', '69e050ac0000000023024acf': '成都植物园',
    '6aa526c70000000025036d5b': '成都植物园', '6af910de000000002b002a30': '成都植物园',
    '6ab6af35000000001c01dcba': '成都植物园', '6ae3134b000000001f037c30': '待核实',
    '6b0374ee000000002a010be3': '待核实', '6af867d9000000002a02da0a': '国家植物园(原北京植物园)',
    '6ae2d43d000000000203497d': '成都植物园', '6b057612000000002b000eb0': '待核实',
    '6b018afb0000000025008704': '待核实', '6acb78f7000000001a032770': '汶川野生植物避难所',
    '6ad597840000000027037165': '成都植物园', '69c0c7fb0000000020038035': '成都植物园',
}
AGED_NOTES = {
    '6b0598b4000000002a02d7c5', '689b4087000000001d0181c6', '69f086bc000000003503aff5',
    '696106b1000000000c037d40', '6acba9b0000000000b005b56', '6ab6af35000000001c01dcba',
    '6ae3134b000000001f037c30', '6b0374ee000000002a010be3', '6af867d9000000002a02da0a',
    '6ae2d43d000000000203497d', '6b057612000000002b000eb0', '6b018afb0000000025008704',
    '6acb78f7000000001a032770', '6ad597840000000027037165', '69c0c7fb0000000020038035',
}

# “沾边”口径：老年群体/长辈同行、无障碍与行动负担、代步接驳、座椅休息、标识可读、票务优待
TOUCH = re.compile(
    r'老人|老年人|老年|老大爷|大爷|奶奶|爷爷|姥姥|姥爷|外婆|外公|长辈|高龄|长寿|退休|银发|老伴|'
    r'爸妈|父母|父亲|母亲|爸爸|妈妈|老爸|老妈|'
    r'轮椅|无障碍|助行|拐杖|扶手|坡道|台阶|坐便|坐厕|婴儿车|推车|'
    r'走不动|走不远|爬不动|体力|腿脚|膝盖|很累|太累|好累|累死|休息|歇一歇|'
    r'观光车|游览车|电瓶车|摆渡车|接驳车|代步车|扶梯|电梯|索道|小火车|'
    r'座椅|长椅|遮阳|指示牌|标识|看不清|字太小|语音导览|讲解员|导览|'
    r'免票|半价|优待|老年卡|敬老卡|老年证|人工窗口|人工售票|不会预约|不会扫码|不会买票|现金|纸质票|'
    r'(?:[6-9]\d|1[01]\d)\s*岁|[六七八九]十[一二三四五六七八九]?\s*岁')
SPAM = re.compile(r'加我为好友|取消关注|给我发一个好友请求')


def norm_date(v):
    m = re.search(r'(20\d{2})[/-](\d{1,2})[/-](\d{1,2})', str(v or ''))
    if not m:
        return ''
    try:
        return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).strftime('%Y-%m-%d')
    except ValueError:
        return ''


def main():
    rows = list(csv.DictReader((SRC / '评论.csv').open(encoding='utf-8-sig', newline='')))
    seen, cleaned, blank, dup, spam = set(), [], 0, 0, 0
    for r in rows:
        text = (r.get('内容') or '').strip()
        key = (r.get('小红书笔记ID'), r.get('评论ID'))
        if key in seen:
            dup += 1
            continue
        seen.add(key)
        if not text:
            blank += 1
            continue
        if SPAM.search(text):
            spam += 1
            continue
        nid = r['小红书笔记ID']
        cleaned.append({'content': text, 'publish_date': norm_date(r.get('发布时间')),
                        'platform': 'xiaohongshu', 'spot_name': SPOT.get(nid, '待核实'),
                        'url': 'https://www.xiaohongshu.com/explore/' + nid, 'note_id': nid})

    valid, tiers = [], {}
    for rec in cleaned:
        hits = sorted(set(TOUCH.findall(rec['content'])))
        theme = rec['note_id'] in AGED_NOTES
        if hits or theme:
            tier = '沾边_正文命中' if hits else '沾边_所属笔记为老年主题'
            tiers[tier] = tiers.get(tier, 0) + 1
            valid.append({**rec, 'tier': tier, 'hit_terms': '、'.join(hits),
                          'note_age_theme': theme, 'date_kept_as_is': True})

    OUT.mkdir(exist_ok=False)
    with (OUT / 'comments_valid_broad.csv').open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIVE)
        w.writeheader()
        for r in valid:
            w.writerow({k: r[k] for k in FIVE})
    with (OUT / 'comments_valid_broad_audit.csv').open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIVE + ['tier', 'hit_terms', 'note_age_theme', 'note_id'])
        w.writeheader()
        for r in valid:
            w.writerow({**{k: r[k] for k in FIVE}, **{k: r[k] for k in ('tier', 'hit_terms', 'note_age_theme', 'note_id')}})

    # 并入总有效数据
    prev = list(csv.DictReader(PREV_VALID.open(encoding='utf-8-sig', newline='')))
    def key(r):
        return (r['platform'], r['spot_name'], r['content'])
    combined, seenk = [], set()
    for r in prev + [{k: r[k] for k in FIVE} for r in valid]:
        k = key(r)
        if k in seenk:
            continue
        seenk.add(k)
        combined.append({k2: r.get(k2, '') for k2 in FIVE})
    with (OUT / 'merged_valid_all.csv').open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIVE)
        w.writeheader()
        w.writerows(combined)

    by_spot = {}
    for r in valid:
        by_spot[r['spot_name']] = by_spot.get(r['spot_name'], 0) + 1
    report = {
        'source': str(SRC),
        'exported_at': datetime.now().isoformat(timespec='seconds'),
        '口径': '只要沾边即算有效；日期是否早于笔记、园区归属是否明确，均不作排除条件',
        'batch2': {'input_rows': len(rows), 'blank_removed': blank, 'duplicate_removed': dup,
                   'spam_removed': spam, 'clean_rows': len(cleaned),
                   'valid_broad': len(valid), 'by_tier': tiers, 'by_spot': by_spot},
        'merged': {'previous_valid': len(prev), 'new_valid_added': len(combined) - len(prev),
                   'total_valid': len(combined)},
        'files': {
            'comments_valid_broad.csv': f'{len(valid)} 条，本批沾边有效，五字段',
            'comments_valid_broad_audit.csv': '含命中词与判定依据',
            'merged_valid_all.csv': f'{len(combined)} 条，合并全部有效数据，五字段',
        },
        'caveats': [
            '评论正文与原文件一字未改。',
            '日期按原值规范化为YYYY-MM-DD；未因日期异常排除任何记录，也未猜测缺失年份。',
            '园区归属未明示者标记“待核实”，仍予保留。',
            '“所属笔记为老年主题”类含寒暄评论，语义价值低于正文命中类。',
            'url为笔记/景区链接，非单条评论永久链接；未导出作者昵称。',
        ],
    }
    (OUT / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'output_directory': str(OUT), 'batch2': report['batch2'],
                      'merged': report['merged'], 'files': report['files']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
